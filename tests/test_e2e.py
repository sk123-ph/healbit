from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from agent import analyzers, logging_utils
from agent import reporting
from agent.models import AnalysisOutput, RunAnalysisContext
from api.main import app


def _set_temp_log_dir(tmp_path: Path) -> Path:
    log_dir = tmp_path / "triage-logs"
    logging_utils.LOG_DIR = log_dir
    reporting.REPORTS_DIR = tmp_path / "reports"
    return log_dir


def test_ui_index_serves_page(tmp_path: Path) -> None:
    _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    assert "Healbit" in response.text
    assert "Team Triage" in response.text
    assert "Analyze" in response.text


def test_config_listing_returns_team_component_pairs(tmp_path: Path) -> None:
    _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    response = client.get("/api/configs")

    assert response.status_code == 200
    configs = response.json()
    assert any(item["team"] == "platform" for item in configs)
    platform = next(item for item in configs if item["team"] == "platform")
    component_names = {component["name"] for component in platform["components"]}
    assert "runtime" in component_names
    assert "repository" in component_names


def test_run_flow_from_team_component_persists_logs_and_reports(tmp_path: Path) -> None:
    log_dir = _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    create_response = client.post(
        "/api/runs",
        json={
            "team": "platform",
            "component": "repository",
            "analysis_provider": "fallback",
            "timeout_seconds": 5,
        },
    )

    assert create_response.status_code == 200
    run = create_response.json()
    assert run["team"] == "platform"
    assert run["component"] == "repository"
    assert run["requested_provider"] == "fallback"
    assert run["resolved_provider"] == "fallback"
    assert run["summary"] == "All 3 commands completed successfully."
    assert "# Healbit Findings: platform / repository" in run["report_markdown"]
    assert len(run["commands"]) == 3
    assert run["commands"][0]["id"] == "repository_snapshot"
    assert run["commands"][0]["status"] == "succeeded"
    assert "agent/analyzers.py" in run["commands"][0]["stdout"]
    assert "api/main.py" in run["commands"][0]["stdout"]
    assert run["commands"][1]["id"] == "config_layout"
    assert run["commands"][1]["status"] == "succeeded"
    assert "config/teams/platform/repository/commands.yaml" in run["commands"][1]["stdout"]
    assert run["commands"][2]["id"] == "risk_scan"
    assert run["commands"][2]["status"] == "succeeded"
    assert log_dir.joinpath(f"{run['run_id']}.json").exists()
    report_path = tmp_path / "reports" / "platform" / f"repository-{run['run_id']}.json"
    readme_path = tmp_path / "reports" / "platform" / f"repository-{run['run_id']}-README.md"
    assert report_path.exists()
    assert readme_path.exists()

    saved_log = json.loads(log_dir.joinpath(f"{run['run_id']}.json").read_text())
    assert saved_log["run_id"] == run["run_id"]
    assert saved_log["summary"] == run["summary"]
    assert saved_log["resolved_provider"] == "fallback"
    assert saved_log["team"] == "platform"
    assert saved_log["component"] == "repository"
    assert "# Healbit Findings: platform / repository" in saved_log["report_markdown"]

    saved_report = json.loads(report_path.read_text())
    assert saved_report["run_id"] == run["run_id"]
    assert saved_report["team"] == "platform"
    assert saved_report["component"] == "repository"
    saved_readme = readme_path.read_text()
    assert "# Healbit Findings: platform / repository" in saved_readme
    assert "## Summary" in saved_readme
    assert "## Critical Issues" in saved_readme
    assert "## Details" in saved_readme
    assert "### repository_snapshot" in saved_readme
    assert run["report_markdown"] == saved_readme

    list_response = client.get("/api/runs")
    assert list_response.status_code == 200
    listed_runs = list_response.json()
    assert len(listed_runs) == 1
    assert listed_runs[0]["run_id"] == run["run_id"]

    detail_response = client.get(f"/api/runs/{run['run_id']}")
    assert detail_response.status_code == 200
    assert detail_response.json()["commands"][1]["id"] == "config_layout"

    reports_response = client.get("/api/reports")
    assert reports_response.status_code == 200
    report_entries = reports_response.json()
    assert len(report_entries) == 1
    assert report_entries[0]["path"].endswith(f"repository-{run['run_id']}-README.md")
    assert report_entries[0]["team"] == "platform"
    assert report_entries[0]["component"] == "repository"

    report_content_response = client.get(
        "/api/reports/content",
        params={"path": report_entries[0]["path"]},
    )
    assert report_content_response.status_code == 200
    assert "# Healbit Findings: platform / repository" in report_content_response.json()["content"]


def test_invalid_yaml_request_returns_400(tmp_path: Path) -> None:
    _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    response = client.post(
        "/api/runs",
        json={
            "commands_yaml": "commands: {}",
            "prompts_yaml": "prompts: {}",
        },
    )

    assert response.status_code == 400
    assert "commands.yaml" in response.json()["detail"]


def test_codex_cli_provider_can_be_selected(tmp_path: Path, monkeypatch) -> None:
    _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    class FakeCodexAnalyzer:
        provider_name = "codex_cli"
        model_name = "gpt-5-codex"
        is_llm = True

        def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
            return AnalysisOutput(
                summary=f"codex analyzed {len(context.results)} commands with {self.model_name}",
                report_markdown=f"# Codex Report\n\nModel: {self.model_name}\n",
            )

    monkeypatch.setitem(analyzers.ANALYZER_FACTORIES, "codex_cli", lambda request: FakeCodexAnalyzer())

    response = client.post(
        "/api/runs",
        json={
            "commands_yaml": """
commands:
  - id: codex_case
    description: Print output for codex analysis
    command: "printf codex"
""",
            "prompts_yaml": """
prompts:
  default:
    guidance: "Use codex"
""",
            "analysis_provider": "codex_cli",
            "analysis_model": "gpt-5-codex",
            "timeout_seconds": 5,
        },
    )

    assert response.status_code == 200
    run = response.json()
    assert run["requested_provider"] == "codex_cli"
    assert run["resolved_provider"] == "codex_cli"
    assert run["analysis_model"] == "gpt-5-codex"
    assert run["used_llm"] is True
    assert run["summary"] == "codex analyzed 1 commands with gpt-5-codex"
    assert run["report_markdown"] == "# Codex Report\n\nModel: gpt-5-codex\n"


def test_codex_cli_adds_skip_git_repo_check_by_default(monkeypatch) -> None:
    captured = {}

    def fake_run(command, capture_output, text, timeout):
        captured["command"] = command

        class Result:
            returncode = 0
            stdout = "ok"
            stderr = ""

        return Result()

    monkeypatch.setattr(analyzers.subprocess, "run", fake_run)
    analyzer = analyzers.CodexCLIAnalyzer(model_name="gpt-5-codex")

    output = analyzer.analyze_run(
        RunAnalysisContext(
            run_id="run-1",
            created_at="2026-01-01T00:00:00+00:00",
            team="platform",
            component="repository",
            commands=[],
            results=[
                {
                    "id": "sample",
                    "description": "desc",
                    "command": "echo ok",
                    "guidance": "analyze",
                    "exit_code": 0,
                    "stdout": "ok",
                    "stderr": "",
                    "analysis": "",
                    "status": "succeeded",
                }
            ],
            timeout_seconds=5,
        )
    )

    assert output.report_markdown == "ok"
    assert captured["command"][0:4] == ["codex", "exec", "--model", "gpt-5-codex"]
    assert "--skip-git-repo-check" in captured["command"]


def test_codex_cli_timeout_returns_json_400(tmp_path: Path, monkeypatch) -> None:
    _set_temp_log_dir(tmp_path)
    client = TestClient(app)

    class TimeoutCodexAnalyzer:
        provider_name = "codex_cli"
        model_name = "gpt-5-codex"
        is_llm = True

        def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
            raise ValueError("Codex CLI analysis timed out after 1 seconds. Increase the timeout or use a faster analysis provider.")

    monkeypatch.setitem(analyzers.ANALYZER_FACTORIES, "codex_cli", lambda request: TimeoutCodexAnalyzer())

    response = client.post(
        "/api/runs",
        json={
            "team": "platform",
            "component": "runtime",
            "analysis_provider": "codex_cli",
            "timeout_seconds": 1,
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"].startswith("Codex CLI analysis timed out")
