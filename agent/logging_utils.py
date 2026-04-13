from __future__ import annotations

import json
from pathlib import Path

from agent.models import RunLog


LOG_DIR = Path("triage-logs")


def write_run_log(run_log: RunLog) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    output_path = LOG_DIR / f"{run_log.run_id}.json"
    output_path.write_text(json.dumps(run_log.to_json_dict(), indent=2))
    return output_path


def list_run_logs() -> list[dict]:
    if not LOG_DIR.exists():
        return []
    runs = []
    for path in sorted(LOG_DIR.glob("*.json"), reverse=True):
        runs.append(json.loads(path.read_text()))
    return runs


def read_run_log(run_id: str) -> dict | None:
    path = LOG_DIR / f"{run_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())
