import pytest

from claude_router.models import adapt_body, rates_for, DEFAULT_PRICING

ADAPTIVE = {"thinking": {"type": "adaptive", "display": "omitted"}, "output_config": {"effort": "high"}}
CLEAR = {"context_management": {"edits": [{"type": "clear_thinking_20251015", "keep": "all"}]}}


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-fable-5-2", "claude-opus-9"])
def test_normal_claude_code_request_only_changes_model(model):
    body = {"model": "claude-router-auto", "messages": [], "max_tokens": 32000, **ADAPTIVE, **CLEAR}
    out, notes = adapt_body(body, model)
    assert out == {**body, "model": model}
    assert notes == []


def test_disabled_thinking_dropped_where_rejected():
    body = {"thinking": {"type": "disabled"}}
    assert "thinking" not in adapt_body(body, "claude-sonnet-5-6")[0]
    assert "thinking" not in adapt_body(body, "claude-opus-5-6")[0]
    assert adapt_body(body, "claude-haiku-5-5")[0]["thinking"] == {"type": "disabled"}
    assert "thinking" not in adapt_body({**body, "output_config": {"effort": "max"}}, "claude-haiku-5-5")[0]


def test_thinking_budget_becomes_adaptive():
    out, _ = adapt_body({"thinking": {"type": "enabled", "budget_tokens": 5000}}, "claude-opus-5-6")
    assert out["thinking"] == {"type": "adaptive"}


def test_haiku_4_5_gets_no_unsupported_fields():
    out, _ = adapt_body({**ADAPTIVE, **CLEAR, "max_tokens": 128000}, "claude-haiku-4-5-20251001")
    assert out == {"model": "claude-haiku-4-5-20251001", "max_tokens": 64000}


def test_other_output_config_is_kept_when_effort_is_dropped():
    out, _ = adapt_body({"output_config": {"effort": "high", "format": {"type": "x"}}}, "claude-haiku-4-5")
    assert out["output_config"] == {"format": {"type": "x"}}


def test_effort_override_does_not_mutate_the_original():
    body = {"output_config": {"effort": "high"}}
    assert adapt_body(body, "claude-opus-5-6", "medium")[0]["output_config"]["effort"] == "medium"
    assert body["output_config"]["effort"] == "high"


def test_fast_mode_and_sampling_dropped():
    out, _ = adapt_body({"speed": "fast", "temperature": 0}, "claude-sonnet-5-6")
    assert out == {"model": "claude-sonnet-5-6"}
    assert adapt_body({"speed": "fast"}, "claude-opus-5-6")[0]["speed"] == "fast"


def test_rates_do_not_confuse_versions():
    assert rates_for("claude-opus-5", DEFAULT_PRICING)["input"] == 5.0
    assert rates_for("claude-opus-5-6", DEFAULT_PRICING)["input"] == 4.0
    assert rates_for("claude-opus-7", DEFAULT_PRICING)["input"] == 4.0
    assert rates_for("gpt", DEFAULT_PRICING) is None
