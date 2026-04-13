from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agent.graph import run_triage
from agent.config_registry import list_team_components
from agent.logging_utils import list_run_logs, read_run_log
from agent.models import RunRequest
from agent.reporting import REPORTS_DIR, list_reports, read_report


BASE_DIR = Path(__file__).resolve().parent.parent
UI_DIR = BASE_DIR / "ui"

app = FastAPI(title="Healbit", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(UI_DIR / "index.html")


@app.post("/api/runs")
def create_run(request: RunRequest) -> dict:
    try:
        return run_triage(request)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Run failed unexpectedly: {exc}") from exc


@app.get("/api/runs")
def get_runs() -> list[dict]:
    return list_run_logs()


@app.get("/api/configs")
def get_configs() -> list[dict]:
    return list_team_components()


@app.get("/api/reports")
def get_reports() -> list[dict]:
    return list_reports()


@app.get("/api/reports/content")
def get_report_content(path: str) -> dict:
    try:
        return read_report(path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/reports/file")
def get_report_file(path: str) -> FileResponse:
    report_path = (REPORTS_DIR / path).resolve()
    reports_root = REPORTS_DIR.resolve()
    if not str(report_path).startswith(str(reports_root)):
        raise HTTPException(status_code=404, detail="Report path is outside the reports directory.")
    if not report_path.exists() or not report_path.is_file():
        raise HTTPException(status_code=404, detail=f"Report '{path}' was not found.")
    return FileResponse(report_path, media_type="text/markdown", filename=report_path.name)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    result = read_run_log(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' was not found.")
    return result
