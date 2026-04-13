# Healbit

Healbit is a YAML-driven triage runner built around a LangGraph workflow. It executes configured shell commands, analyzes each command's output using prompt guidance, stores run logs in `triage-logs/`, and writes both JSON and Markdown findings reports into `reports/`.

## Structure

- `agent/`: LangGraph workflow, config loading, command execution, analysis, and log persistence.
- `api/`: FastAPI app and HTTP endpoints.
- `ui/`: Static single-page UI served by the API.
- `config/`: Team/component command and prompt definitions.
- `triage-logs/`: JSON logs for each run.
- `reports/`: Generated JSON and README-style findings reports for each run.

## Config format

`config/commands.yaml`

```yaml
commands:
  - id: env_check
    description: Capture Python and pip state
    command: "python --version && pip --version"
  - id: project_tree
    description: List top-level project files
    command: "find . -maxdepth 2 -type f | sort"
```

`config/prompts.yaml`

```yaml
prompts:
  default:
    system: "You are a triage analyst. Focus on concise, actionable findings."
    guidance: "Summarize the command output, highlight failures, and suggest next steps."
  by_command:
    env_check:
      guidance: "Confirm the runtime versions and note anything missing or unexpected."
    project_tree:
      guidance: "Point out missing app structure, empty folders, or suspicious gaps."
```

## Run locally

1. Install dependencies: `pip install -e .`
2. Set an LLM if you want model-based analysis: `export OPENAI_API_KEY=...`
3. Start the server: `uvicorn api.main:app --reload`
4. Open `http://127.0.0.1:8000`

If `OPENAI_API_KEY` is not set, Healbit still runs and falls back to deterministic analysis based on exit codes and captured output.

## Analysis providers

Healbit supports pluggable analysis backends selected per run:

- `auto`: use OpenAI if configured, otherwise deterministic fallback.
- `fallback`: deterministic local analysis only.
- `openai`: require `OPENAI_API_KEY` and use the configured OpenAI model.
- `codex_cli`: call local Codex CLI with `codex exec`.

For Codex CLI, make sure the `codex` binary is installed and authenticated. You can also pass an explicit model name in the UI or API request. This implementation invokes `codex exec` non-interactively and asks it to return text-only analysis.
By default it also adds `--skip-git-repo-check` so analysis can run in directories that Codex CLI does not yet trust. You can override that through the API with `codex_cli_skip_git_repo_check`.

## Reports

Each run generates:

- a detailed execution log in `triage-logs/<run_id>.json`
- a raw structured report in `reports/<team>/<component>-<run_id>.json`
- a README-style findings document in `reports/<team>/<component>-<run_id>-README.md`

The Markdown report is built from the analyzed command results, so when you use `openai` or `codex_cli`, the AI-produced findings are included directly in the generated README.

## Tests

Install test dependencies and run:

1. `pip install -e .[dev]`
2. `pytest`

## Demo

Run the included demo pack with system-oriented commands:

```bash
curl -X POST http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{
    "commands_path": "config/demo_commands.yaml",
    "prompts_path": "config/demo_prompts.yaml",
    "analysis_provider": "fallback",
    "timeout_seconds": 10
  }'
```

The demo includes `ps aux`, `pwd`, `python --version`, and a short repository snapshot.
