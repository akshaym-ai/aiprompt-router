import pytest

from claude_router.config import ENV_OVERRIDES, Config


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Never read the developer's own config or environment."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for var in (*ENV_OVERRIDES, "CLAUDE_ROUTER_CONFIG"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def cfg(tmp_path):
    return Config(
        upstream_base_url="https://api.anthropic.test",
        ollama_base_url="http://ollama.test",
        models={"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-6",
                "opus": "claude-opus-5-6", "fable": "off"},
        strategy="score",
        decisions_path=str(tmp_path / "decisions.jsonl"),
    )
