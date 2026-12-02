import os
import time
import uuid
import base64
from dotenv import load_dotenv
from google import genai
from google.genai import types
from tools import TOOL_SCHEMAS, run_tool
import recorder

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

MODEL = "gemini-3.5-flash-lite"
MAX_TURNS = 8
SYSTEM = (
    "You are a shopping assistant. Always use the tools to look up prices "
    "and to do math. Trust the tool results and never guess a price."
)

# Google's documented placeholder, used only if a real signature is missing.
DUMMY_SIGNATURE = b"skip_thought_signature_validator"


def _upper_types(schema):
    """Gemini wants types like OBJECT and STRING in capitals."""
    if isinstance(schema, dict):
        out = {}
        for k, v in schema.items():
            if k == "type" and isinstance(v, str):
                out[k] = v.upper()
            else:
                out[k] = _upper_types(v)
        return out
    if isinstance(schema, list):
        return [_upper_types(x) for x in schema]
    return schema


def _build_tools():
    decls = [
        types.FunctionDeclaration(
            name=t["name"],
            description=t["description"],
            parameters=_upper_types(t["input_schema"]),
        )
        for t in TOOL_SCHEMAS
    ]
    return [types.Tool(function_declarations=decls)]


def _to_gemini(messages):
    """Convert our saved messages into Gemini's format."""
    names = {}
    contents = []
    for m in messages:
        if isinstance(m["content"], str):
            contents.append(types.Content(
                role="user" if m["role"] == "user" else "model",
                parts=[types.Part(text=m["content"])],
            ))
            continue
        parts = []
        for b in m["content"]:
            if b["type"] == "text":
                parts.append(types.Part(text=b["text"]))
            elif b["type"] == "tool_use":
                names[b["id"]] = b["name"]
                sig = b.get("thought_signature")
                parts.append(types.Part(
                    function_call=types.FunctionCall(
                        name=b["name"], args=b["input"]
                    ),
                    thought_signature=(
                        base64.b64decode(sig) if sig else DUMMY_SIGNATURE
                    ),
                ))
            elif b["type"] == "tool_result":
                parts.append(types.Part.from_function_response(
                    name=names.get(b["tool_use_id"], "tool"),
                    response={"result": b["content"]},
                ))
        contents.append(types.Content(
            role="model" if m["role"] == "assistant" else "user",
            parts=parts,
        ))
    return contents


def llm_step(run_id, idx, messages):
    """Ask Gemini once. Record it. Return the new messages and the blocks."""
    start = time.time()
    resp = client.models.generate_content(
        model=MODEL,
        contents=_to_gemini(messages),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM,
            tools=_build_tools(),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        ),
    )
    ms = int((time.time() - start) * 1000)

    blocks = []
    got_call = False
    parts = []
    if resp.candidates and resp.candidates[0].content:
        parts = resp.candidates[0].content.parts or []
    for p in parts:
        if p.function_call and not got_call:  # one tool call per turn
            got_call = True
            block = {
                "type": "tool_use",
                "id": "call_" + uuid.uuid4().hex[:10],
                "name": p.function_call.name,
                "input": dict(p.function_call.args or {}),
            }
            if p.thought_signature:
                block["thought_signature"] = base64.b64encode(
                    p.thought_signature
                ).decode()
            blocks.append(block)
        elif p.text and not p.function_call:
            blocks.append({"type": "text", "text": p.text})
    if not blocks:
        blocks.append({"type": "text", "text": "(no answer)"})

    messages = messages + [{"role": "assistant", "content": blocks}]
    usage = resp.usage_metadata
    recorder.add_step(
        run_id, idx, "llm", "gemini",
        input={"message_count": len(messages) - 1},
        output=blocks,
        snapshot=messages,
        latency_ms=ms,
        tokens_in=(usage.prompt_token_count or 0) if usage else 0,
        tokens_out=(usage.candidates_token_count or 0) if usage else 0,
    )
    return messages, blocks


def tool_step(run_id, idx, messages, tool_use):
    """Run one tool. Record it. Return the new messages."""
    start = time.time()
    result = run_tool(tool_use["name"], tool_use["input"])
    ms = int((time.time() - start) * 1000)
    messages = messages + [{
        "role": "user",
        "content": [{
            "type": "tool_result",
            "tool_use_id": tool_use["id"],
            "content": result,
        }],
    }]
    recorder.add_step(
        run_id, idx, "tool", tool_use["name"],
        input=tool_use["input"],
        output=result,
        snapshot=messages,
        latency_ms=ms,
    )
    return messages


def agent_loop(run_id, messages, start_idx):
    """Keep going until the model stops asking for tools."""
    idx = start_idx
    for _ in range(MAX_TURNS):
        messages, blocks = llm_step(run_id, idx, messages)
        idx += 1
        tool_uses = [b for b in blocks if b["type"] == "tool_use"]
        if not tool_uses:
            return messages
        messages = tool_step(run_id, idx, messages, tool_uses[0])
        idx += 1
    return messages


def run_new(task):
    """Start a brand new recorded run."""
    run_id = recorder.create_run(task)
    agent_loop(run_id, [{"role": "user", "content": task}], 0)
    return run_id


def fork(run_id, step_idx, new_output):
    """Rewind to a tool step, change its result, and continue live."""
    parent = recorder.get_run(run_id)
    steps = recorder.get_steps(run_id, with_snapshot=True)
    if step_idx < 0 or step_idx >= len(steps):
        raise ValueError("That step does not exist.")
    target = steps[step_idx]
    if target["kind"] != "tool":
        raise ValueError("You can only edit tool steps.")

    new_run = recorder.create_run(
        parent["task"], parent_run_id=run_id, forked_at_step=step_idx
    )

    # Copy everything before the edit for free.
    for s in steps[:step_idx]:
        recorder.add_step(
            new_run, s["idx"], s["kind"], s["name"],
            s["input"], s["output"], s["snapshot"],
            latency_ms=0, tokens_in=0, tokens_out=0, replayed=1,
        )

    # Swap the tool result in the saved conversation.
    snapshot = target["snapshot"]
    snapshot[-1]["content"][0]["content"] = new_output
    recorder.add_step(
        new_run, step_idx, "tool", target["name"],
        target["input"], new_output, snapshot, edited=1,
    )

    # Continue live.
    agent_loop(new_run, snapshot, step_idx + 1)
    return new_run