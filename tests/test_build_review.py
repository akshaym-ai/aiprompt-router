import json
from dataclasses import replace

import httpx
import pytest
import respx
from starlette.testclient import TestClient

from claude_router.classifier import failure_streak, work_since_prompt
from claude_router.launcher import claude_args, hooks
from claude_router.policy import CARRY_ON, PLAN_NOTE, REVIEW_MARK, REVIEW_NOTE
from claude_router.proxy import create_app

HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"


@pytest.fixture
def team(cfg):
    return replace(cfg, strategy="build_review")


@pytest.fixture
def planner(team):
    return replace(team, plan="opus")


class Session:
    """Plays the part of Claude Code."""

    def __init__(self, client, up):
        self.client, self.up, self.messages, self.n, self.prompt = client, up, [], 0, 0

    def hook(self, name, **kw):
        r = self.client.post("/claude-router/hook", json={"session_id": "s", "hook_event_name": name, **kw})
        assert r.status_code == 200
        return r.json() if r.content else None

    def send(self, agent=None):
        headers = {"x-claude-code-session-id": "s", "x-claude-code-prompt-id": f"p{self.prompt}",
                   "x-claude-code-request-class": "subagent" if agent else "main"}
        if agent:
            headers["x-claude-code-agent-id"] = agent
        self.client.post("/v1/messages", json={"model": "claude-router-auto", "messages": self.messages}, headers=headers)
        return json.loads(self.up.calls.last.request.content)["model"]

    def ask(self, text, new_prompt=True, **kw):
        self.prompt += new_prompt
        self.messages.append({"role": "user", "content": text})
        return self.send(**kw)

    def tool(self, name, error=None, text=""):
        self.n += 1
        self.messages += [
            {"role": "assistant", "content": [{"type": "text", "text": text or "ok"},
                                              {"type": "tool_use", "id": f"t{self.n}", "name": name, "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{self.n}",
                                          "is_error": bool(error), "content": error or "fine"}]},
        ]
        return self.send()


@pytest.fixture
def play(team):
    def start(size="complex", kind="new", risky=False, cfg=team):
        answer = json.dumps({"kind": kind, "size": size, "risky": risky})
        respx.post("http://ollama.test/api/chat").mock(
            return_value=httpx.Response(200, json={"message": {"content": answer}}))
        up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=httpx.Response(200, json={}))
        client = TestClient(create_app(cfg))
        client.__enter__()
        clients.append(client)
        return Session(client, up)

    clients = []
    with respx.mock:
        yield start
        for c in clients:
            c.__exit__(None, None, None)


@pytest.mark.parametrize("size,risky,model", [
    ("small", False, HAIKU), ("small", True, SONNET), ("normal", False, SONNET), ("complex", False, SONNET)])
def test_first_model(play, size, risky, model):
    assert play(size, risky=risky).ask("x") == model


def test_complex_task_is_built_then_reviewed_by_a_subagent(play):
    s = play()
    assert s.hook("UserPromptSubmit", prompt="build it") is None
    assert s.ask("build it") == SONNET
    assert s.tool("Edit") == SONNET
    assert s.hook("Stop", last_assistant_message="done") == {"decision": "block", "reason": REVIEW_NOTE}
    assert s.ask("Stop hook feedback:\n" + REVIEW_NOTE) == SONNET
    main, s.messages = s.messages, []
    assert s.ask(f"{REVIEW_MARK}\nYou are strict", new_prompt=False, agent="r1") == OPUS
    s.messages = main
    assert s.tool("Task") == SONNET
    assert s.hook("Stop", last_assistant_message="done") is None


def test_reviewer_is_recognised_even_if_the_builder_rewords_the_prompt(play):
    s = play()
    s.ask("build it")
    s.tool("Edit")
    assert s.ask("look something up", new_prompt=False, agent="helper") == SONNET
    s.hook("Stop")
    assert s.ask("please check this work", new_prompt=False, agent="r1") == OPUS
    assert s.ask("look something else up", new_prompt=False, agent="helper2") == SONNET


def test_our_own_note_is_not_judged(play):
    s = play("small")
    s.ask("x")
    s.ask("Stop hook feedback:\nreview it")
    assert play_calls(s) == 1


def test_optional_planner_hands_over_to_the_builder(play, planner):
    s = play(cfg=planner)
    note = s.hook("UserPromptSubmit", prompt="build it")
    assert note["hookSpecificOutput"]["additionalContext"] == PLAN_NOTE
    assert s.ask("build it") == OPUS
    assert s.tool("Read") == OPUS
    assert s.tool("Read", text="## Plan\n1. do it") == SONNET


def test_editing_without_a_plan_also_hands_over(play, planner):
    s = play(cfg=planner)
    s.ask("build it")
    assert s.tool("Write") == SONNET


def test_stopping_after_the_plan_is_told_to_carry_on(play, planner):
    s = play(cfg=planner)
    s.ask("build it")
    assert s.hook("Stop", last_assistant_message="## Plan\n1. x")["reason"] == CARRY_ON
    assert s.ask(CARRY_ON, new_prompt=False) == SONNET


def test_questions_are_not_reviewed(play):
    s = play()
    s.ask("how does it work?")
    s.tool("Read")
    assert s.hook("Stop", last_assistant_message="like this") is None


def test_small_and_normal_work_is_not_reviewed_but_risky_work_is(play):
    for size, risky, expected in (("small", False, False), ("normal", False, False), ("normal", True, True)):
        s = play(size, risky=risky)
        s.ask("x")
        s.tool("Edit")
        assert bool(s.hook("Stop")) is expected


def test_review_can_be_turned_off(play, team):
    s = play(cfg=replace(team, review=False))
    s.ask("build it")
    s.tool("Edit")
    assert s.hook("Stop") is None


def test_stuck_builder_hands_back_to_the_strongest(play):
    s = play()
    s.ask("build it")
    s.tool("Edit")
    models = []
    for _ in range(3):
        models.append(s.tool("Bash", error="Exit code 1\nfailed"))
        s.tool("Edit")
    assert models == [SONNET, SONNET, OPUS]


def test_subagents_do_not_plan(play):
    s = play()
    assert s.ask("search everything", agent="a1") == SONNET


def test_bug_report_mistaken_for_a_complaint_is_sized_normally(play):
    assert play("small", kind="complaint").ask("the button says Sumbit") == HAIKU


def test_prompt_is_judged_once(play):
    s = play()
    s.hook("UserPromptSubmit", prompt="build it")
    s.ask("build it")
    assert play_calls(s) == 1


def play_calls(session):
    return sum(c.request.url.path == "/api/chat" and b'"kind"' in c.request.content for c in respx.calls)


def test_hook_ignores_junk_and_other_strategies(play, cfg):
    s = play(cfg=cfg)
    assert s.hook("UserPromptSubmit", prompt="build it") is None
    assert s.client.post("/claude-router/hook", content=b"junk").status_code == 200


def test_work_since_prompt_ignores_earlier_prompts():
    old = [{"role": "user", "content": "a"},
           {"role": "assistant", "content": [{"type": "tool_use", "id": "1", "name": "Edit", "input": {}}]}]
    assert work_since_prompt({"messages": old}) == (False, True)
    assert work_since_prompt({"messages": [*old, {"role": "user", "content": "b"}]}) == (False, False)


def test_launcher_adds_hooks_only_for_this_strategy(team, cfg):
    assert hooks(cfg, "http://x") == {}
    settings = json.loads(claude_args([], {}, hooks=hooks(team, "http://x"))[-1])
    assert set(settings["hooks"]) == {"UserPromptSubmit", "Stop"}
