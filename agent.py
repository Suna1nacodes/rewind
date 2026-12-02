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
            blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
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
        "content": [{"type": "tool_result", "tool_use_id": tool_use["id"], "content": result}],
    }]
    recorder.add_step(
        run_id, idx, "tool", tool_use["name"],
        input=tool_use["input"],
        output=result,
        snapshot=messages,
        latency_ms=ms,
    )
    return messages 