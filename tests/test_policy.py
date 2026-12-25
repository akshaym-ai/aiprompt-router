from dataclasses import replace

import pytest

from claude_router.classifier import ClassifierResult
from claude_router.policy import Conversation, decide, decide_sticky


@pytest.mark.parametrize(
    "complexity,expected",
    [
        (0.0, "claude-haiku-5-5"),
        (0.35, "claude-haiku-5-5"),
        (0.36, "claude-sonnet-5-6"),
        (0.75, "claude-sonnet-5-6"),
        (0.76, "claude-opus-5-6"),
        (1.0, "claude-opus-5-6"),
    ],
)
def test_tier_boundaries(cfg, complexity, expected):
    d = decide(ClassifierResult(complexity=complexity, ok=True), cfg)
    assert d.model == expected
    assert not d.fallback_used


def test_classifier_failure_uses_default(cfg):
    d = decide(ClassifierResult(ok=False, error="connection refused"), cfg)
    assert d.model == cfg.resolve(cfg.default_model)
    assert d.fallback_used
    assert "classifier unavailable" in d.reason


def test_complexity_above_all_tiers_picks_top(cfg):
    narrow = replace(cfg, tiers=(cfg.tiers[0],))  # only a 0.35 tier
    d = decide(ClassifierResult(complexity=0.9, ok=True), narrow)
    assert d.model == "claude-haiku-5-5"
    assert "above all tiers" in d.reason


def test_quality_action_off_is_noop(cfg):
    c = replace(cfg, prompt_quality_action="off", quality_floor=0.5)
    d = decide(ClassifierResult(complexity=0.5, quality=0.1, ok=True), c)
    assert d.quality_action == "off"
    assert d.intercept is None


def test_quality_action_tag_annotates_only(cfg):
    c = replace(cfg, prompt_quality_action="tag", quality_floor=0.5)
    d = decide(ClassifierResult(complexity=0.5, quality=0.1, ok=True), c)
    assert d.quality_action == "tag"
    assert d.intercept is None
    assert "low prompt quality" in d.reason


def test_quality_action_suggest_intercepts_with_rewrite(cfg):
    c = replace(cfg, prompt_quality_action="suggest", quality_floor=0.5)
    r = ClassifierResult(
        complexity=0.8, quality=0.2, ok=True,
        issues=["no target language"], suggested_rewrite="Write a Python function that ...",
    )
    d = decide(r, c)
    assert d.intercept is not None
    text = d.intercept["content"][0]["text"]
    assert "Suggested rewrite" in text
    assert "Write a Python function" in text


def test_quality_action_block_intercepts(cfg):
    c = replace(cfg, prompt_quality_action="block", quality_floor=0.5)
    d = decide(ClassifierResult(complexity=0.8, quality=0.2, ok=True), c)
    assert d.intercept is not None
    assert "not forwarded" in d.intercept["content"][0]["text"]


def test_good_quality_never_intercepts(cfg):
    c = replace(cfg, prompt_quality_action="block", quality_floor=0.5)
    d = decide(ClassifierResult(complexity=0.8, quality=0.9, ok=True), c)
    assert d.intercept is None


HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
NOW = 1_000_000.0


def talk(model, tokens, ttl=3600, age=60):
    return Conversation(
        model=model, context_tokens=tokens, cache_ttl_s=ttl, caches={model: (NOW - age, tokens)}
    )


def score(c, **kw):
    return ClassifierResult(complexity=c, ok=True, **kw)


def test_moves_up_even_with_a_big_cache(cfg):
    assert decide_sticky(score(0.8), talk(SONNET, 200_000), cfg, now=NOW).model == OPUS


def test_does_not_move_down_when_cache_rewrite_costs_more(cfg):
    d = decide_sticky(score(0.5), talk(OPUS, 100_000), cfg, now=NOW)
    assert d.model == OPUS
    assert "keeping current model" in d.reason


def test_moves_down_when_context_is_small(cfg):
    assert decide_sticky(score(0.5), talk(OPUS, 5_000), cfg, now=NOW).model == SONNET


def test_moves_down_when_cache_already_expired(cfg):
    assert decide_sticky(score(0.5), talk(OPUS, 100_000, age=7200), cfg, now=NOW).model == SONNET


def test_moves_down_after_compaction(cfg):
    conv = talk(OPUS, 100_000)
    conv.compacted = True
    assert decide_sticky(score(0.5), conv, cfg, now=NOW).model == SONNET


def test_follow_up_keeps_model(cfg):
    assert decide_sticky(score(0.0, follow_up=True), talk(OPUS, 5_000), cfg, now=NOW).model == OPUS


def test_follow_up_without_history_uses_default(cfg):
    assert decide_sticky(score(0.0, follow_up=True), Conversation(), cfg).model == SONNET


def test_classifier_failure_keeps_current_model(cfg):
    d = decide_sticky(ClassifierResult(ok=False, error="down"), talk(OPUS, 5_000), cfg, now=NOW)
    assert d.model == OPUS and d.fallback_used


def test_fable_is_used_only_when_enabled(cfg):
    assert decide(score(0.95), cfg).model == OPUS
    on = replace(cfg, models={**cfg.models, "fable": "latest"})
    assert decide(score(0.95), on).model == "claude-fable-5-2"


def test_usage_updates_cache_knowledge():
    conv = Conversation()
    conv.record_usage(OPUS, {
        "input_tokens": 10, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 200,
        "cache_creation": {"ephemeral_1h_input_tokens": 200}, "output_tokens": 50,
    }, now=NOW)
    assert conv.context_tokens == 1260
    assert conv.cache_ttl_s == 3600
    assert conv.cached_tokens(OPUS, NOW + 10) == 1200
    assert conv.cached_tokens(OPUS, NOW + 4000) == 0
