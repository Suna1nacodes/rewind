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