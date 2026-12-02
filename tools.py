import ast
import operator

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def calculator(expression):
    """Safely do math like '3*99 + 2*25'."""
    return str(_eval(ast.parse(expression, mode="eval").body))


# The store catalog. BUG ON PURPOSE: the laptop should cost 999, not 99!
PRICES = {"laptop": 99, "mouse": 25, "keyboard": 45}


def lookup_price(item):
    """Look up one item's price in the catalog."""
    key = item.lower().strip()
    if key in PRICES:
        return f"The price of {key} is ${PRICES[key]}."
    return f"No price found for {key}."


TOOL_SCHEMAS = [
    {
        "name": "lookup_price",
        "description": "Look up the price in dollars of one item from the store catalog.",
        "input_schema": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "description": "Item name, e.g. laptop"}
            },
            "required": ["item"],
        },
    },
    {
        "name": "calculator",
        "description": "Evaluate a math expression like '3*99 + 2*25'.",
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
        },
    },
]


def run_tool(name, args):
    """Run a tool by name. Never crashes: errors become text."""
    try:
        if name == "lookup_price":
            return lookup_price(**args)
        if name == "calculator":
            return calculator(**args)
        return f"Unknown tool: {name}"
    except Exception as e:
        return f"Tool error: {e}"