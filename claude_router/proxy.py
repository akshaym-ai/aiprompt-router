"""Anthropic-compatible proxy that picks the model for each request.

Requests for `claude-router-auto` (or all, with route = "all") get a model from
policy.py. Everything else is relayed byte for byte, including auth headers,
which are never logged or stored on disk.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import sys
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import replace

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import decisionlog
from .classifier import (
    ClassifierResult, classify, embed, extract_prompt, failure_streak, is_tool_step, tests_passed, work_since_prompt,
)
from .config import AUTO_MODEL, FAMILIES, Config
from .learner import Example, Learner, Memory, normalise
from .models import adapt_body, newest_by_family
from .policy import (
    PLAN_NOTE, REVIEW_MARK, SIZED, Conversation, Conversations, Decision, carrying_cost, decide, decide_sticky, has_planner,
    move_up_on_failures, next_phase, on_stop, start_prompt,
)

_HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade"}
_DROP_REQUEST_HEADERS = _HOP_BY_HOP | {
    "host", "content-length", "accept-encoding", "x-force-model", "x-router-passthrough",
}
_DROP_RESPONSE_HEADERS = _HOP_BY_HOP | {"content-length", "content-encoding"}
_AUTH_HEADERS = ("authorization", "x-api-key", "anthropic-version", "anthropic-beta")


def _request_headers(req: Request) -> dict[str, str]:
    headers = {k: v for k, v in req.headers.items() if k.lower() not in _DROP_REQUEST_HEADERS}
    headers["accept-encoding"] = "identity"  # so usage can be read as it streams past
    return headers


def _response_headers(resp: httpx.Response) -> dict[str, str]:
    return {k: v for k, v in resp.headers.items() if k.lower() not in _DROP_RESPONSE_HEADERS}


def _upstream_url(req: Request, cfg: Config) -> str:
    query = f"?{req.url.query}" if req.url.query else ""
    return f"{cfg.upstream_base_url}{req.url.path}{query}"


def _sse_from_message(msg: dict) -> bytes:
    text = "".join(b.get("text", "") for b in msg["content"] if b.get("type") == "text")
    events = [
        {"type": "message_start", "message": {**msg, "content": [], "stop_reason": None}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 0}},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


class _UsageReader:
    """Collects token usage from a response as it passes through."""

    def __init__(self, streaming: bool) -> None:
        self.streaming = streaming
        self.usage: dict = {}
        self._buffer = b""

    def feed(self, chunk: bytes) -> None:
        self._buffer += chunk
        if self.streaming:
            *lines, self._buffer = self._buffer.split(b"\n")
            for line in lines:
                if line.startswith(b"data:") and b'"usage"' in line:
                    self._read(line[5:])

    def finish(self) -> dict | None:
        if not self.streaming:
            self._read(self._buffer)
        return self.usage or None

    def _read(self, raw: bytes) -> None:
        try:
            event = json.loads(raw)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        source = event.get("message") if event.get("type") == "message_start" else event
        usage = source.get("usage") if isinstance(source, dict) else None
        if isinstance(usage, dict):
            self.usage.update({k: v for k, v in usage.items() if v is not None})


class LatestModels:
    """Resolves "latest" through the Models API, using a client's own auth.

    Runs once in the background; until it answers (or if it fails) the ids
    shipped with the package are used.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.ids: dict[str, str] = {}
        self._task: asyncio.Task | None = None

    def refresh_once(self, req: Request, client: httpx.AsyncClient) -> None:
        if self._task is None and "latest" in self.cfg.models.values():
            headers = {k: req.headers[k] for k in _AUTH_HEADERS if k in req.headers}
            self._task = asyncio.create_task(self._fetch(headers, client))

    async def _fetch(self, headers: dict[str, str], client: httpx.AsyncClient) -> None:
        try:
            r = await client.get(
                f"{self.cfg.upstream_base_url}/v1/models?limit=1000", headers=headers, timeout=10
            )
            if r.status_code == 200:
                self.ids = newest_by_family(r.json())
            decisionlog.append({"path": "models", "status": r.status_code, "latest": self.ids}, self.cfg)
        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            pass


def _conversation_key(req: Request, body: dict) -> str:
    session = req.headers.get("x-claude-code-session-id")
    if session:
        return f"{session}/{req.headers.get('x-claude-code-agent-id', '')}"
    # Other clients: a conversation is identified by how it starts.
    start = json.dumps([body.get("system"), (body.get("messages") or [None])[0]], sort_keys=True)
    return "h:" + hashlib.sha256(start.encode()).hexdigest()


def _prompt_key(req: Request, body: dict, prompt: str) -> str:
    prompt_id = req.headers.get("x-claude-code-prompt-id")
    if prompt_id:
        return prompt_id
    typed = sum(1 for m in body.get("messages") or [] if isinstance(m, dict) and m.get("role") == "user"
                and not is_tool_step({"messages": [m]}))
    return "h:" + hashlib.sha256(f"{typed}:{prompt}".encode()).hexdigest()


def create_app(cfg: Config | None = None) -> Starlette:
    cfg = cfg or Config.load()
    conversations = Conversations()
    latest = LatestModels(cfg)
    families = [f for f in FAMILIES if cfg.resolve(f)]  # cheapest first
    learner = memory = None
    if cfg.strategy == "learned":
        learner = Learner(cfg.failure_cost, cfg.explore, minute_value=cfg.minute_value)
        try:
            memory = Memory(cfg.learning_path)
            for key, example in memory.load(families):
                learner.add(example, key)
        except (sqlite3.Error, OSError, ValueError) as e:
            memory = None
            print(f"claude-router: cannot use {cfg.learning_path} ({e}). Learning for this session only.", file=sys.stderr)

    async def pick(
        prompt: str, result: ClassifierResult, conversation: Conversation, client: httpx.AsyncClient
    ) -> tuple[ClassifierResult, dict]:
        vector = normalise(await embed(prompt, cfg, client))
        extra = () if conversation.compacted else tuple(  # after a compaction every model starts afresh
            carrying_cost(conversation, cfg.resolve(f, latest.ids), cfg, time.time()) or 0.0 for f in families)
        choice = learner.choose(vector, result.size, len(families), result.risky, extra)
        reason = choice.reason(families, result.size, result.risky)
        task = {"vector": vector, "size": result.size, "risky": int(result.risky), "chances": choice.chances,
                "explored": int(choice.explored)}
        return replace(result, pick=cfg.resolve(families[choice.level], latest.ids), pick_reason=reason), task

    def begin_task(conversation: Conversation, task: dict | None) -> None:
        family = next((f for f in families if cfg.resolve(f, latest.ids) == conversation.model), None)
        conversation.tests_passed = None
        conversation.task = {
            **{k: v for k, v in task.items() if k != "signal"}, "id": uuid.uuid4().hex, "model": conversation.model,
            "family": family, "dollars": 0.0, "seconds": 0.0, "answers": 0, "last": None,
        } if task and family else None

    def remember(conversation: Conversation, success: float, weight: float, signal: str) -> None:
        task = conversation.task
        if not task:
            return
        task["signal"] = signal
        example = Example(task["vector"], task["size"], families.index(task["family"]), success, weight,
                          task["dollars"] or None, task["seconds"] or None)
        learner.add(example, task["id"])
        try:
            if memory:
                memory.save({**task, "success": success, "weight": weight})
        except sqlite3.Error:
            pass  # still learned for this session; never fail the user's request over it

    def remember_finished(conversation: Conversation) -> None:
        """The task ended and nobody has complained, yet."""
        if not conversation.task or not conversation.task["answers"]:
            return  # an outage says nothing about the model
        if conversation.tests_passed is None:
            remember(conversation, 1.0, 0.8, "no complaint")
        elif conversation.tests_passed:
            remember(conversation, 1.0, 1.0, "tests passed")
        else:
            remember(conversation, 0.0, 0.8, "ended with failing tests")

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(timeout=httpx.Timeout(cfg.upstream_timeout_s, connect=15)) as client:
            app.state.client = client
            yield

    async def choose(req: Request, body: dict, client: httpx.AsyncClient) -> tuple[Decision, Conversation | None]:
        forced = req.headers.get("x-force-model")
        if forced:
            return Decision(model=cfg.resolve(forced, latest.ids) or forced, reason="x-force-model header"), None

        prompt = extract_prompt(body)
        if not cfg.sticky:
            return decide(await classify(prompt, cfg, client=client), cfg, latest.ids), None

        conversation = conversations.get(_conversation_key(req, body))
        conversation.direct = False
        kind = req.headers.get("x-claude-code-request-class")
        async with conversation.lock:
            if kind in ("auxiliary", "compaction"):
                # Side requests reuse the conversation's model (and its cache)
                # but never change it.
                if kind == "compaction":
                    conversation.compacted = True
                model = conversation.model or cfg.resolve(cfg.default_model, latest.ids)
                return Decision(model=model, reason=f"{kind} request: conversation's model"), None

            if req.headers.get("x-claude-code-context-compacted"):
                conversation.compacted = True
            key = _prompt_key(req, body, prompt)
            if conversation.phase == "build_next":
                # Our own Stop hook sent this message, not the user.
                previous, conversation.phase = conversation.model, "build"
                conversation.model, conversation.prompt_key = cfg.at_least(cfg.build, latest.ids), key
                return Decision(conversation.model, "plan ready: building", previous_model=previous), conversation
            session = req.headers.get("x-claude-code-session-id")
            parent = conversations.peek(f"{session}/") if req.headers.get("x-claude-code-agent-id") else None
            # The builder may reword our prompt and lose the mark, so its timing counts too.
            if parent and not conversation.model and (parent.awaiting_reviewer or REVIEW_MARK in prompt):
                parent.awaiting_reviewer = False
                conversation.model, conversation.prompt_key = cfg.at_least(cfg.reviewer, latest.ids), key
                return Decision(conversation.model, "reviewing the work"), conversation
            if prompt.startswith("Stop hook feedback:") and conversation.model:
                conversation.prompt_key = key
            if conversation.model and (key == conversation.prompt_key or is_tool_step(body)):
                stronger = next_phase(
                    conversation, *work_since_prompt(body), cfg, latest.ids
                ) or move_up_on_failures(conversation, failure_streak(body), cfg, latest.ids)
                if learner:
                    passed = tests_passed(body)
                    conversation.tests_passed = conversation.tests_passed if passed is None else passed
                if stronger:
                    if learner and stronger.reason != "plan ready: building":
                        remember(conversation, 0.0, 1.0, "got stuck")
                    conversation.model = stronger.model
                    begin_task(conversation, conversation.task)
                    return stronger, conversation
                return Decision(
                    model=conversation.model, reason="same prompt: keeping model",
                    previous_model=conversation.model,
                ), conversation

            judged, conversation.judged = conversation.judged, None
            if judged and judged[0] in prompt:
                result = judged[1]
            else:
                result = await classify(prompt, cfg, client=client)
            main = not req.headers.get("x-claude-code-agent-id")
            if not main and cfg.strategy == "build_review" and result.size == "complex":
                result = replace(result, size="normal")  # the main thread plans and reviews
            task = None
            if learner and result.ok:
                if result.kind == "complaint" and conversation.task:
                    remember(conversation, 0.0, 1.0, "complaint")
                    task = conversation.task  # the same work, another try, and just as risky
                    result = replace(result, risky=result.risky or bool(task["risky"]))
                elif result.kind != "continue" or not conversation.model:
                    if conversation.task and "signal" not in conversation.task:
                        remember_finished(conversation)
                    result, task = await pick(prompt, result, conversation, client)
                else:
                    task = conversation.task
            decision = decide_sticky(result, conversation, cfg, latest.ids)
            if decision.intercept is None:
                conversation.model, conversation.prompt_key = decision.model, key
                conversation.compacted = False
                conversation.failures_handled = 0
                start_prompt(conversation, decision, cfg, main, latest.ids)
                if learner and not (result.kind == "continue" and conversation.task):
                    begin_task(conversation, task if main else None)
            return decision, conversation

    async def messages(req: Request) -> Response:
        client: httpx.AsyncClient = req.app.state.client
        started = time.monotonic()
        raw = await req.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict) or req.headers.get("x-router-passthrough") == "1":
            return await relay(req, raw, client)

        asked = body.get("model")
        log = {
            "session": req.headers.get("x-claude-code-session-id"),
            "agent": req.headers.get("x-claude-code-agent-id"),
            "prompt": req.headers.get("x-claude-code-prompt-id"),
            "class": req.headers.get("x-claude-code-request-class"),
            "original_model": asked,
        }
        if not (cfg.route == "all" or asked == AUTO_MODEL or req.headers.get("x-force-model")):
            log.update(path="direct", model=asked, reason="client chose the model")
            if log["session"] and not log["agent"] and log["class"] in (None, "main"):
                chosen = conversations.get(f"{log['session']}/")
                chosen.direct, chosen.task = True, None
            return await relay(req, raw, client, log, started)

        latest.refresh_once(req, client)
        decision, conversation = await choose(req, body, client)
        log.update(path="routed", **decision.as_log_dict())
        log["routing_ms"] = int((time.monotonic() - started) * 1000)

        if decision.intercept is not None:
            decisionlog.append({**log, "status": 200}, cfg)
            if body.get("stream"):
                return Response(_sse_from_message(decision.intercept), media_type="text/event-stream")
            return JSONResponse(decision.intercept)

        family = next((f for f in cfg.effort if cfg.resolve(f, latest.ids) == decision.model), None)
        new_body, log["adapted"] = adapt_body(body, decision.model, cfg.effort.get(family))
        return await relay(req, json.dumps(new_body).encode(), client, log, started, conversation)

    async def hook(req: Request) -> Response:
        """Called by Claude Code's hooks, which `ccr` sets up. An empty reply changes nothing."""
        nothing = Response(status_code=200)
        if req.headers.get("origin"):
            return nothing  # a web page, not Claude Code
        try:
            event = json.loads(await req.body())
            key = f"{event['session_id']}/"
            asked = event.get("hook_event_name") == "UserPromptSubmit"
        except (ValueError, KeyError, TypeError, AttributeError):
            return nothing
        conversation = conversations.get(key) if asked else conversations.peek(key)
        if not conversation or conversation.direct or cfg.strategy not in SIZED or not cfg.sticky:
            return nothing
        if event.get("hook_event_name") == "UserPromptSubmit":
            prompt = str(event.get("prompt") or "").strip()
            if not prompt or prompt.startswith("/"):
                return nothing
            result = await classify(prompt, cfg, client=req.app.state.client)
            conversation.judged = (prompt, result)
            if result.ok and result.size == "complex" and result.kind != "continue" and has_planner(cfg):
                return JSONResponse({"hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit", "additionalContext": PLAN_NOTE}})
        elif event.get("hook_event_name") == "Stop":
            async with conversation.lock:
                note = on_stop(conversation, str(event.get("last_assistant_message") or ""))
            if learner and not note:
                remember_finished(conversation)
            if note:
                return JSONResponse({"decision": "block", "reason": note})
        return nothing

    async def count_tokens(req: Request) -> Response:
        """The auto model does not exist upstream, so count with a real one."""
        raw = await req.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if isinstance(body, dict) and body.get("model") == AUTO_MODEL:
            known = conversations.peek(_conversation_key(req, body))
            model = (known and known.model) or cfg.resolve(cfg.default_model, latest.ids)
            raw = json.dumps(adapt_body(body, model)[0]).encode()
        return await relay(req, raw, req.app.state.client)

    async def relay(
        req: Request, content: bytes, client: httpx.AsyncClient,
        log: dict | None = None, started: float = 0.0, conversation: Conversation | None = None,
    ) -> Response:
        def record(**extra) -> None:
            if log is not None:
                decisionlog.append({**log, **extra}, cfg)

        try:
            upstream = await client.send(
                client.build_request(
                    req.method, _upstream_url(req, cfg), headers=_request_headers(req), content=content
                ),
                stream=True,
            )
        except httpx.HTTPError as e:
            message = f"claude-router could not reach {cfg.upstream_base_url}: {type(e).__name__}: {e}"
            record(status=502, error=type(e).__name__)
            return JSONResponse(
                {"type": "error", "error": {"type": "api_error", "message": message}}, status_code=502
            )

        streaming = "text/event-stream" in upstream.headers.get("content-type", "")
        reader = _UsageReader(streaming)

        async def body_iter():
            first_byte = None
            try:
                async for chunk in upstream.aiter_raw():
                    if log is not None:
                        first_byte = first_byte or time.monotonic()
                        reader.feed(chunk)
                    yield chunk
            finally:
                if log is not None:
                    usage = reader.finish() if upstream.status_code == 200 else None
                    if conversation is not None:
                        conversation.record_usage(log["model"], usage)
                        task = conversation.task
                        if task and task["model"] == log["model"]:
                            task["dollars"] += decisionlog.estimate_cost(log["model"], usage, cfg) or 0
                            now = time.monotonic()
                            # Time between requests is tools running, or the user being away: count a minute at most.
                            waited = min(max(started - task["last"], 0), 60) if task["last"] else 0
                            task["seconds"] += waited + now - started
                            task["last"] = now
                            task["answers"] += upstream.status_code == 200
                    record(
                        status=upstream.status_code,
                        stream=streaming,
                        usage=usage,
                        cost_usd=decisionlog.estimate_cost(log["model"] or "", usage, cfg),
                        first_byte_ms=int((first_byte - started) * 1000) if first_byte else None,
                        total_ms=int((time.monotonic() - started) * 1000),
                    )
                await upstream.aclose()

        return StreamingResponse(
            body_iter(), status_code=upstream.status_code, headers=_response_headers(upstream)
        )

    async def catch_all(req: Request) -> Response:
        return await relay(req, await req.body(), req.app.state.client)

    async def healthz(req: Request) -> JSONResponse:
        try:
            r = await req.app.state.client.get(f"{cfg.ollama_base_url}/api/tags", timeout=3)
            ollama_ok = r.status_code == 200
        except httpx.HTTPError:
            ollama_ok = False
        return JSONResponse({
            "ok": True,
            "ollama_reachable": ollama_ok,
            "ollama_model": cfg.ollama_model,
            "upstream": cfg.upstream_base_url,
            "sticky": cfg.sticky,
            "strategy": cfg.strategy,
            "tiers": [
                {"max_complexity": t.max_complexity, "model": cfg.resolve(t.model, latest.ids)}
                for t in cfg.active_tiers()
            ],
            "default_model": cfg.resolve(cfg.default_model, latest.ids),
        })

    return Starlette(
        routes=[
            Route("/healthz", healthz, methods=["GET"]),
            Route("/claude-router/hook", hook, methods=["POST"]),
            Route("/v1/messages", messages, methods=["POST"]),
            Route("/v1/messages/count_tokens", count_tokens, methods=["POST"]),
            Route("/{path:path}", catch_all, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]),
        ],
        lifespan=lifespan,
    )
