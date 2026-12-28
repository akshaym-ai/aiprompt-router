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
from dataclasses import dataclass, field, replace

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

_JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["new", "continue", "complaint"]},
        "size": {"type": "string", "enum": ["small", "normal", "complex"]},
        "risky": {"type": "boolean"},
    },
    "required": ["kind", "size", "risky"],
}
_JUDGE_PROMPT = """Sort a message sent to a coding assistant. Reply with JSON only.

kind:
- "new": names a task or asks a question of its own. A bug report is "new": it says what is wrong in the product, not in your last answer
- "continue": agrees, answers, or says carry on, with no task of its own
- "complaint": says the assistant's own last attempt is wrong, broken or not wanted ("still broken", "you missed one")

size of the work:
- "small": a question, or a quick edit in one place
- "normal": one ordinary feature, script, test file or clear bug
- "complex": a difficult algorithm, a full parser or solver, a bug with an unknown cause, or changes across many files or services

risky: true if a mistake could cause serious harm that is hard to undo (security, login, payments, live data).

If you are unsure between two sizes, pick the larger one.

Message:
{text}"""

# Asked on its own: the judge often calls hard work risky, and naming an area keeps it honest.
_AREAS = ("money", "access", "stored data", "live systems", "none")
_AREA_SCHEMA = {
    "type": "object",
    "properties": {"area": {"type": "string", "enum": list(_AREAS)}},
    "required": ["area"],
}
_AREA_PROMPT = """A coding assistant was asked to do this work:

{text}

Which of these does the work directly change? Reply with JSON only.

area:
- "money": what people are charged, paid, refunded, owed or taxed
- "access": passwords, logins, tokens, permissions, or who can see or do what
- "stored data": deleting, moving, migrating or restoring real saved data, or keeping it safe on disk
- "live systems": deploying, releasing, or changing production servers and networks
- "none": anything else, including reading or parsing files and formats, in-memory caches, questions, algorithms, parsers, validators, interfaces, tests, wording and refactors"""

# The small model misses some risky requests, so these words count as well.
_RISKY_WORDS = re.compile(
    r"\b(passwords?|credentials?|encrypt\w*|refunds?|payments?|billing|in prod(uction)?|live (data|database|site)"
    r"|drop (the )?(table|database)|delete all|truncate)\b",
    re.IGNORECASE,
)

# A test run, at the start of a command: not `cat pytest.ini` or `pip install pytest`.
_TEST_COMMAND = re.compile(
    r"(?:^|[;&|(\n])\s*(?:\w+=\S*\s+)*(?:(?:time|npx|bunx|(?:uv|poetry|pipenv|bundle|pnpm|yarn) (?:run|exec))\s+)*"
    r"(?:\S*python[\d.]*\s+(?:-\w\s+)*?-m\s+)?(?:\S*/)?"
    r"(?:(?:pytest|unittest|tox|nox|jest|vitest|mocha|rspec|phpunit|ctest)\b(?![\w.]|.*--(?:version|help))"
    r"|(?:npm|pnpm|yarn|bun|go|cargo|dotnet|swift|mix|mvn|gradlew?|make|rake)\s(?:[^|;&\n]*[\s:])?(?:test|check)\b)"
)
_TEST_FAILED = re.compile(
    r"^FAIL(ED)?\b|\b[1-9]\d* (failed|failing|failures?|errors?)\b|^--- FAIL|test result: FAILED", re.MULTILINE)
_EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

# Claude Code wraps its own notes in these; they are not the user's words.
_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)


@dataclass
class ClassifierResult:
    complexity: float = 0.5
    quality: float = 1.0
    follow_up: bool = False
    kind: str = "new"  # new | continue | complaint
    size: str = "normal"  # small | normal | complex
    pick: str | None = None  # model chosen by the learner
    pick_reason: str = ""
    risky: bool = False
    area: str | None = None  # what risky work could harm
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
            "size": self.size,
            "risky": self.risky,
            "area": self.area,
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
            size=payload["size"] if payload.get("size") in ("small", "complex") else "normal",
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


def _tool_uses(body: dict) -> dict[str, str]:
    """tool_use id -> tool name"""
    return {
        str(b.get("id")): str(b.get("name"))
        for m in body.get("messages") or [] if isinstance(m, dict) and isinstance(m.get("content"), list)
        for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_use"
    }


def work_since_prompt(body: dict) -> tuple[bool, bool]:
    """(wrote a plan, edited a file) since the user last spoke."""
    planned = edited = False
    for message in reversed(body.get("messages") or []):
        if _user_text(message):
            break
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        content = message.get("content")
        blocks = content if isinstance(content, list) else [{"type": "text", "text": content}]
        for block in (b for b in blocks if isinstance(b, dict)):
            planned = planned or (block.get("type") == "text" and has_plan(str(block.get("text"))))
            edited = edited or (block.get("type") == "tool_use" and block.get("name") in _EDIT_TOOLS)
    return planned, edited


def has_plan(text: str) -> bool:
    return bool(re.search(r"^#+ Plan\b", text, re.MULTILINE))


def failure_streak(body: dict) -> int:
    """How many of the latest commands failed in a row since the user last spoke.

    Reading or editing files in between does not end a streak: "test fails, edit,
    test fails again" is what being stuck looks like.

    Only commands that ran and failed count. Permission prompts and blocked
    commands also come back as errors, but say nothing about the model.
    """
    streak, names = 0, _tool_uses(body)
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
                if names.get(str(block.get("tool_use_id")), "Bash") != "Bash":
                    continue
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
    if cfg.strategy in ("learned", "build_review"):
        result = await _ask(text, cfg, client, _JUDGE_PROMPT, _coerce_triage(text), _JUDGE_SCHEMA)
        return await _check_risk(result, text, cfg, client) if result.ok and result.kind != "continue" else result
    return await _ask(text, cfg, client, _TRIAGE_TEMPLATE, _coerce_triage(text))


async def _check_risk(
    result: ClassifierResult, text: str, cfg: Config, client: httpx.AsyncClient | None
) -> ClassifierResult:
    """Replace the judge's yes or no about risk with the area the work touches. If that fails, its yes or no stands."""
    def parse(payload: dict, raw: str, latency_ms: int, truncated: bool) -> ClassifierResult:
        area = payload.get("area")
        return ClassifierResult(ok=area in _AREAS, area=area, latency_ms=latency_ms)

    found = await _ask(text, cfg, client, _AREA_PROMPT, parse, _AREA_SCHEMA)
    if not found.ok:
        return result
    risky = found.area != "none" or bool(_RISKY_WORDS.search(text))
    return replace(result, risky=risky, area=found.area if found.area != "none" else None,
                   latency_ms=result.latency_ms + found.latency_ms)


async def embed(text: str, cfg: Config, client: httpx.AsyncClient) -> list[float]:
    """A vector for the prompt's topic, or [] if Ollama cannot make one."""
    # EmbeddingGemma groups similar work much better when told what the vectors are for.
    prefix = "task: classification | query: " if "embeddinggemma" in cfg.embed_model else ""
    try:
        r = await client.post(
            f"{cfg.ollama_base_url}/api/embed",
            json={"model": cfg.embed_model, "input": prefix + text[: cfg.max_classify_chars], "keep_alive": cfg.ollama_keep_alive},
            timeout=cfg.ollama_timeout_s,
        )
        r.raise_for_status()
        return [float(x) for x in r.json()["embeddings"][0]]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return []


def tests_passed(body: dict) -> bool | None:
    """Did the latest test run since the user last spoke pass? None if there was none."""
    commands: dict[str, str] = {}
    outcome = None
    for message in body.get("messages") or []:
        if _user_text(message):
            commands, outcome = {}, None
        content = message.get("content") if isinstance(message, dict) else None
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and isinstance(b.get("input"), dict):
                commands[str(b.get("id"))] = str(b["input"].get("command") or "")
            elif b.get("type") == "tool_result" and _TEST_COMMAND.search(commands.get(str(b.get("tool_use_id")), "")):
                text = b.get("content")
                if isinstance(text, list):
                    text = "".join(str(t.get("text", "")) for t in text if isinstance(t, dict))
                if b.get("is_error") and not str(text).lstrip().startswith("Exit code"):
                    continue  # blocked, not run
                # "pytest | tail" hides the exit code, so read the summary too.
                outcome = not (b.get("is_error") or _TEST_FAILED.search(str(text)))
    return outcome


async def _ask(
    text: str, cfg: Config, client: httpx.AsyncClient | None, template: str, parse, schema: dict | None = None
) -> ClassifierResult:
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

    endpoint = "generate"
    if schema:  # the form benchmarks/judges.py compares models with
        endpoint = "chat"
        request = {
            "model": cfg.ollama_model, "stream": False, "think": False, "format": schema,
            "keep_alive": cfg.ollama_keep_alive,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096, "num_predict": cfg.ollama_num_predict},
        }

    started = time.monotonic()
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=cfg.ollama_timeout_s)
    try:
        resp = await client.post(
            f"{cfg.ollama_base_url}/api/{endpoint}", json=request, timeout=cfg.ollama_timeout_s
        )
        resp.raise_for_status()
        outer = resp.json()
        raw = outer["message"]["content"] if schema else outer.get("response", "")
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
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        latency_ms = int((time.monotonic() - started) * 1000)
        return ClassifierResult(ok=False, error=f"{type(e).__name__}: {e}", latency_ms=latency_ms)
    finally:
        if owns_client:
            await client.aclose()
