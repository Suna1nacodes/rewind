from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import agent
import recorder

recorder.init_db()
app = FastAPI(title="Rewind")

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
    class NewRun(BaseModel):
    task: str

@app.post("/api/runs")
def api_new_run(body: NewRun):
    run_id = agent.run_new(body.task)
    return {"run_id": run_id}
    class ForkRequest(BaseModel):
    step: int
    output: str

@app.post("/api/runs/{run_id}/fork")
def api_fork(run_id: int, body: ForkRequest):
    if not recorder.get_run(run_id):
        raise HTTPException(404, "Run not found")
    try:
        new_run = agent.fork(run_id, body.step, body.output)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"run_id": new_run}
    
app.mount("/static", StaticFiles(directory="static"), name="static")