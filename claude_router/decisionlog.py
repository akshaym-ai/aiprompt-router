"""Append-only JSONL log of routing decisions. Never contains prompt text."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .config import Config
from .models import rates_for

_lock = threading.Lock()


def prompt_tokens(usage: dict) -> int:
    return sum(
        usage.get(k) or 0
        for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    )


def estimate_cost(model: str, usage: dict | None, cfg: Config) -> float | None:
    """List-price estimate, pricing cache reads and 5m/1h writes separately."""
    if not usage:
        return None
    rates = rates_for(model, cfg.pricing)
    if not rates:
        return None
    base = rates.get("input", 0.0)
    written = usage.get("cache_creation_input_tokens") or 0
    written_1h = min((usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0, written)
    total = (
        (usage.get("input_tokens") or 0) * base
        + (written - written_1h) * base * 1.25
        + written_1h * base * 2
        + (usage.get("cache_read_input_tokens") or 0) * rates.get("cache_read", base * 0.1)
        + (usage.get("output_tokens") or 0) * rates.get("output", 0.0)
    )
    if prompt_tokens(usage) > rates.get("long_threshold", float("inf")):
        total *= rates.get("long_multiplier", 1)
    if usage.get("speed") == "fast":
        total *= 2
    return round(total / 1_000_000, 8)


def append(record: dict, cfg: Config) -> None:
    line = json.dumps({"ts": time.time(), **record}, ensure_ascii=False)
    path = Path(cfg.decisions_path).expanduser()
    with _lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass  # logging must never take down the proxy
