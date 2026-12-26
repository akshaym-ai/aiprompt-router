import json
from dataclasses import replace

import httpx
import pytest
import respx
from starlette.testclient import TestClient

from claude_router.classifier import ClassifierResult, classify, failure_streak
from claude_router.config import Config
from claude_router.policy import Conversation, decide, decide_sticky, move_up_on_failures
from claude_router.proxy import create_app

HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"


@pytest.fixture
def cheap(cfg):
    return replace(cfg, strategy="start_cheap")


def verdict(kind="new", **kw):
    return ClassifierResult(kind=kind, follow_up=kind != "new", **kw)


def failed(text="Exit code 1\nboom"):
    return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content": text}]}


OK = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "fine"}]}
ASK = {"role": "user", "content": "fix it"}


def test_it_is_the_default():
    assert Config().strategy == "start_cheap"


def test_new_work_starts_cheap_and_risky_or_broad_work_does_not(cheap):
    assert decide(verdict(), cheap).model == HAIKU
    assert decide(verdict(risky=True), cheap).model == SONNET
    assert decide(verdict(broad=True), cheap).model == SONNET


def test_start_skips_families_that_are_off(cheap):
    no_haiku = replace(cheap, models={**cheap.models, "haiku": "off"})
    assert decide(verdict(), no_haiku).model == SONNET


@pytest.mark.parametrize("current,expected", [(HAIKU, SONNET), (SONNET, OPUS), (OPUS, OPUS), (None, SONNET)])
def test_complaint_moves_one_step_up(cheap, current, expected):
    assert decide_sticky(verdict("complaint"), Conversation(model=current), cheap).model == expected


def test_complaint_can_be_ignored(cheap):
    off = replace(cheap, move_up_on_complaint=False)
    assert decide_sticky(verdict("complaint"), Conversation(model=HAIKU), off).model == HAIKU


def test_continue_keeps_model(cheap):
    assert decide_sticky(verdict("continue"), Conversation(model=OPUS), cheap).model == OPUS


def test_streak_counts_only_real_failures_in_a_row():
    def streak(*messages):
        return failure_streak({"messages": [ASK, *messages]})

    assert streak(failed(), failed()) == 2
    assert streak(failed(), OK, failed()) == 1
    assert streak(failed(), failed("This command requires approval"), failed()) == 2
    assert failure_streak({"messages": [failed(), failed(), ASK]}) == 0
    assert streak(failed([{"type": "text", "text": "Exit code 2"}])) == 1


def test_each_further_streak_moves_up_once(cheap):
    conv = Conversation(model=HAIKU)
    assert move_up_on_failures(conv, 2, cheap) is None
    assert move_up_on_failures(conv, 3, cheap).model == SONNET
    conv.model = SONNET
    assert move_up_on_failures(conv, 4, cheap) is None
    assert move_up_on_failures(conv, 6, cheap).model == OPUS
    conv.model = OPUS
    assert move_up_on_failures(conv, 9, cheap) is None


def test_a_success_resets_the_streak(cheap):
    conv = Conversation(model=SONNET, failures_handled=3)
    assert move_up_on_failures(conv, 0, cheap) is None
    assert move_up_on_failures(conv, 3, cheap).model == OPUS


@respx.mock
async def test_risky_words_backstop_the_small_model(cheap):
    respx.post("http://ollama.test/api/generate").mock(return_value=httpx.Response(
        200, json={"response": '{"kind": "new", "risky": false, "broad": false}'}))
    assert (await classify("change how we hash passwords", cheap)).risky
    assert not (await classify("change the button colour", cheap)).risky


@respx.mock
def test_full_task_moves_up_mid_way_and_stays(cheap):
    ollama = respx.post("http://ollama.test/api/generate").mock(return_value=httpx.Response(
        200, json={"response": '{"kind": "new", "risky": false, "broad": false}'}))
    up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=httpx.Response(200, json={}))
    headers = {"x-claude-code-session-id": "s", "x-claude-code-prompt-id": "p", "x-claude-code-request-class": "main"}
    messages = [ASK]
    with TestClient(create_app(cheap)) as c:
        for step in (None, failed(), failed(), failed(), OK):
            messages += [step] if step else []
            c.post("/v1/messages", json={"model": "claude-router-auto", "messages": messages}, headers=headers)
    assert [json.loads(x.request.content)["model"] for x in up.calls] == [HAIKU, HAIKU, HAIKU, SONNET, SONNET]
    assert ollama.call_count == 1
