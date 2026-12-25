import json

import httpx
import respx

from claude_router.classifier import classify, extract_prompt, is_tool_step


def _ollama_reply(obj: dict) -> httpx.Response:
    return httpx.Response(200, json={"response": json.dumps(obj)})


@respx.mock
async def test_happy_path(cfg):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama_reply(
            {"complexity": 0.82, "quality": 0.9, "issues": [], "suggested_rewrite": None}
        )
    )
    r = await classify("Prove that sqrt(2) is irrational.", cfg)
    assert r.ok
    assert r.complexity == 0.82
    assert r.quality == 0.9


@respx.mock
async def test_values_are_clamped(cfg):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama_reply({"complexity": 1.7, "quality": -3, "issues": "just one"})
    )
    r = await classify("hi", cfg)
    assert r.complexity == 1.0
    assert r.quality == 0.0
    assert r.issues == ["just one"]  # string coerced to list


@respx.mock
async def test_non_json_output_is_not_ok(cfg):
    respx.post("http://ollama.test/api/generate").mock(
        return_value=httpx.Response(200, json={"response": "sorry, I can't do that"})
    )
    r = await classify("hi", cfg)
    assert not r.ok
    assert "non-JSON" in r.error


@respx.mock
async def test_connection_error_is_not_ok(cfg):
    respx.post("http://ollama.test/api/generate").mock(side_effect=httpx.ConnectError("refused"))
    r = await classify("hi", cfg)
    assert not r.ok
    assert "ConnectError" in r.error


async def test_empty_text_short_circuits(cfg):
    r = await classify("   ", cfg)
    assert not r.ok
    assert r.error == "empty prompt text"


@respx.mock
async def test_truncation_flag(cfg):
    route = respx.post("http://ollama.test/api/generate").mock(
        return_value=_ollama_reply({"complexity": 0.5, "quality": 0.5})
    )
    long = "x" * (cfg.max_classify_chars + 500)
    r = await classify(long, cfg)
    assert r.truncated
    sent = json.loads(route.calls.last.request.content)
    assert len(sent["prompt"]) < len(long) + 2000  # template overhead only


@respx.mock
async def test_truncation_keeps_the_end(cfg):
    route = respx.post("http://ollama.test/api/generate").mock(return_value=_ollama_reply({"complexity": 0.5}))
    await classify("x" * 9000 + " now fix the bug", cfg)
    assert "now fix the bug" in json.loads(route.calls.last.request.content)["prompt"]


@respx.mock
async def test_near_zero_quality_counts_as_follow_up(cfg):
    route = respx.post("http://ollama.test/api/generate")
    route.mock(return_value=_ollama_reply({"complexity": 0, "quality": 0, "follow_up": False}))
    assert (await classify("yes do it", cfg)).follow_up
    route.mock(return_value=_ollama_reply({"complexity": 0.5, "quality": 0.5, "follow_up": False}))
    assert not (await classify("add a flag", cfg)).follow_up


def test_log_has_no_prompt_text(cfg):
    from claude_router.classifier import ClassifierResult

    logged = json.dumps(ClassifierResult(issues=["secret plan"], suggested_rewrite="secret", raw="secret").as_log_dict())
    assert "secret" not in logged


REMINDER = {"type": "text", "text": "<system-reminder>\nlots of context\n</system-reminder>"}
RESULT = {"type": "tool_result", "tool_use_id": "t1", "content": "file text"}


def test_extract_prompt_ignores_reminders_and_trailing_system_messages():
    body = {"messages": [
        {"role": "user", "content": [REMINDER, {"type": "text", "text": "fix the bug"}]},
        {"role": "system", "content": [{"type": "text", "text": "# Environment"}]},
    ]}
    assert extract_prompt(body) == "fix the bug"
    assert not is_tool_step(body)


def test_extract_prompt_looks_past_tool_results():
    body = {"messages": [
        {"role": "user", "content": "fix the bug"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {}}]},
        {"role": "user", "content": [RESULT, REMINDER]},
    ]}
    assert extract_prompt(body) == "fix the bug"
    assert is_tool_step(body)


def test_extract_prompt_empty_for_images_only():
    assert extract_prompt({"messages": [{"role": "user", "content": [{"type": "image", "source": {}}]}]}) == ""
