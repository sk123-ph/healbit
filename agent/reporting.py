from __future__ import annotations

import json
from pathlib import Path


REPORTS_DIR = Path("reports")


def _render_markdown_report(run_result: dict) -> str:
    if run_result.get("report_markdown"):
        markdown = run_result["report_markdown"].strip()
        return markdown + "\n"
    team = run_result.get("team") or "ad_hoc"
    component = run_result.get("component") or "manual"
    lines = [
        f"# Healbit Findings: {team} / {component}",
        "",
        f"- Run ID: `{run_result['run_id']}`",
        f"- Created At: `{run_result['created_at']}`",
        f"- Provider: `{run_result['resolved_provider']}`",
        f"- Model: `{run_result.get('analysis_model') or 'n/a'}`",
        f"- Summary: {run_result['summary']}",
        "",
        "## Findings",
        "",
    ]
    for item in run_result["commands"]:
        lines.extend(
            [
                f"### {item['id']}",
                "",
                f"- Description: {item['description']}",
                f"- Command: `{item['command']}`",
                f"- Status: `{item['status']}`",
                f"- Exit Code: `{item['exit_code']}`",
                f"- Guidance: {item['guidance']}",
                "",
                "Analysis:",
                item["analysis"],
                "",
            ]
        )
        stdout = (item["stdout"] or "").strip()
        stderr = (item["stderr"] or "").strip()
        if stdout:
            lines.extend(["Stdout excerpt:", "```text", stdout[:1200], "```", ""])
        if stderr:
            lines.extend(["Stderr excerpt:", "```text", stderr[:1200], "```", ""])
    return "\n".join(lines).strip() + "\n"


def write_report(run_result: dict) -> list[Path]:
    team = run_result.get("team") or "ad_hoc"
    component = run_result.get("component") or "manual"
    target_dir = REPORTS_DIR / team
    target_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{component}-{run_result['run_id']}"
    json_path = target_dir / f"{stem}.json"
    markdown_path = target_dir / f"{stem}-README.md"
    json_path.write_text(json.dumps(run_result, indent=2))
    markdown_path.write_text(_render_markdown_report(run_result))
    return [json_path, markdown_path]


def list_reports() -> list[dict]:
    if not REPORTS_DIR.exists():
        return []
    reports = []
    for path in sorted(REPORTS_DIR.glob("**/*-README.md"), reverse=True):
        if not path.is_file():
            continue
        relative = path.relative_to(REPORTS_DIR)
        stem = path.stem.removesuffix("-README")
        if "-" in stem:
            component, run_id = stem.rsplit("-", 1)
        else:
            component, run_id = stem, ""
        team = relative.parts[0] if len(relative.parts) > 1 else "ad_hoc"
        created_at = None
        json_path = path.with_name(f"{stem}.json")
        if json_path.exists() and json_path.is_file():
            try:
                payload = json.loads(json_path.read_text())
                created_at = payload.get("created_at")
            except Exception:
                created_at = None
        reports.append(
            {
                "path": str(relative),
                "team": team,
                "component": component,
                "run_id": run_id,
                "title": f"{team} / {component}",
                "created_at": created_at,
            }
        )
    return reports


def read_report(report_path: str) -> dict:
    path = (REPORTS_DIR / report_path).resolve()
    reports_root = REPORTS_DIR.resolve()
    if not str(path).startswith(str(reports_root)):
        raise FileNotFoundError("Report path is outside the reports directory.")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Report '{report_path}' was not found.")
    return {
        "path": report_path,
        "content": path.read_text(),
    }
