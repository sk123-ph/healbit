from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Protocol

from agent.models import AnalysisOutput, PromptBlock, RunAnalysisContext, RunRequest

try:
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - dependency can be absent at runtime
    ChatOpenAI = None


class Analyzer(Protocol):
    provider_name: str
    model_name: str | None
    is_llm: bool

    def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
        ...


def build_analysis_prompt(context: RunAnalysisContext) -> str:
    prompt = context.prompt
    system_prompt = prompt.system or "You are a concise triage analyst."
    command_sections = []
    for result in context.results:
        command_sections.extend(
            [
                f"Command ID: {result.id}",
                f"Description: {result.description}",
                f"Shell Command: {result.command}",
                f"Exit Code: {result.exit_code}",
                f"Status: {result.status}",
                f"Guidance: {result.guidance or 'None'}",
                "Stdout:",
                result.stdout[:4000] or "<empty>",
                "Stderr:",
                result.stderr[:2000] or "<empty>",
                "",
            ]
        )
    return "\n".join(
        [
            system_prompt,
            "",
            "Analyze the full command run.",
            "Do not modify files, run commands, or propose patches.",
            "Return markdown only.",
            "Use exactly these top-level sections in this order: # Healbit Findings..., ## Summary, ## Critical Issues, ## Details, ## Next Step.",
            "Under Critical Issues, use bullet points. If there are no critical issues, write '- No critical issues found.'",
            "Under Details, organize evidence by command with concise headings and supporting excerpts.",
            "",
            f"Run ID: {context.run_id}",
            f"Team: {context.team or 'ad_hoc'}",
            f"Component: {context.component or 'manual'}",
            f"Objective: {prompt.objective or 'Assess the collected command outputs for actionable triage findings.'}",
            f"Component Context: {prompt.component_context or 'None provided.'}",
            f"General Guidance: {prompt.guidance or 'None provided.'}",
            f"Report Instructions: {prompt.report_instructions or 'Summarize findings, risks, and next steps.'}",
            f"Output Format: {prompt.output_format or 'Markdown report with summary, findings, and next steps.'}",
            "",
            "Collected command results:",
            "",
            *command_sections,
            "Write a concise markdown triage report that synthesizes the entire run and follows the required section structure.",
        ]
    )


def build_fallback_report(context: RunAnalysisContext) -> AnalysisOutput:
    failures = [item for item in context.results if item.status == "failed"]
    if not context.results:
        summary = "No commands were executed."
    elif not failures:
        summary = f"All {len(context.results)} commands completed successfully."
    else:
        ids = ", ".join(item.id for item in failures)
        summary = f"{len(failures)} of {len(context.results)} commands failed: {ids}."

    lines = [
        f"# Healbit Findings: {context.team or 'ad_hoc'} / {context.component or 'manual'}",
        "",
        "## Summary",
        "",
        f"- {summary}",
        f"- Run ID: `{context.run_id}`",
        f"- Created At: `{context.created_at}`",
        f"- Provider: `fallback`",
    ]
    if context.prompt.objective:
        lines.append(f"- Objective: {context.prompt.objective}")
    if context.prompt.component_context:
        lines.append(f"- Component Context: {context.prompt.component_context}")
    lines.extend(["", "## Critical Issues", ""])
    if failures:
        for item in failures:
            lines.append(f"- `{item.id}` failed with exit code `{item.exit_code}` and should be investigated first.")
    else:
        lines.append("- No critical issues found.")
    lines.extend(["", "## Details", ""])
    for item in context.results:
        lines.extend(
            [
                f"### {item.id}",
                "",
                f"- Description: {item.description}",
                f"- Command: `{item.command}`",
                f"- Status: `{item.status}`",
                f"- Exit Code: `{item.exit_code}`",
                f"- Guidance: {item.guidance or 'None provided.'}",
                "",
                "Observations:",
                (
                    "Command succeeded."
                    if item.exit_code == 0
                    else "Command failed and should be investigated."
                ),
                "",
            ]
        )
        stdout = item.stdout.strip()
        stderr = item.stderr.strip()
        if stdout:
            lines.extend(["Stdout excerpt:", "```text", stdout[:1200], "```", ""])
        if stderr:
            lines.extend(["Stderr excerpt:", "```text", stderr[:1200], "```", ""])
    lines.extend(["## Next Step", ""])
    if failures:
        lines.append(f"- Start with `{failures[0].id}` and resolve the failure before trusting the rest of the analysis.")
    else:
        lines.append("- Use the details section to identify the highest-value hardening or cleanup task for this component.")
    lines.append("")
    return AnalysisOutput(summary=summary, report_markdown="\n".join(lines))


class FallbackAnalyzer:
    provider_name = "fallback"
    model_name = None
    is_llm = False

    def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
        return build_fallback_report(context)


class OpenAIAnalyzer:
    provider_name = "openai"
    is_llm = True

    def __init__(self, model_name: str | None = None) -> None:
        if ChatOpenAI is None:
            raise ValueError("OpenAI analysis is unavailable because langchain_openai is not installed.")
        if not os.getenv("OPENAI_API_KEY"):
            raise ValueError("OpenAI analysis requires OPENAI_API_KEY to be set.")
        self.model_name = model_name or os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        self._llm = ChatOpenAI(model=self.model_name, temperature=0)

    def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
        messages = []
        if context.prompt.system:
            messages.append(("system", context.prompt.system))
        messages.append(("human", build_analysis_prompt(context)))
        response = self._llm.invoke(messages)
        content = response.content if isinstance(response.content, str) else str(response.content)
        return AnalysisOutput(summary="Run analyzed successfully.", report_markdown=content)


class CodexCLIAnalyzer:
    provider_name = "codex_cli"
    is_llm = True

    def __init__(
        self,
        binary: str = "codex",
        model_name: str | None = None,
        skip_git_repo_check: bool = True,
        extra_args: list[str] | None = None,
    ) -> None:
        self.binary = binary
        self.model_name = model_name
        self.skip_git_repo_check = skip_git_repo_check
        self.extra_args = extra_args or []

    def analyze_run(self, context: RunAnalysisContext) -> AnalysisOutput:
        command = [self.binary, "exec"]
        if self.model_name:
            command.extend(["--model", self.model_name])
        if self.skip_git_repo_check:
            command.append("--skip-git-repo-check")
        command.extend(self.extra_args)
        command.append(build_analysis_prompt(context))
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=context.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(
                f"Codex CLI analysis timed out after {context.timeout_seconds} seconds. "
                "Increase the timeout or use a faster analysis provider."
            ) from exc
        if completed.returncode != 0:
            stderr = completed.stderr.strip() or "No stderr captured."
            raise ValueError(f"Codex CLI analysis failed with exit code {completed.returncode}: {stderr}")
        output = completed.stdout.strip() or "Codex CLI returned no output."
        return AnalysisOutput(summary="Run analyzed successfully.", report_markdown=output)


@dataclass(frozen=True)
class ResolvedAnalyzer:
    analyzer: Analyzer
    requested_provider: str
    resolved_provider: str
    model_name: str | None
    used_llm: bool


def _build_openai_analyzer(request: RunRequest) -> OpenAIAnalyzer:
    return OpenAIAnalyzer(model_name=request.analysis_model)


def _build_codex_cli_analyzer(request: RunRequest) -> CodexCLIAnalyzer:
    return CodexCLIAnalyzer(
        binary=request.codex_cli_binary,
        model_name=request.analysis_model,
        skip_git_repo_check=request.codex_cli_skip_git_repo_check,
        extra_args=request.codex_cli_args,
    )


ANALYZER_FACTORIES = {
    "fallback": lambda request: FallbackAnalyzer(),
    "openai": _build_openai_analyzer,
    "codex_cli": _build_codex_cli_analyzer,
}


def resolve_analyzer(request: RunRequest) -> ResolvedAnalyzer:
    requested_provider = request.analysis_provider
    if requested_provider == "auto":
        try:
            analyzer = _build_openai_analyzer(request)
            return ResolvedAnalyzer(
                analyzer=analyzer,
                requested_provider=requested_provider,
                resolved_provider=analyzer.provider_name,
                model_name=analyzer.model_name,
                used_llm=analyzer.is_llm,
            )
        except ValueError:
            analyzer = FallbackAnalyzer()
            return ResolvedAnalyzer(
                analyzer=analyzer,
                requested_provider=requested_provider,
                resolved_provider=analyzer.provider_name,
                model_name=analyzer.model_name,
                used_llm=analyzer.is_llm,
            )

    factory = ANALYZER_FACTORIES.get(requested_provider)
    if factory is None:
        raise ValueError(
            f"Unsupported analysis provider '{requested_provider}'. "
            "Use one of: auto, fallback, openai, codex_cli."
        )
    analyzer = factory(request)
    return ResolvedAnalyzer(
        analyzer=analyzer,
        requested_provider=requested_provider,
        resolved_provider=analyzer.provider_name,
        model_name=analyzer.model_name,
        used_llm=analyzer.is_llm,
    )
