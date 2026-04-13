from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from agent.analyzers import resolve_analyzer
from agent.config import load_commands, load_prompts
from agent.config_registry import resolve_team_component
from agent.logging_utils import write_run_log
from agent.models import CommandDefinition, CommandExecution, PromptBlock, RunAnalysisContext, RunLog, RunRequest
from agent.reporting import write_report


class GraphState(TypedDict):
    run_id: str
    created_at: str
    team: str | None
    component: str | None
    timeout_seconds: int
    analyzer: object
    requested_provider: str
    resolved_provider: str
    analysis_model: str | None
    commands: list[CommandDefinition]
    prompts_default: PromptBlock
    prompts_by_command: dict[str, PromptBlock]
    current_index: int
    current_result: dict | None
    results: list[dict]
    used_llm: bool
    summary: str
    final_report_markdown: str


def _get_prompt_for_command(
    command_id: str,
    default_prompt: PromptBlock,
    by_command: dict[str, PromptBlock],
) -> PromptBlock:
    override = by_command.get(command_id)
    if not override:
        return default_prompt
    return PromptBlock(
        system=override.system or default_prompt.system,
        guidance=override.guidance or default_prompt.guidance,
    )


def _load_request(request: RunRequest) -> GraphState:
    commands_path = request.commands_path
    prompts_path = request.prompts_path
    if request.team and request.component:
        commands_path, prompts_path = resolve_team_component(request.team, request.component)
    commands = load_commands(request.commands_yaml, commands_path)
    prompts = load_prompts(request.prompts_yaml, prompts_path)
    analyzer = resolve_analyzer(request)
    return GraphState(
        run_id=uuid4().hex,
        created_at=datetime.now(UTC).isoformat(),
        team=request.team,
        component=request.component,
        timeout_seconds=request.timeout_seconds,
        analyzer=analyzer.analyzer,
        requested_provider=analyzer.requested_provider,
        resolved_provider=analyzer.resolved_provider,
        analysis_model=analyzer.model_name,
        commands=commands,
        prompts_default=prompts.default,
        prompts_by_command=prompts.by_command,
        current_index=0,
        current_result=None,
        results=[],
        used_llm=analyzer.used_llm,
        summary="",
        final_report_markdown="",
    )


def _route_next(state: GraphState) -> str:
    return "execute" if state["current_index"] < len(state["commands"]) else "analyze_run"


def _execute_command(state: GraphState) -> GraphState:
    command = state["commands"][state["current_index"]]
    prompt = _get_prompt_for_command(command.id, state["prompts_default"], state["prompts_by_command"])
    try:
        completed = subprocess.run(
            command.command,
            shell=True,
            executable="/bin/zsh",
            capture_output=True,
            text=True,
            timeout=state["timeout_seconds"],
        )
        exit_code = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code = 124
        stdout = exc.stdout or ""
        stderr = f"Command timed out after {state['timeout_seconds']} seconds."

    result = {
        "id": command.id,
        "description": command.description,
        "command": command.command,
        "guidance": prompt.guidance,
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "analysis": "",
        "status": "succeeded" if exit_code == 0 else "failed",
    }
    state["current_result"] = result
    return state


def _analyze_result(state: GraphState) -> GraphState:
    result = state["current_result"]
    if result is None:
        raise ValueError("No current result available for analysis.")
    prompt = _get_prompt_for_command(result["id"], state["prompts_default"], state["prompts_by_command"])
    result["analysis"] = ""
    state["results"].append(result)
    state["current_result"] = None
    state["current_index"] += 1
    return state


def _analyze_run(state: GraphState) -> GraphState:
    context = RunAnalysisContext(
        run_id=state["run_id"],
        created_at=state["created_at"],
        team=state["team"],
        component=state["component"],
        prompt=state["prompts_default"],
        commands=state["commands"],
        results=[CommandExecution.model_validate(item) for item in state["results"]],
        timeout_seconds=state["timeout_seconds"],
    )
    output = state["analyzer"].analyze_run(context)
    state["summary"] = output.summary
    state["final_report_markdown"] = output.report_markdown
    return state


def _finalize(state: GraphState) -> GraphState:
    run_log = RunLog(
        run_id=state["run_id"],
        created_at=datetime.fromisoformat(state["created_at"]),
        team=state["team"],
        component=state["component"],
        timeout_seconds=state["timeout_seconds"],
        requested_provider=state["requested_provider"],
        resolved_provider=state["resolved_provider"],
        analysis_model=state["analysis_model"],
        used_llm=state["used_llm"],
        summary=state["summary"],
        report_markdown=state["final_report_markdown"],
        commands=[CommandExecution.model_validate(item) for item in state["results"]],
    )
    write_run_log(run_log)
    write_report(
        {
            "run_id": state["run_id"],
            "created_at": state["created_at"],
            "team": state["team"],
            "component": state["component"],
            "timeout_seconds": state["timeout_seconds"],
            "requested_provider": state["requested_provider"],
            "resolved_provider": state["resolved_provider"],
            "analysis_model": state["analysis_model"],
            "used_llm": state["used_llm"],
            "summary": state["summary"],
            "report_markdown": state["final_report_markdown"],
            "commands": state["results"],
        }
    )
    return state


def compile_graph():
    workflow = StateGraph(GraphState)
    workflow.add_node("execute", _execute_command)
    workflow.add_node("analyze", _analyze_result)
    workflow.add_node("analyze_run", _analyze_run)
    workflow.add_node("finalize", _finalize)
    workflow.add_conditional_edges(START, _route_next, {"execute": "execute", "analyze_run": "analyze_run"})
    workflow.add_edge("execute", "analyze")
    workflow.add_conditional_edges("analyze", _route_next, {"execute": "execute", "analyze_run": "analyze_run"})
    workflow.add_edge("analyze_run", "finalize")
    workflow.add_edge("finalize", END)
    return workflow.compile()


def run_triage(request: RunRequest) -> dict:
    graph = compile_graph()
    initial_state = _load_request(request)
    final_state = graph.invoke(initial_state)
    return {
        "run_id": final_state["run_id"],
        "created_at": final_state["created_at"],
        "team": final_state["team"],
        "component": final_state["component"],
        "timeout_seconds": final_state["timeout_seconds"],
        "requested_provider": final_state["requested_provider"],
        "resolved_provider": final_state["resolved_provider"],
        "analysis_model": final_state["analysis_model"],
        "used_llm": final_state["used_llm"],
        "summary": final_state["summary"],
        "report_markdown": final_state["final_report_markdown"],
        "commands": final_state["results"],
    }
