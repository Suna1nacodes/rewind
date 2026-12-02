import sys
import recorder

def describe(block):
    if block["type"] == "text":
        return block["text"]
    return f"[calls {block['name']} {block['input']}]"

run_id = int(sys.argv[1])
run = recorder.get_run(run_id)
print(f"Run {run_id}: {run['task']}")
if run["parent_run_id"] is not None:
    print(f"  (forked from run {run['parent_run_id']} at step {run['forked_at_step']})")

for s in recorder.get_steps(run_id):
    if s["kind"] == "llm":
        text = " ".join(describe(b) for b in s["output"])
    else:
        text = str(s["output"])
    tags = (" (replayed)" if s["replayed"] else "") + (" (EDITED)" if s["edited"] else "")
    print(f"#{s['idx']} {s['kind']:4} {s['name']:13} {text[:90]}{tags}")