from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import agent
import recorder

recorder.init_db()
app = FastAPI(title="Rewind")


class NewRun(BaseModel):
    task: str


class ForkRequest(BaseModel):
    step: int
    output: str


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/api/runs")
def api_list_runs():
    return recorder.list_runs()


@app.get("/api/runs/{run_id}")
def api_get_run(run_id: int):
    run = recorder.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return {"run": run, "steps": recorder.get_steps(run_id)}


@app.post("/api/runs")
def api_new_run(body: NewRun):
    try:
        run_id = agent.run_new(body.task)
    except Exception as e:
        raise HTTPException(500, f"Agent failed: {e}")
    return {"run_id": run_id}


@app.post("/api/runs/{run_id}/fork")
def api_fork(run_id: int, body: ForkRequest):
    if not recorder.get_run(run_id):
        raise HTTPException(404, "Run not found")
    try:
        new_run = agent.fork(run_id, body.step, body.output)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Fork failed: {e}")
    return {"run_id": new_run}


def _final_text(steps):
    for s in reversed(steps):
        if s["kind"] == "llm":
            return " ".join(
                b["text"] for b in s["output"] if b["type"] == "text"
            )
    return ""


@app.get("/api/diff/{a}/{b}")
def api_diff(a: int, b: int):
    if not recorder.get_run(a) or not recorder.get_run(b):
        raise HTTPException(404, "Run not found")
    sa, sb = recorder.get_steps(a), recorder.get_steps(b)
    first = None
    for i in range(max(len(sa), len(sb))):
        x = sa[i]["output"] if i < len(sa) else None
        y = sb[i]["output"] if i < len(sb) else None
        if x != y:
            first = i
            break
    return {
        "first_diff": first,
        "a_steps": len(sa),
        "b_steps": len(sb),
        "a_final": _final_text(sa),
        "b_final": _final_text(sb),
    }

@app.get("/api/runs/{run_id}/stats")
def api_stats(run_id: int):
    if not recorder.get_run(run_id):
        raise HTTPException(404, "Run not found")
    steps = recorder.get_steps(run_id)
    live = [s for s in steps if not s["replayed"]]
    return {
        "steps": len(steps),
        "replayed": len(steps) - len(live),
        "live": len(live),
        "tokens": sum(s["tokens_in"] + s["tokens_out"] for s in steps),
        "latency_ms": sum(s["latency_ms"] for s in steps),
        "llm_calls": len([s for s in live if s["kind"] == "llm"]),
    }
  @app.get("/api/runs/{run_id}/export")
def api_export(run_id: int):
    run = recorder.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return {"run": run, "steps": recorder.get_steps(run_id, with_snapshot=True)}  
app.mount("/static", StaticFiles(directory="static"), name="static")