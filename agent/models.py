from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CommandDefinition(BaseModel):
    id: str
    description: str
    command: str


class PromptBlock(BaseModel):
    system: str | None = None
    guidance: str = ""
    objective: str = ""
    component_context: str = ""
    report_instructions: str = ""
    output_format: str = ""


class PromptsDefinition(BaseModel):
    default: PromptBlock = Field(default_factory=PromptBlock)
    by_command: dict[str, PromptBlock] = Field(default_factory=dict)


class CommandExecution(BaseModel):
    id: str
    description: str
    command: str
    guidance: str
    exit_code: int
    stdout: str
    stderr: str
    analysis: str
    status: str


class AnalysisOutput(BaseModel):
    summary: str
    report_markdown: str
    findings: list[dict[str, Any]] = Field(default_factory=list)


class RunAnalysisContext(BaseModel):
    run_id: str
    created_at: str
    team: str | None = None
    component: str | None = None
    prompt: PromptBlock = Field(default_factory=PromptBlock)
    commands: list[CommandDefinition]
    results: list[CommandExecution]
    timeout_seconds: int


class RunRequest(BaseModel):
    team: str | None = None
    component: str | None = None
    commands_yaml: str | None = None
    prompts_yaml: str | None = None
    commands_path: str = "config/commands.yaml"
    prompts_path: str = "config/prompts.yaml"
    timeout_seconds: int = 60
    analysis_provider: Literal["auto", "fallback", "openai", "codex_cli"] = "auto"
    analysis_model: str | None = None
    codex_cli_binary: str = "codex"
    codex_cli_skip_git_repo_check: bool = True
    codex_cli_args: list[str] = Field(default_factory=list)


class RunLog(BaseModel):
    run_id: str
    created_at: datetime
    team: str | None = None
    component: str | None = None
    timeout_seconds: int
    requested_provider: str
    resolved_provider: str
    analysis_model: str | None = None
    used_llm: bool
    summary: str
    report_markdown: str = ""
    commands: list[CommandExecution]

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
