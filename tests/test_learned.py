import json
from dataclasses import replace

import httpx
import pytest
import respx
from starlette.testclient import TestClient

from claude_router.classifier import tests_passed as passed
from claude_router.config import EXAMPLE_TOML, Config
from claude_router.learner import Example, Learner, Memory, normalise
from claude_router.proxy import create_app

HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
A, B = normalise([1.0, 0.0]), normalise([0.0, 1.0])


def taught(*examples):
    learner = Learner(explore=0, minute_value=0)
    for vector, level, success, times in examples:
        for _ in range(times):
            learner.add(Example(vector, "normal", level, success, 1.0))
    return learner


def test_the_example_config_matches_the_defaults(tmp_path):
    (tmp_path / "c.toml").write_text(EXAMPLE_TOML)
    assert Config.load(tmp_path / "c.toml") == Config()


def test_failures_move_similar_work_up_and_leave_other_work_alone():
    learner = taught((A, 0, 1.0, 60), (B, 0, 0.0, 12), (B, 1, 1.0, 12))
    assert learner.choose(A, "normal", 3).level == 0
    assert learner.choose(B, "normal", 3).level == 1


def test_a_history_of_one_kind_of_work_still_counts():
    assert taught((A, 0, 1.0, 80)).chances(A, "complex", 3)[0][0] > 0.95


def test_work_only_the_strongest_can_do_goes_there():
    learner = taught((A, 0, 0.0, 6), (A, 1, 0.0, 6), (A, 2, 1.0, 6))
    assert learner.choose(A, "normal", 3).level == 2


def test_success_on_a_cheaper_model_brings_work_down():
    learner = taught((A, 2, 1.0, 5))
    before = learner.choose(A, "complex", 3).level
    for _ in range(30):
        learner.add(Example(A, "complex", 0, 1.0, 1.0, 0.05, 60))
    assert learner.choose(A, "complex", 3).level == 0 < before


def test_time_counts_as_well_as_price():
    examples = [(0, 0.02, 400), (1, 0.13, 40)] * 20
    patient, hurried = (Learner(failure_cost=1, explore=0, minute_value=v) for v in (0, 0.5))
    for learner in (patient, hurried):
        for level, dollars, seconds in examples:
            learner.add(Example(A, "normal", level, 1.0, 1.0, dollars, seconds))
    assert patient.choose(A, "normal", 3).level == 0
    assert hurried.choose(A, "normal", 3).level == 1


def test_risky_work_needs_more_proof():
    learner = taught((A, 0, 1.0, 3))
    assert learner.choose(A, "normal", 3).level < learner.choose(A, "normal", 3, risky=True).level


def test_a_long_chat_stays_where_it_is_cached():
    learner = taught((A, 0, 1.0, 20))
    assert learner.choose(A, "normal", 3).level == 0
    assert learner.choose(A, "normal", 3, extra=(0.5, 0.6, 0.0)).level == 2


def test_exploring_never_happens_on_risky_work():
    learner = Learner(explore=0.5, seed=1)
    assert any(learner.choose(A, "normal", 3).explored for _ in range(50))
    assert not any(learner.choose(A, "normal", 3, risky=True).explored for _ in range(50))


def test_works_without_an_embedding():
    assert taught((A, 0, 1.0, 3)).choose((), "small", 3).level == 0


def test_memory_survives_a_restart_and_keeps_only_the_latest_verdict(tmp_path):
    task = {"id": "1", "model": HAIKU, "family": "haiku", "size": "small", "risky": 0, "vector": A,
            "signal": "x", "chances": [0.5], "explored": 0, "dollars": 0.01, "seconds": 5.0}
    memory = Memory(tmp_path / "m.db")
    memory.save({**task, "success": 1.0, "weight": 0.4})
    memory.save({**task, "success": 0.0, "weight": 1.0})
    [(key, example)] = Memory(tmp_path / "m.db").load(["haiku", "sonnet"])
    assert (key, example.success, example.weight, example.level) == ("1", 0.0, 1.0, 0)
    assert (tmp_path / "m.db").stat().st_mode & 0o077 == 0


def run(command, text="ok", error=False):
    return [{"role": "assistant", "content": [{"type": "tool_use", "id": command, "name": "Bash", "input": {"command": command}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": command, "is_error": error, "content": text}]}]


@pytest.mark.parametrize("steps,expected", [
    (run("ls"), None),
    (run("pytest -q"), True),
    (run("npm test", "Exit code 1\nboom", True), False),
    (run("python3 -m unittest 2>&1 | tail -3", "Ran 3 tests\n\nFAILED (failures=1)"), False),
    (run("pytest | tail", "2 failed, 3 passed"), False),
    (run("pytest", "0 failed, 3 passed"), True),
    (run("pytest", "Exit code 1", True) + run("pytest -q"), True),
    (run("pytest", "This command requires approval", True), None),
    (run("pytest") + [{"role": "user", "content": "next"}], None),
    (run("cat pytest.ini"), None),
    (run("pip install pytest"), None),
    (run("which pytest", "Exit code 1", True), None),
    (run("pytest --version"), None),
    (run("cd app && FOO=1 .venv/bin/python -m pytest tests -q | tail -2", "1 error in 0.05s"), False),
    (run("bundle exec rspec | tail", "3 examples, 1 failure"), False),
    (run("bundle exec rspec | tail", "3 examples, 0 failures"), True),
    (run("go test ./... | tail", "FAIL\tpkg [build failed]"), False),
    (run("npm run test:unit"), True),
    (run("git commit -m 'make tests pass'"), None),
])
def test_reading_test_runs(steps, expected):
    assert passed({"messages": [{"role": "user", "content": "go"}, *steps]}) is expected


@pytest.fixture
def world(cfg, tmp_path):
    cfg = replace(cfg, strategy="learned", explore=0, learning_path=str(tmp_path / "learning.db"))
    verdict = {"kind": "new", "size": "normal", "risky": False}
    with respx.mock:
        respx.post("http://ollama.test/api/chat").mock(
            side_effect=lambda _: httpx.Response(200, json={"message": {"content": json.dumps(verdict)}}))
        respx.post("http://ollama.test/api/embed").mock(return_value=httpx.Response(200, json={"embeddings": [[1.0, 0.0]]}))
        up = respx.post("https://api.anthropic.test/v1/messages").mock(return_value=httpx.Response(200, json={}))
        with TestClient(create_app(cfg)) as client:
            yield cfg, client, up, verdict


def ask(client, up, messages, prompt="p1"):
    client.post("/v1/messages", json={"model": "claude-router-auto", "messages": messages}, headers={
        "x-claude-code-session-id": "s", "x-claude-code-prompt-id": prompt, "x-claude-code-request-class": "main"})
    return json.loads(up.calls.last.request.content)["model"]


def saved(cfg):
    return [(e.level, e.success, e.weight) for _, e in Memory(cfg.learning_path).load(["haiku", "sonnet", "opus"])]


def stop(client):
    client.post("/claude-router/hook", json={"session_id": "s", "hook_event_name": "Stop"})


def test_finished_task_is_remembered_then_corrected_by_a_complaint(world):
    cfg, client, up, verdict = world
    start = {"role": "user", "content": "fix it"}
    first = ask(client, up, [start])
    ask(client, up, [start, *run("pytest")])
    stop(client)
    assert [row[1:] for row in saved(cfg)] == [(1.0, 1.0)]
    verdict["kind"] = "complaint"
    second = ask(client, up, [start, {"role": "user", "content": "still broken"}], "p2")
    assert [HAIKU, SONNET, OPUS].index(second) == [HAIKU, SONNET, OPUS].index(first) + 1
    assert [row[1:] for row in saved(cfg)] == [(0.0, 1.0)]
    stop(client)
    assert sorted(row[1] for row in saved(cfg)) == [0.0, 1.0]


@pytest.mark.parametrize("reviewer", ["opus", "sonnet"])
def test_risky_work_is_reviewed_unless_opus_did_it(world, tmp_path, reviewer):
    cfg, _, up, verdict = world
    cfg = replace(cfg, reviewer=reviewer, learning_path=str(tmp_path / "r.db"))
    with TestClient(create_app(cfg)) as client:
        assert who_reviews(client, up, verdict) == {OPUS: None, SONNET: {"opus": OPUS, "sonnet": SONNET}[reviewer]}


def who_reviews(client, up, verdict):
    edit = [{"role": "assistant", "content": [{"type": "tool_use", "id": "e", "name": "Edit", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "e", "content": "ok"}]}]
    verdict["risky"] = True
    reviewed = {}
    for size in ("complex", "small"):  # Sonnet takes the first, Opus the second
        verdict["size"] = size
        start = {"role": "user", "content": f"change the {size} thing"}
        model = ask(client, up, [start], size)
        ask(client, up, [start, *edit], size)
        reply = client.post("/claude-router/hook", json={"session_id": "s", "hook_event_name": "Stop"})
        reviewed[model] = None
        if "claude-router review" in reply.text:
            asked = [{"role": "user", "content": "[claude-router review] check it"}]
            client.post("/v1/messages", json={"model": "claude-router-auto", "messages": asked},
                        headers={"x-claude-code-session-id": "s", "x-claude-code-agent-id": "reviewer"})
            reviewed[model] = json.loads(up.calls.last.request.content)["model"]
    return reviewed


def test_getting_stuck_counts_against_the_model(world):
    cfg, client, up, _ = world
    messages = [{"role": "user", "content": "fix it"}]
    first = ask(client, up, messages)
    for n in range(3):
        messages += run(f"make {n}", "Exit code 2", True)
        last = ask(client, up, messages)
    assert last != first
    assert [row[1:] for row in saved(cfg)] == [(0.0, 1.0)]


def test_repeated_failures_teach_the_router_to_start_higher(world):
    cfg, client, up, verdict = world
    models = []
    for n in range(12):
        verdict["kind"] = "new"
        messages = [{"role": "user", "content": f"task {n}"}]
        client.post("/v1/messages", json={"model": "claude-router-auto", "messages": messages}, headers={
            "x-claude-code-session-id": f"s{n}", "x-claude-code-prompt-id": "1"})
        models.append(json.loads(up.calls.last.request.content)["model"])
        verdict["kind"] = "complaint"
        if models[-1] != OPUS:
            client.post("/v1/messages", json={"model": "claude-router-auto", "messages": messages}, headers={
                "x-claude-code-session-id": f"s{n}", "x-claude-code-prompt-id": "2"})
    assert models[0] != OPUS and models[-1] == OPUS


def test_work_can_move_down_within_a_chat(world):
    cfg, client, up, verdict = world
    assert ask(client, up, [{"role": "user", "content": "build it"}]) == SONNET
    verdict["size"] = "small"
    assert ask(client, up, [{"role": "user", "content": "fix the typo"}], "p2") == HAIKU


def test_a_bad_memory_file_never_stops_the_user(world, tmp_path):
    import sqlite3
    cfg, client, up, verdict = world
    (tmp_path / "broken.db").write_text("not a database, honestly" * 50)
    (tmp_path / "file").write_text("")
    for path in ("broken.db", "file/learning.db"):
        with TestClient(create_app(replace(cfg, learning_path=str(tmp_path / path)))) as other:
            assert ask(other, up, [{"role": "user", "content": "hi"}]) == SONNET
    ask(client, up, [{"role": "user", "content": "hi"}])
    lock = sqlite3.connect(cfg.learning_path, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    verdict["kind"] = "complaint"
    assert ask(client, up, [{"role": "user", "content": "still broken"}], "p2") == OPUS
    lock.execute("ROLLBACK")
    stop(client)
    assert saved(cfg) == [(2, 1.0, 0.8)]


def test_a_failed_save_does_not_keep_the_file_locked(tmp_path):
    import sqlite3
    first, second = Memory(tmp_path / "m.db"), Memory(tmp_path / "m.db")
    task = {"id": "1", "model": HAIKU, "family": "haiku", "size": "small", "risky": 0, "vector": A, "signal": "x",
            "explored": 0, "success": 1.0, "weight": 1.0}
    lock = sqlite3.connect(tmp_path / "m.db", isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    with pytest.raises(sqlite3.OperationalError):
        first.save(task)
    lock.execute("ROLLBACK")
    second.save(task)
    assert len(first.load(["haiku"])) == 1


def test_a_complaint_never_moves_down(world):
    cfg, client, up, verdict = world
    verdict.update(risky=True)
    assert ask(client, up, [{"role": "user", "content": "rotate keys"}]) == OPUS
    verdict.update(kind="complaint", size="complex")
    assert ask(client, up, [{"role": "user", "content": "still broken"}], "p2") == OPUS


def test_the_retry_is_remembered_without_a_stop_hook(world):
    cfg, client, up, verdict = world
    ask(client, up, [{"role": "user", "content": "one"}])
    verdict["kind"] = "complaint"
    ask(client, up, [{"role": "user", "content": "still broken"}], "p2")
    verdict["kind"] = "new"
    ask(client, up, [{"role": "user", "content": "two"}], "p3")
    assert sorted(row[:2] for row in saved(cfg)) == [(1, 0.0), (2, 1.0)]


def test_an_outage_teaches_nothing(world):
    cfg, client, up, _ = world
    up.mock(return_value=httpx.Response(529, json={}))
    ask(client, up, [{"role": "user", "content": "one"}])
    stop(client)
    assert saved(cfg) == []


def test_time_away_is_not_the_models_time(world, monkeypatch):
    cfg, client, up, verdict = world
    ask(client, up, [{"role": "user", "content": "one"}])
    real = __import__("time").monotonic
    monkeypatch.setattr("claude_router.proxy.time.monotonic", lambda: real() + 7200)
    verdict["kind"] = "continue"
    ask(client, up, [{"role": "user", "content": "yes"}], "p2")
    stop(client)
    [(_, example)] = Memory(cfg.learning_path).load(["haiku", "sonnet", "opus"])
    assert 60 <= example.seconds < 70


def test_picking_a_model_by_hand_turns_the_hooks_off(world):
    cfg, client, up, _ = world
    ask(client, up, [{"role": "user", "content": "one"}])
    stop(client)
    client.post("/v1/messages", json={"model": OPUS, "messages": [{"role": "user", "content": "x"}]}, headers={
        "x-claude-code-session-id": "s", "x-claude-code-prompt-id": "p2", "x-claude-code-request-class": "main"})
    judged = len(respx.calls)
    client.post("/claude-router/hook", json={"session_id": "s", "hook_event_name": "UserPromptSubmit", "prompt": "still broken"})
    stop(client)
    assert len(respx.calls) == judged and len(saved(cfg)) == 1


def test_hooks_ignore_web_pages(world):
    _, client, _, _ = world
    before = len(respx.calls)
    client.post("/claude-router/hook", headers={"origin": "https://evil.test"},
                json={"session_id": "s", "hook_event_name": "UserPromptSubmit", "prompt": "hi"})
    assert len(respx.calls) == before


def test_one_early_complaint_does_not_send_everything_to_the_strongest():
    learner = Learner(explore=0)
    before = learner.choose(A, "normal", 3).level
    learner.add(Example(A, "normal", before, 0.0, 1.0))
    assert learner.choose(B, "normal", 3).level == before < 2


def test_repeated_failures_still_move_work_up():
    learner = Learner(explore=0)
    for _ in range(6):
        learner.add(Example(A, "normal", 1, 0.0, 1.0))
    assert learner.choose(A, "normal", 3).level == 2


def judged(cfg, answer, area, text="do the work", status=200):
    """What the router concludes when the judge and the risk question answer like this."""
    import asyncio

    from claude_router.classifier import classify

    def reply(request):
        if b'"area"' in request.content:
            return httpx.Response(status, json={"message": {"content": json.dumps({"area": area})}})
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    with respx.mock:
        route = respx.post("http://ollama.test/api/chat").mock(side_effect=reply)
        return asyncio.run(classify(text, replace(cfg, strategy="learned"))), route.call_count


@pytest.mark.parametrize("said,area,text,status,risky", [
    (True, "none", "write a parser", 200, False),  # hard is not risky
    (False, "money", "round payroll hours", 200, True),
    (False, "none", "change the refund page", 200, True),  # the word list still counts
    (True, "none", "x", 500, True),  # no second answer: the first one stands
    (True, "nonsense", "x", 200, True),
])
def test_risk_comes_from_the_area_the_work_touches(cfg, said, area, text, status, risky):
    result, _ = judged(cfg, {"kind": "new", "size": "normal", "risky": said}, area, text, status)
    assert result.ok and result.risky is risky


def test_carrying_on_is_not_asked_about_risk(cfg):
    assert judged(cfg, {"kind": "continue", "size": "small", "risky": False}, "money")[1] == 1


def test_a_retry_of_risky_work_is_still_reviewed(world, tmp_path):
    cfg, _, up, verdict = world
    edit = [{"role": "assistant", "content": [{"type": "tool_use", "id": "e", "name": "Edit", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "e", "content": "ok"}]}]
    # With a reviewer above Opus, the retry on Opus still needs a review.
    cfg = replace(cfg, models={**cfg.models, "fable": "latest"}, reviewer="fable", learning_path=str(tmp_path / "r.db"))
    with TestClient(create_app(cfg)) as client:
        verdict.update(risky=True, size="complex")
        start = {"role": "user", "content": "one"}
        assert ask(client, up, [start]) == SONNET
        verdict.update(kind="complaint", risky=False)  # the complaint itself does not sound risky
        again = {"role": "user", "content": "still broken"}
        assert ask(client, up, [start, again], "p2") == OPUS
        ask(client, up, [start, again, *edit], "p2")
        reply = client.post("/claude-router/hook", json={"session_id": "s", "hook_event_name": "Stop"})
        assert "claude-router review" in reply.text


def test_no_prompt_text_is_stored(world):
    cfg, client, up, _ = world
    ask(client, up, [{"role": "user", "content": "secret plan zebra"}])
    stop(client)
    from pathlib import Path
    assert b"zebra" not in Path(cfg.learning_path).read_bytes() + Path(cfg.decisions_path).read_bytes()
