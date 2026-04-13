from __future__ import annotations

from pathlib import Path


CONFIG_ROOT = Path("config/teams")


def _component_paths(team: str, component: str) -> tuple[Path, Path]:
    base = CONFIG_ROOT / team / component
    return base / "commands.yaml", base / "prompts.yaml"


def list_team_components() -> list[dict]:
    if not CONFIG_ROOT.exists():
        return []
    items: list[dict] = []
    for team_dir in sorted(path for path in CONFIG_ROOT.iterdir() if path.is_dir()):
        components = []
        for component_dir in sorted(path for path in team_dir.iterdir() if path.is_dir()):
            commands_path, prompts_path = _component_paths(team_dir.name, component_dir.name)
            if commands_path.exists() and prompts_path.exists():
                components.append(
                    {
                        "name": component_dir.name,
                        "commands_path": str(commands_path),
                        "prompts_path": str(prompts_path),
                    }
                )
        items.append({"team": team_dir.name, "components": components})
    return items


def resolve_team_component(team: str, component: str) -> tuple[str, str]:
    commands_path, prompts_path = _component_paths(team, component)
    if not commands_path.exists() or not prompts_path.exists():
        raise FileNotFoundError(
            f"Missing config for team '{team}' component '{component}'. "
            f"Expected {commands_path} and {prompts_path}."
        )
    return str(commands_path), str(prompts_path)
