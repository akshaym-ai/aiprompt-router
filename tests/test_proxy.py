import json
from dataclasses import replace

import httpx
import pytest
import respx
from starlette.testclient import TestClient

from claude_router.proxy import create_app


def _ollama(obj):
    return httpx.Response(200, json={"response": json.dumps(obj)})


def _anthropic_ok(model="whatever"):
    return httpx.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [{"type": "text", "text": "hello"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    )


@pytest.fixture
def client(cfg):
    app = create_app(replace(cfg, route="all"))
    with TestClient(app) as c:
        yield c


@respx.mock
def test_low_complexity_routes_to_haiku(client, cfg):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama({"complexity": 0.1, "quality": 0.9})
    )
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    r = client.post("/v1/messages", json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "what is 2+2"}]})
    assert r.status_code == 200
    sent = json.loads(up.calls.last.request.content)
    assert sent["model"] == "claude-haiku-5-5"


@respx.mock
def test_high_complexity_routes_to_opus(client):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama({"complexity": 0.95, "quality": 0.9})
    )
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    r = client.post("/v1/messages", json={"model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "design a distributed consensus protocol"}]})
    assert r.status_code == 200
    assert json.loads(up.calls.last.request.content)["model"] == "claude-opus-5-6"


@respx.mock
def test_classifier_down_falls_back_to_default(client, cfg):
    respx.post("http://ollama.test/api/generate").mock(side_effect=httpx.ConnectError("no"))
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    r = client.post("/v1/messages", json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert json.loads(up.calls.last.request.content)["model"] == cfg.resolve(cfg.default_model)


@respx.mock
def test_force_model_header_skips_classifier(client):
    ollama = respx.post("http://ollama.test/api/generate")
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    r = client.post(
        "/v1/messages",
        json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "hi"}]},
        headers={"x-force-model": "claude-haiku-5-5"},
    )
    assert r.status_code == 200
    assert not ollama.called
    assert json.loads(up.calls.last.request.content)["model"] == "claude-haiku-5-5"


@respx.mock
def test_passthrough_header_leaves_body_untouched(client):
    ollama = respx.post("http://ollama.test/api/generate")
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    r = client.post(
        "/v1/messages",
        json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "hi"}]},
        headers={"x-router-passthrough": "1"},
    )
    assert r.status_code == 200
    assert not ollama.called
    assert json.loads(up.calls.last.request.content)["model"] == "claude-opus-5-6"


@respx.mock
def test_decision_is_logged_with_cost(client, cfg):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama({"complexity": 0.1, "quality": 0.9})
    )
    respx.post("https://api.anthropic.test/v1/messages").mock(return_value=_anthropic_ok())

    client.post("/v1/messages", json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "hi"}]})

    lines = [json.loads(x) for x in open(cfg.decisions_path)]
    assert len(lines) == 1
    rec = lines[0]
    assert rec["model"] == "claude-haiku-5-5"
    assert rec["original_model"] == "claude-opus-5-6"
    assert rec["usage"] == {"input_tokens": 10, "output_tokens": 5}
    assert rec["cost_usd"] == pytest.approx(10 / 1e6 * 0.1 + 5 / 1e6 * 0.5)


@respx.mock
def test_block_action_intercepts_without_calling_upstream(cfg):
    c = replace(cfg, route="all", prompt_quality_action="block", quality_floor=0.5)
    app = create_app(c)
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama({"complexity": 0.8, "quality": 0.1, "issues": ["vague"]})
    )
    up = respx.post("https://api.anthropic.test/v1/messages")

    with TestClient(app) as client:
        r = client.post("/v1/messages", json={"model": "claude-opus-5-6", "messages": [{"role": "user", "content": "do the thing"}]})

    assert r.status_code == 200
    assert not up.called
    assert "not forwarded" in r.json()["content"][0]["text"]


@respx.mock
def test_other_paths_are_forwarded_untouched(client):
    ollama = respx.post("http://ollama.test/api/generate")
    ct = respx.post("https://api.anthropic.test/v1/messages/count_tokens").mock(
        return_value=httpx.Response(200, json={"input_tokens": 7})
    )
    r = client.post("/v1/messages/count_tokens", json={"model": "claude-opus-5-6", "messages": []})
    assert r.status_code == 200
    assert r.json() == {"input_tokens": 7}
    assert not ollama.called
    assert ct.called


# --- Claude Code behaviour --------------------------------------------------

AUTO = "claude-router-auto"
UP = "https://api.anthropic.test/v1/messages"
RESULT = [{"type": "tool_result", "tool_use_id": "t", "content": "data"}]


def headers(prompt="p1", session="s1", **extra):
    return {"x-claude-code-session-id": session, "x-claude-code-prompt-id": prompt,
            "x-claude-code-request-class": "main", **extra}


@pytest.fixture
def cc(cfg):
    with TestClient(create_app(cfg)) as c:
        yield c


def ask(c, text="do it", h=None, model=AUTO, history=(), url="/v1/messages?beta=true", **body):
    messages = [*history, {"role": "user", "content": text}]
    return c.post(url, json={"model": model, "messages": messages, **body}, headers=h or headers())


def sent(route):
    return [json.loads(c.request.content)["model"] for c in route.calls]


def score(value, **kw):
    return respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama({"complexity": value, "quality": 0.9, **kw}))


@respx.mock
def test_tool_loop_keeps_one_model_and_classifies_once(cc):
    ollama = score(0.8)
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    ask(cc, "fix the deadlock")
    for _ in range(3):
        ask(cc, RESULT, history=[{"role": "user", "content": "fix the deadlock"}])
    assert sent(up) == ["claude-opus-5-6"] * 4
    assert ollama.call_count == 1


@respx.mock
def test_new_prompt_is_scored_again(cc):
    score(0.1)
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    ask(cc, "typo", headers("p1"))
    score(0.8)
    ask(cc, "deadlock", headers("p2"))
    assert sent(up) == ["claude-haiku-5-5", "claude-opus-5-6"]


@respx.mock
def test_subagents_and_sessions_are_independent(cc):
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    score(0.8)
    ask(cc, "hard", headers())
    score(0.1)
    ask(cc, "easy", headers(**{"x-claude-code-agent-id": "a1", "x-claude-code-request-class": "subagent"}))
    ask(cc, "easy", headers(session="s2"))
    ask(cc, RESULT, headers())
    assert sent(up) == ["claude-opus-5-6", "claude-haiku-5-5", "claude-haiku-5-5", "claude-opus-5-6"]


@respx.mock
def test_side_requests_use_the_conversation_model_without_scoring(cc):
    ollama = score(0.8)
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    ask(cc, "hard")
    ask(cc, "make a title", headers("p9", **{"x-claude-code-request-class": "auxiliary"}))
    ask(cc, "summarise", headers("p9", **{"x-claude-code-request-class": "compaction"}))
    assert sent(up) == ["claude-opus-5-6"] * 3
    assert ollama.call_count == 1


@respx.mock
def test_sticky_off_scores_every_request(cfg):
    ollama = score(0.8)
    respx.post(UP).mock(return_value=_anthropic_ok())
    with TestClient(create_app(replace(cfg, sticky=False))) as c:
        ask(c, "hard")
        ask(c, RESULT, history=[{"role": "user", "content": "hard"}])
    assert ollama.call_count == 2


@respx.mock
def test_explicit_model_is_relayed_byte_for_byte(cc, cfg):
    ollama = score(0.1)
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    raw = b'{"model":  "claude-opus-5-6", "messages": [{"role":"user","content":"caf\\u00e9"}]}'
    cc.post("/v1/messages", content=raw, headers=headers())
    assert up.calls.last.request.content == raw
    assert not ollama.called
    assert json.loads(open(cfg.decisions_path).read())["path"] == "direct"


@respx.mock
def test_query_auth_and_beta_headers_are_forwarded(cc):
    score(0.1)
    up = respx.post(UP).mock(return_value=_anthropic_ok())
    ask(cc, "x", headers(authorization="Bearer tok", **{"anthropic-beta": "oauth-2025-04-20,foo"}))
    request = up.calls.last.request
    assert request.url.query == b"beta=true"
    assert request.headers["authorization"] == "Bearer tok"
    assert request.headers["anthropic-beta"] == "oauth-2025-04-20,foo"


@respx.mock
def test_secrets_never_reach_the_log(cc, cfg):
    score(0.1)
    respx.post(UP).mock(return_value=_anthropic_ok())
    ask(cc, "my secret prompt", headers(authorization="Bearer tok-secret"))
    assert "secret" not in open(cfg.decisions_path).read()


@respx.mock
def test_streaming_passes_through_and_logs_usage(cc, cfg):
    score(0.1)
    sse = (
        b'event: message_start\ndata: {"type":"message_start","message":{"usage":{"input_tokens":3,'
        b'"cache_read_input_tokens":1000,"cache_creation_input_tokens":100,'
        b'"cache_creation":{"ephemeral_1h_input_tokens":100},"output_tokens":1}}}\n\n'
        b'event: message_delta\ndata: {"type":"message_delta","usage":{"output_tokens":20}}\n\n'
    )
    respx.post(UP).mock(return_value=httpx.Response(200, content=sse, headers={"content-type": "text/event-stream"}))
    r = ask(cc, "x", stream=True)
    assert r.content == sse
    rec = json.loads(open(cfg.decisions_path).read())
    assert rec["usage"]["output_tokens"] == 20
    assert rec["cost_usd"] == pytest.approx((3 * 0.1 + 1000 * 0.01 + 100 * 0.2 + 20 * 0.5) / 1e6)


@respx.mock
def test_upstream_errors_are_relayed_unchanged(cc):
    score(0.1)
    error = b'{"type":"error","error":{"type":"rate_limit_error","message":"slow down"}}'
    respx.post(UP).mock(return_value=httpx.Response(429, content=error, headers={"retry-after": "7"}))
    r = ask(cc, "x", stream=True)
    assert (r.status_code, r.content, r.headers["retry-after"]) == (429, error, "7")


@respx.mock
def test_upstream_unreachable_is_a_502(cc):
    score(0.1)
    respx.post(UP).mock(side_effect=httpx.ConnectError("no"))
    assert ask(cc, "x", stream=True).status_code == 502


@respx.mock
def test_count_tokens_never_sends_the_auto_name(cc):
    ct = respx.post(UP + "/count_tokens").mock(return_value=httpx.Response(200, json={"input_tokens": 7}))
    ask(cc, "x", url="/v1/messages/count_tokens")
    assert sent(ct) == ["claude-sonnet-5-6"]


@respx.mock
def test_latest_comes_from_the_models_api(cfg):
    score(0.8)
    listing = {"data": [
        {"id": "claude-opus-6", "line": "opus", "created_at": "2027-01-01T00:00:00Z"},
        {"id": "claude-opus-5-6", "line": "opus", "created_at": "2026-12-01T00:00:00Z"},
        {"id": "claude-mystery", "line": None, "created_at": "2028-01-01T00:00:00Z"},
    ]}
    respx.get("https://api.anthropic.test/v1/models").mock(return_value=httpx.Response(200, json=listing))
    respx.post(UP).mock(return_value=_anthropic_ok())
    respx.get("http://ollama.test/api/tags").mock(return_value=httpx.Response(200, json={"models": []}))
    models = {**cfg.models, "opus": "latest"}
    with TestClient(create_app(replace(cfg, models=models))) as c:
        ask(c, "hard")
        tiers = c.get("/healthz").json()["tiers"]
    assert tiers[-1]["model"] == "claude-opus-6"
