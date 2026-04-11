"""
Config loader — reads config.yaml and exposes a singleton.
Zero values are hardcoded anywhere else in the project.
"""
from __future__ import annotations
import os
from pathlib import Path
from functools import lru_cache
from typing import Any

import yaml


CONFIG_PATH = Path(__file__).parent / "config.yaml"


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """Load and cache config.yaml. Merges env-var overrides."""
    with open(CONFIG_PATH, "r") as f:
        cfg = yaml.safe_load(f)

    # Allow env-var overrides for any top-level key using prefix TECHCORP_
    # e.g. TECHCORP_LLM__PROVIDER=groq overrides cfg["llm"]["provider"]
    for key, value in os.environ.items():
        if key.startswith("TECHCORP_"):
            parts = key[len("TECHCORP_"):].lower().split("__")
            _set_nested(cfg, parts, value)

    return cfg


def _set_nested(d: dict, keys: list[str], value: str) -> None:
    for key in keys[:-1]:
        d = d.setdefault(key, {})
    # Try to cast to int/float/bool if possible
    d[keys[-1]] = _cast(value)


def _cast(value: str) -> Any:
    if value.lower() in ("true", "yes"):
        return True
    if value.lower() in ("false", "no"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def get(path: str, default: Any = None) -> Any:
    """
    Dot-notation getter.
    e.g. get("llm.provider") → "ollama"
         get("tools.failure_rate") → 0.05
    """
    cfg = load_config()
    keys = path.split(".")
    current = cfg
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current
