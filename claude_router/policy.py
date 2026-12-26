"""Decide which model a request goes to.

Sticky routing (the default): one decision per prompt per conversation, held
through the tool loop that prompt starts. Moving to a more capable model is
always allowed on a new prompt. Moving to a cheaper one must pay for itself,
because each model has its own prompt cache and the whole conversation has to
be written again for the new one.

Two strategies choose the model for a new prompt:
  start_cheap  begin on the cheapest model and move up on evidence of trouble
  score        map a 0-1 complexity score to a tier
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from .classifier import ClassifierResult
from .config import Config
from .decisionlog import prompt_tokens
from .models import rates_for

_INTERCEPT_ACTIONS = {"suggest", "block"}
_MAX_CONVERSATIONS = 1000


@dataclass
class Decision:
    model: str
    reason: str
    fallback_used: bool = False
    quality_action: str = "off"
    intercept: dict | None = None  # returned to the caller instead of forwarding
    classifier: ClassifierResult | None = None
    previous_model: str | None = None

    def as_log_dict(self) -> dict:
        return {
            "model": self.model,
            "reason": self.reason,
            "fallback_used": self.fallback_used,
            "quality_action": self.quality_action,
            "intercepted": self.intercept is not None,
            "switched_from": self.previous_model if self.previous_model != self.model else None,
            "classifier": self.classifier.as_log_dict() if self.classifier else None,
        }


@dataclass
class Conversation:
    """What we remember about one main thread or subagent."""

    model: str | None = None
    prompt_key: str | None = None
    compacted: bool = False
    failures_handled: int = 0  # length of a failure streak we already moved up for
    context_tokens: int = 0
    output_tokens: int = 500  # recent average per request
    cache_ttl_s: int = 300
    # model -> (when last used, tokens cached then)
    caches: dict[str, tuple[float, int]] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def cached_tokens(self, model: str, now: float) -> int:
        used_at, tokens = self.caches.get(model, (0.0, 0))
        return min(tokens, self.context_tokens) if now - used_at < self.cache_ttl_s else 0

    def record_usage(self, model: str, usage: dict | None, now: float | None = None) -> None:
        total = prompt_tokens(usage or {})
        if not usage or not total:
            return
        output = usage.get("output_tokens") or 0
        self.context_tokens = total + output
        self.output_tokens = round(0.7 * self.output_tokens + 0.3 * output)
        written = usage.get("cache_creation") or {}
        if written.get("ephemeral_1h_input_tokens"):
            self.cache_ttl_s = 3600
        elif written.get("ephemeral_5m_input_tokens"):
            self.cache_ttl_s = 300
        cached = (usage.get("cache_read_input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0)
        self.caches[model] = (now or time.time(), cached)


class Conversations:
    """Bounded, in-memory. Losing an entry only means one fresh decision."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, Conversation] = OrderedDict()

    def get(self, key: str) -> Conversation:
        conversation = self._items.setdefault(key, Conversation())
        self._items.move_to_end(key)
        while len(self._items) > _MAX_CONVERSATIONS:
            self._items.popitem(last=False)
        return conversation

    def peek(self, key: str) -> Conversation | None:
        return self._items.get(key)


def decide(result: ClassifierResult, cfg: Config, latest: dict[str, str] | None = None) -> Decision:
    """Score -> model, ignoring any conversation."""
    if not result.ok:
        return Decision(
            model=cfg.resolve(cfg.default_model, latest),
            reason=f"classifier unavailable ({result.error}); using default_model",
            fallback_used=True,
            classifier=result,
        )
    if cfg.strategy == "start_cheap":
        if result.risky or result.broad:
            why = " and ".join(w for w, on in (("risky", result.risky), ("broad", result.broad)) if on)
            return Decision(cfg.at_least(cfg.careful, latest), f"{why} work: starting careful", classifier=result)
        return Decision(cfg.at_least(cfg.start, latest), "starting cheap", classifier=result)
    tiers = cfg.active_tiers()
    tier = next((t for t in tiers if result.complexity <= t.max_complexity), None)
    if tier:
        reason = f"complexity {result.complexity:.2f} <= {tier.max_complexity:.2f}"
    else:
        tier = tiers[-1]
        reason = f"complexity {result.complexity:.2f} above all tiers -> top tier"
    decision = Decision(model=cfg.resolve(tier.model, latest), reason=reason, classifier=result)

    action = cfg.prompt_quality_action
    if action != "off" and result.quality < cfg.quality_floor:
        decision.quality_action = action
        decision.reason += f"; low prompt quality {result.quality:.2f} -> action '{action}'"
        if action in _INTERCEPT_ACTIONS:
            decision.intercept = _intercept_message(action, result)
    return decision


def decide_sticky(
    result: ClassifierResult,
    conversation: Conversation,
    cfg: Config,
    latest: dict[str, str] | None = None,
    now: float | None = None,
) -> Decision:
    """Score -> model for a new prompt in a conversation we may already know."""
    current = conversation.model

    def keep(reason: str, fallback: bool = False) -> Decision:
        return Decision(
            model=current, reason=reason, fallback_used=fallback, classifier=result, previous_model=current
        )

    if result.ok and result.kind == "complaint" and cfg.move_up_on_complaint:
        if not current:
            return Decision(
                cfg.at_least(cfg.careful, latest), "complaint with no known model: starting careful", classifier=result
            )
        higher = next_up(current, cfg, latest)
        if higher:
            return Decision(higher, "you said it went wrong: moving up", classifier=result, previous_model=current)
        return keep("you said it went wrong, but already on the strongest model")

    if result.ok and result.follow_up:
        if current:
            return keep("follow-up: keeping current model")
        # With nothing to follow, it is just a vague prompt.
        vague = decide(result, cfg, latest)
        if vague.intercept:
            return vague
        return Decision(
            model=cfg.resolve(cfg.default_model, latest),
            reason="follow-up with no known model; using default_model",
            classifier=result,
        )
    if not result.ok and current:
        return keep(f"classifier unavailable ({result.error}); keeping current model", True)

    wanted = decide(result, cfg, latest)
    wanted.previous_model = current
    if wanted.intercept or not current or wanted.model == current:
        return wanted

    if cfg.strategy == "score":  # tiers may name exact ids
        order = [cfg.resolve(t.model, latest) for t in cfg.active_tiers()]
    else:
        order = cfg.ladder(latest)
    if current not in order or order.index(wanted.model) > order.index(current):
        wanted.reason += "; moving up" if current in order else ""
        return wanted
    if conversation.compacted:
        wanted.reason += "; moving down after compaction"
        return wanted

    saving = switch_saving(conversation, current, wanted.model, cfg, now or time.time())
    if saving is not None and saving > 0:
        wanted.reason += f"; moving down saves about ${saving:.3f} over {cfg.sticky_horizon} requests"
        return wanted
    why = "unknown prices" if saving is None else f"would cost about ${-saving:.3f} more"
    return keep(f"{wanted.reason}; keeping current model, moving down {why}")


def next_up(model: str, cfg: Config, latest: dict[str, str] | None = None) -> str | None:
    ladder = cfg.ladder(latest)
    if model not in ladder:
        return None
    return next(iter(ladder[ladder.index(model) + 1:]), None)


def move_up_on_failures(
    conversation: Conversation, streak: int, cfg: Config, latest: dict[str, str] | None = None
) -> Decision | None:
    """Mid-task: switch to a stronger model once several commands fail in a row."""
    if streak < conversation.failures_handled:
        conversation.failures_handled = 0  # something succeeded since
    limit = cfg.move_up_after_failures
    if cfg.strategy != "start_cheap" or limit <= 0 or streak - conversation.failures_handled < limit:
        return None
    higher = next_up(conversation.model, cfg, latest)
    if not higher:
        return None
    conversation.failures_handled = streak
    return Decision(higher, f"{limit} commands failed in a row: moving up", previous_model=conversation.model)


def switch_saving(conv: Conversation, current: str, target: str, cfg: Config, now: float) -> float | None:
    """Estimated $ saved over the next `sticky_horizon` requests by switching."""

    def cost(model: str) -> float | None:
        rates = rates_for(model, cfg.pricing)
        if not rates:
            return None
        context = conv.context_tokens
        base, read = rates["input"], rates.get("cache_read", rates["input"] * 0.1)
        cached = conv.cached_tokens(model, now)
        write = base * (2 if conv.cache_ttl_s >= 3600 else 1.25)
        n = max(1, cfg.sticky_horizon)
        total = (
            cached * read + (context - cached) * write  # first request
            + (n - 1) * context * read
            + n * conv.output_tokens * rates["output"]
        )
        if context > rates.get("long_threshold", float("inf")):
            total *= rates.get("long_multiplier", 1)
        return total / 1_000_000

    stay, move = cost(current), cost(target)
    return None if stay is None or move is None else stay - move


def _intercept_message(action: str, result: ClassifierResult) -> dict:
    issues = "; ".join(result.issues) if result.issues else "prompt is under-specified"
    if action == "suggest" and result.suggested_rewrite:
        text = (
            "[claude-router] This prompt looks under-specified "
            f"(quality {result.quality:.2f}). Issues: {issues}.\n\n"
            f"Suggested rewrite:\n\n{result.suggested_rewrite}\n\n"
            "Resubmit with the rewrite, or set prompt_quality_action = \"off\"."
        )
    else:
        text = (
            "[claude-router] Request not forwarded: prompt quality "
            f"{result.quality:.2f} is below the configured floor. Issues: {issues}. "
            "Add detail and resend, or set prompt_quality_action = \"off\"."
        )
    return {
        "id": "msg_router_intercept",
        "type": "message",
        "role": "assistant",
        "model": "claude-router",
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }
