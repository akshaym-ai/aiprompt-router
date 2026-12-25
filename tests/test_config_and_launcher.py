import json
import tomllib

import pytest

from claude_router.config import EXAMPLE_TOML, Config
from claude_router.launcher import child_env, claude_args, has_chosen_effort


def test_example_config_matches_defaults():
    assert Config()._merge(tomllib.loads(EXAMPLE_TOML)) == Config()


def test_file_then_env(tmp_path, monkeypatch):
    path = tmp_path / "c.toml"
    path.write_text('[models]\nopus = "claude-opus-5-5"\n[sticky]\nenabled = true\n')
    monkeypatch.setenv("CLAUDE_ROUTER_STICKY", "false")
    cfg = Config.load(path)
    assert cfg.resolve("opus") == "claude-opus-5-5"
    assert cfg.resolve("haiku") == "claude-haiku-5-5"
    assert cfg.sticky is False


@pytest.mark.parametrize("toml", [
    '[auth]\nmode = "nope"', '[sticky]\nenabled = "maybe"', '[models]\nsonnet = "off"', '[models]\ngpt = "x"',
])
def test_bad_config_is_rejected(tmp_path, toml):
    path = tmp_path / "c.toml"
    path.write_text(toml)
    with pytest.raises(ValueError):
        Config.load(path)


ENV = {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t", "PATH": "/bin"}


def test_auth_auto_changes_nothing():
    env, _ = child_env(Config(), "http://x", ENV)
    assert (env["ANTHROPIC_API_KEY"], env["ANTHROPIC_AUTH_TOKEN"]) == ("k", "t")


def test_auth_subscription_hides_keys():
    env, _ = child_env(Config(auth_mode="subscription"), "http://x", ENV)
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_AUTH_TOKEN" not in env


def test_auth_api_key_uses_the_named_variable():
    cfg = Config(auth_mode="api_key", api_key_env="MY_KEY")
    env, added = child_env(cfg, "http://x", {**ENV, "MY_KEY": "mine"})
    assert env["ANTHROPIC_API_KEY"] == "mine" and "ANTHROPIC_AUTH_TOKEN" not in env
    assert "mine" not in json.dumps(added)  # `added` ends up on the command line
    with pytest.raises(ValueError):
        child_env(cfg, "http://x", ENV)


def test_launcher_respects_user_flags():
    assert claude_args(["-p", "hi"], {})[:2] == ["--model", "claude-router-auto"]
    args = claude_args(["--model=opus", "--settings", "s.json"], {})
    assert args == ["--model=opus", "--settings", "s.json"]


def test_effort_defaults_to_medium_only_when_unchosen(tmp_path):
    assert "--effort" in claude_args([], {}, effort_chosen=False)
    assert "--effort" not in claude_args([], {}, effort_chosen=True)
    assert claude_args(["--effort", "max"], {}, effort_chosen=False).count("--effort") == 1
    env = {"CLAUDE_CONFIG_DIR": str(tmp_path)}
    assert not has_chosen_effort(env)
    (tmp_path / "settings.json").write_text('{"effortLevel": "high"}')
    assert has_chosen_effort(env)
