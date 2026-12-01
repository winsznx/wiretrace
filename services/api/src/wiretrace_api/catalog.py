"""Curated scenario catalog. In hosted mode this is the only source of executable configurations."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from wiretrace_runner.canonical import sha256_text
from wiretrace_runner.contracts import ProbeSpec, ServerConfig

from .settings import get_settings


@lru_cache
def load_catalog() -> dict[str, Any]:
    path = Path(get_settings().wiretrace_scenario_catalog)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[4] / path
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    for scenario in data["scenarios"]:
        ServerConfig.model_validate(scenario["server"])
        ProbeSpec.model_validate(scenario["probe"])
    data["digest"] = sha256_text(text)
    return data


def scenario(scenario_id: str) -> dict[str, Any] | None:
    return next((s for s in load_catalog()["scenarios"] if s["id"] == scenario_id), None)
