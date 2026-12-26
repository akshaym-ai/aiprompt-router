"""Local-LLM request classifier.

Sends the user's prompt to a local Ollama model and asks for a small JSON
verdict with two independent axes:

* complexity - how much model horsepower the task needs (drives routing)
* quality    - how well-formed the prompt is (drives prompt_quality_action)

The classifier never raises for an unreachable/misbehaving Ollama: it returns
a result with ``ok=False`` and the policy layer falls back to a default model.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import httpx

from .config import Config

_SYSTEM = (
    "You are a routing classifier for an LLM gateway. You do NOT answer the "
    "user's request. You analyse it and emit a single JSON object, nothing else."
)

_PROMPT_TEMPLATE = """\
Analyse the USER REQUEST below and return ONLY this JSON object:

{{
  "follow_up": <true or false>,
  "complexity": <number 0..1>,
  "quality": <number 0..1>,
  "issues": [<short strings>],
  "suggested_rewrite": <string or null>
}}

follow_up: true ONLY if the request cannot be understood on its own and just
  continues the earlier conversation, e.g. "yes do it", "continue", "try again",
  "still broken". A request that names its own task is false, even a short one.

complexity guide:
  0.0-0.3  trivial: lookup, reformat, short factual answer, tiny snippet
  0.3-0.7  moderate: normal coding task, summarise, explain, light reasoning
  0.7-1.0  hard: multi-step reasoning, proofs, tricky algorithms, large refactor,
           architecture, subtle debugging

quality guide (how well-specified the request is, NOT how hard it is):
  0.0-0.4  vague, missing context, contradictory, no success criteria
  0.4-0.7  understandable but under-specified
  0.7-1.0  clear, scoped, states inputs and desired output

issues: concrete problems with the prompt's wording. [] if none.
suggested_rewrite: an improved version of the prompt, ONLY if quality < 0.4,
otherwise null.

USER REQUEST:
\"\"\"
{text}
\"\"\"
"""

_TRIAGE_TEMPLATE = """\
Sort the USER MESSAGE sent to a coding assistant. Return ONLY this JSON object:

{{"kind": "new" | "continue" | "complaint", "risky": true | false, "broad": true | false}}

kind:
  "complaint"  says the assistant's last attempt is wrong, broken or not what was wanted
               ("still broken", "same error", "that's not what I meant")
  "continue"   agrees, answers, or tells it to carry on, and names no task of its own ("yes", "go ahead", "keep going")
  "new"        names a task or asks a question of its own, even a short one

risky: true ONLY if a mistake could cause serious harm that is hard to undo: security or login code,
  payments, deleting or migrating real data, production systems. Ordinary bugs and features are false.
broad: true ONLY if it asks for system design or changes across a whole codebase or several services.
  One function, file, script, page or algorithm is false, however difficult.

USER MESSAGE:
\"\"\"
{text}
\"\"\"
"""

# The small model misses some risky requests, so these words count as well.
_RISKY_WORDS = re.compile(
    r"\b(passwords?|credentials?|encrypt\w*|refunds?|payments?|billing|in prod(uction)?|live (data|database|site)"
    r"|drop (the )?(table|database)|delete all|truncate)\b",
    re.IGNORECASE,
)

# Claude Code wraps its own notes in these; they are not the user's words.
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)


@dataclass
class ClassifierResult:
    complexity: float = 0.5
    quality: float = 1.0
    follow_up: bool = False
    kind: str = "new"  # new | continue | complaint
    risky: bool = False
    broad: bool = False
    issues: list[str] = field(default_factory=list)
    suggested_rewrite: str | None = None
    ok: bool = True
    error: str | None = None
    latency_ms: int = 0
    truncated: bool = False
    raw: str = ""

    def as_log_dict(self) -> dict:
        return {
            "kind": self.kind,
            "risky": self.risky,
            "broad": self.broad,
            "complexity": self.complexity,
            "quality": self.quality,
            "follow_up": self.follow_up,
            "issue_count": len(self.issues),
            "has_rewrite": self.suggested_rewrite is not None,
            "ok": self.ok,
            "error": self.error,
            "latency_ms": self.latency_ms,
            "truncated": self.truncated,
        }


def _clamp01(v: object, default: float) -> float:
    try:
        f = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    return max(0.0, min(1.0, f))


def _coerce(payload: dict, raw: str, latency_ms: int, truncated: bool) -> ClassifierResult:
    issues_raw = payload.get("issues") or []
    if isinstance(issues_raw, str):
        issues = [issues_raw]
    else:
        issues = [str(x) for x in issues_raw][:10]

    rewrite = payload.get("suggested_rewrite")
    if not isinstance(rewrite, str) or not rewrite.strip():
        rewrite = None

    quality = _clamp01(payload.get("quality"), 1.0)
    return ClassifierResult(
        complexity=_clamp01(payload.get("complexity"), 0.5),
        quality=quality,
        # The small model misses some follow-ups ("yes do it") but always gives
        # them near-zero quality, so either signal counts.
        follow_up=payload.get("follow_up") is True or quality <= 0.2,
        issues=issues,
        suggested_rewrite=rewrite,
        ok=True,
        latency_ms=latency_ms,
        truncated=truncated,
        raw=raw,
    )


def _coerce_triage(text: str):
    def parse(payload: dict, raw: str, latency_ms: int, truncated: bool) -> ClassifierResult:
        kind = payload.get("kind")
        kind = kind if kind in ("continue", "complaint") else "new"
        return ClassifierResult(
            kind=kind,
            follow_up=kind != "new",
            risky=payload.get("risky") is True or bool(_RISKY_WORDS.search(text or "")),
            broad=payload.get("broad") is True,
            latency_ms=latency_ms,
            truncated=truncated,
            raw=raw,
        )

    return parse


def _user_text(message: object) -> str:
    if not isinstance(message, dict) or message.get("role") != "user":
        return ""
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(
            str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text"
        )
    return _REMINDER.sub("", content).strip() if isinstance(content, str) else ""


def extract_prompt(body: dict) -> str:
    """The latest text the user typed, looking past tool results."""
    for message in reversed(body.get("messages") or []):
        text = _user_text(message)
        if text:
            return text
    return ""


def is_tool_step(body: dict) -> bool:
    """True when the newest user message only returns tool results."""
    for message in reversed(body.get("messages") or []):
        if isinstance(message, dict) and message.get("role") == "user":
            content = message.get("content")
            has_result = isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content
            )
            return has_result and not _user_text(message)
    return False


def failure_streak(body: dict) -> int:
    """How many of the latest commands failed in a row since the user last spoke.

    Only commands that ran and failed count. Permission prompts and blocked
    commands also come back as errors, but say nothing about the model.
    """
    streak = 0
    for message in reversed(body.get("messages") or []):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        blocks = content if isinstance(content, list) else []
        results = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
        for block in reversed(results):
            text = block.get("content")
            if isinstance(text, list):
                text = "".join(str(b.get("text", "")) for b in text if isinstance(b, dict))
            if not block.get("is_error"):
                return streak
            if str(text).lstrip().startswith("Exit code"):
                streak += 1
        if _user_text(message):
            return streak
    return streak


async def classify(text: str, cfg: Config, client: httpx.AsyncClient | None = None) -> ClassifierResult:
    """Ask the local model about a prompt, in the form the strategy needs."""
    if cfg.strategy == "score":
        # Only the prompt itself is sent. Including the earlier prompt was tried and
        # skewed scores (a normal coding task fell from 0.7 to 0.2 after a hard one).
        return await _ask(text, cfg, client, _PROMPT_TEMPLATE, _coerce)
    return await _ask(text, cfg, client, _TRIAGE_TEMPLATE, _coerce_triage(text))


async def _ask(text: str, cfg: Config, client: httpx.AsyncClient | None, template: str, parse) -> ClassifierResult:
    text = text or ""
    truncated = False
    if len(text) > cfg.max_classify_chars:
        # keep both ends: the actual ask often follows a long paste
        half = cfg.max_classify_chars // 2
        text = f"{text[:half]}\n[...]\n{text[-half:]}"
        truncated = True

    if not text.strip():
        # Nothing to classify (e.g. image-only turn): treat as unknown -> fallback.
        return ClassifierResult(ok=False, error="empty prompt text")

    prompt = template.format(text=text)
    request = {
        "model": cfg.ollama_model,
        "system": _SYSTEM,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "keep_alive": cfg.ollama_keep_alive,
        "options": {"temperature": 0.0, "num_predict": cfg.ollama_num_predict},
    }

    started = time.monotonic()
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=cfg.ollama_timeout_s)
    try:
        resp = await client.post(
            f"{cfg.ollama_base_url}/api/generate", json=request, timeout=cfg.ollama_timeout_s
        )
        resp.raise_for_status()
        outer = resp.json()
        raw = outer.get("response", "")
        latency_ms = int((time.monotonic() - started) * 1000)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as e:
            return ClassifierResult(
                ok=False, error=f"non-JSON classifier output: {e}", latency_ms=latency_ms, raw=raw
            )
        if not isinstance(payload, dict):
            return ClassifierResult(
                ok=False, error="classifier output was not an object", latency_ms=latency_ms, raw=raw
            )
        return parse(payload, raw, latency_ms, truncated)
    except (httpx.HTTPError, ValueError) as e:
        latency_ms = int((time.monotonic() - started) * 1000)
        return ClassifierResult(ok=False, error=f"{type(e).__name__}: {e}", latency_ms=latency_ms)
    finally:
        if owns_client:
            await client.aclose()
