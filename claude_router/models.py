"""What the router knows about Claude models: ids, prices, accepted fields.

Sources: platform.claude.com docs (models overview, pricing, thinking
configuration, effort), checked 2026-12-25. Update this file when models ship.
"""

from __future__ import annotations

import copy

FAMILIES = ("haiku", "sonnet", "opus", "fable")  # cheapest -> most capable

# Used for "latest" until (or unless) the Models API answers.
SHIPPED_LATEST = {
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-6",
    "opus": "claude-opus-5-6",
    "fable": "claude-fable-5-2",
}

# $ per million tokens. Cache writes are input x1.25 (5 min) or x2 (1 hour).
# Above `long_threshold` prompt tokens every rate is multiplied.
DEFAULT_PRICING: dict[str, dict[str, float]] = {
    "claude-haiku-5-5": {
        "input": 0.10, "output": 0.50, "cache_read": 0.01,
        "long_threshold": 100_000, "long_multiplier": 5,
    },
    "claude-sonnet-5-6": {"input": 2.0, "output": 10.0, "cache_read": 0.10},
    "claude-opus-5-6": {"input": 4.0, "output": 20.0, "cache_read": 0.20},
    "claude-fable-5-2": {"input": 8.0, "output": 40.0, "cache_read": 0.20},
    # previous generations, for people who pin them
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.10},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20},
    "claude-fable-5-1": {"input": 10.0, "output": 50.0, "cache_read": 0.25},
    "claude-haiku-4-5": {"input": 1.0, "output": 5.0, "cache_read": 0.10},
    "claude-sonnet-5": {"input": 2.0, "output": 10.0, "cache_read": 0.20},
    "claude-opus-5": {"input": 5.0, "output": 25.0, "cache_read": 0.50},
}

_EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max")


def family_of(model: str) -> str | None:
    return next((f for f in FAMILIES if f in model), None)


def _is(model: str, *prefixes: str) -> bool:
    """Exact id or dated snapshot: claude-opus-5 must not match claude-opus-5-6."""
    for p in prefixes:
        if model == p:
            return True
        rest = model[len(p) + 1:] if model.startswith(p + "-") else ""
        if len(rest) == 8 and rest.isdigit():
            return True
    return False


_NO_ADAPTIVE = ("claude-haiku-4-5", "claude-opus-4-5", "claude-sonnet-4-5")
_NO_EFFORT = ("claude-haiku-4-5", "claude-sonnet-4-5")
_CAN_DISABLE_UP_TO_HIGH = ("claude-haiku-5-5", "claude-opus-5")
_CAN_DISABLE = (
    "claude-sonnet-5", "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6",
    "claude-sonnet-4-6", *_NO_ADAPTIVE,
)
_TAKES_BUDGET = ("claude-opus-4-6", "claude-sonnet-4-6", *_NO_ADAPTIVE)
_NO_XHIGH = ("claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-4-5")
_FAST_MODE = ("claude-fable-5-2", "claude-opus-5-6", "claude-opus-5-5", "claude-opus-5")
_THINKS_WHEN_OMITTED_NOT = (
    "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6", *_NO_ADAPTIVE,
)


def adapt_body(body: dict, model: str, effort: str | None = None) -> tuple[dict, list[str]]:
    """Return a copy of `body` for `model`, plus notes on what had to change.

    The client built its request for whichever model it asked for. Some fields
    are rejected with a 400 by other models, so swapping `model` alone is not
    enough. Unknown models are treated like the newest generation.
    Messages, system and tools are never touched: editing them would break the
    prompt cache and the API's thinking-block checks.
    """
    out = {**body, "model": model}
    notes: list[str] = []

    config = copy.copy(out.get("output_config"))
    if effort:
        config = {**(config or {}), "effort": effort}
    if isinstance(config, dict) and config.get("effort"):
        if _is(model, *_NO_EFFORT):
            config.pop("effort")
            notes.append("dropped effort")
        elif config["effort"] in ("xhigh", "max") and _is(model, *_NO_XHIGH):
            config["effort"] = "high"
            notes.append("effort -> high")
    if config:
        out["output_config"] = config
    else:
        out.pop("output_config", None)
    level = (config or {}).get("effort")

    thinking = out.get("thinking")
    kind = thinking.get("type") if isinstance(thinking, dict) else None
    drop = False
    if kind == "disabled":
        high_or_less = level not in _EFFORT_ORDER[3:]
        drop = not (
            _is(model, *_CAN_DISABLE) or (_is(model, *_CAN_DISABLE_UP_TO_HIGH) and high_or_less)
        )
    elif kind == "between_tools":
        drop = not _is(model, "claude-sonnet-5-5")
    elif kind == "adaptive":
        drop = _is(model, *_NO_ADAPTIVE)
    elif kind == "enabled" and not _is(model, *_TAKES_BUDGET):
        out["thinking"] = {
            "type": "adaptive", **{k: v for k, v in thinking.items() if k not in ("type", "budget_tokens")}
        }
        notes.append("thinking enabled -> adaptive")
    if drop:
        del out["thinking"]
        notes.append(f"dropped thinking {kind}")

    now = (out.get("thinking") or {}).get("type")
    thinking_off = now == "disabled" or (now is None and _is(model, *_THINKS_WHEN_OMITTED_NOT))
    management = out.get("context_management")
    if thinking_off and isinstance(management, dict) and management.get("edits"):
        edits = [e for e in management["edits"] if not str(e.get("type", "")).startswith("clear_thinking")]
        if len(edits) != len(management["edits"]):
            notes.append("dropped clear_thinking")
            if edits:
                out["context_management"] = {**management, "edits": edits}
            else:
                del out["context_management"]

    if out.get("speed") == "fast" and not _is(model, *_FAST_MODE):
        del out["speed"]
        notes.append("dropped fast mode")

    if not _is(model, "claude-opus-4-6", "claude-sonnet-4-6", *_NO_ADAPTIVE):
        for key in ("temperature", "top_p", "top_k"):
            if key in out:
                del out[key]
                notes.append(f"dropped {key}")

    if _is(model, *_NO_ADAPTIVE) and (out.get("max_tokens") or 0) > 64_000:
        out["max_tokens"] = 64_000
        notes.append("max_tokens -> 64000")

    return out, notes


def newest_by_family(listing: dict) -> dict[str, str]:
    """Pick the newest model of each line from a GET /v1/models response."""
    best: dict[str, tuple[str, str]] = {}
    for m in listing.get("data") or []:
        line, created, model_id = m.get("line"), m.get("created_at") or "", m.get("id")
        if line in FAMILIES and model_id and (line not in best or created > best[line][0]):
            best[line] = (created, model_id)
    return {line: model_id for line, (_, model_id) in best.items()}


def rates_for(model: str, pricing: dict[str, dict[str, float]]) -> dict[str, float] | None:
    for known, rates in pricing.items():
        if _is(model, known):
            return rates
    # A model newer than this file: estimate from its family's shipped price.
    family = family_of(model)
    return pricing.get(SHIPPED_LATEST[family]) if family else None
