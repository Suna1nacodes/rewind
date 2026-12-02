import json
import time
import anthropic
from dotenv import load_dotenv
from tools import TOOL_SCHEMAS, run_tool
import recorder

load_dotenv()
client = anthropic.Anthropic()

MODEL = "claude-sonnet-5-5"
MAX_TURNS = 8
SYSTEM = (
    "You are a shopping assistant. Always use the tools to look up prices "
    "and to do math. Trust the tool results and never guess a price."
)


def _clean_blocks(content):
    """Turn Claude's reply blocks into plain dicts we can save and re-send."""
    blocks = []
    for b in content:
        if b.type == "text":
            blocks.append({"type": "text", "text": b.text})
        elif b.type == "tool_use":
            blocks.append({
                "type": "tool_use",
                "id": b.id,
                "name": b.name,
                "input": b.input,
            })
    return blocks


def llm_step(run_id, idx, messages):
    """Ask Claude once. Record it. Return the new messages and Claude's blocks."""
    start = time.time()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1000,
        system=SYSTEM,
        tools=TOOL_SCHEMAS,
        tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        messages=messages,
    )
    ms = int((time.time() - start) * 1000)
    blocks = _clean_blocks(resp.content)
    messages = messages + [{"role": "assistant", "content": blocks}]
    recorder.add_step(
        run_id, idx, "llm", "claude",
        input={"message_count": len(messages) - 1},
        output=blocks,
        snapshot=messages,
        latency_ms=ms,
        tokens_in=resp.usage.input_tokens,
        tokens_out=resp.usage.output_tokens,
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
    """Keep going until Claude stops asking for tools."""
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