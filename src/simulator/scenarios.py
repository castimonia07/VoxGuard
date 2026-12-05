"""Loader for structured voice agent simulation scenarios."""

import json
from pathlib import Path
from typing import Any

_DEFAULT_SCENARIOS_PATH = Path(__file__).resolve().parents[2] / "data" / "scenarios" / "default_scenarios.json"


def load_scenarios(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or _DEFAULT_SCENARIOS_PATH
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def get_scenario_by_id(scenario_id: str) -> dict[str, Any] | None:
    for item in load_scenarios():
        if item["scenario_id"] == scenario_id:
            return item
    return None
