import tomllib

import pytest

from claude_router import setup
from claude_router.config import Config


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine with everything installed; returns the config path and a way to set its memory."""
    path = tmp_path / "home" / "config.toml"
    monkeypatch.delenv("CLAUDE_ROUTER_CONFIG", raising=False)
    monkeypatch.setattr(setup, "HOME_CONFIG", path)
    monkeypatch.setattr(setup.shutil, "which", lambda name: name)
    monkeypatch.setattr(setup, "installed_models", lambda cfg: ["gemma4:e4b", "qwen3:4b", "embeddinggemma:latest"])
    return path, lambda gb: monkeypatch.setattr(setup, "memory_gb", lambda: gb)


def judge(path):
    return tomllib.loads(path.read_text())["ollama"]["model"]


@pytest.mark.parametrize("gb,light,expected", [
    (48, False, "gemma4:e4b"), (16, False, "qwen3:4b"), (48, True, "qwen3:4b"), (None, False, "gemma4:e4b"),
])
def test_the_judge_fits_the_machine(machine, gb, light, expected):
    path, set_memory = machine
    set_memory(gb)
    assert setup.run_setup(Config(), check_only=False, assume_yes=True, light=light) == 0
    assert judge(path) == expected


def test_a_chosen_judge_is_kept(machine):
    path, set_memory = machine
    set_memory(16)
    chosen = Config(ollama_model="embeddinggemma:latest")  # any model that is not the default
    assert setup.run_setup(chosen, check_only=False, assume_yes=True) == 0
    assert judge(path) == "embeddinggemma:latest"


def test_an_existing_config_is_never_changed(machine):
    path, set_memory = machine
    set_memory(16)
    path.parent.mkdir()
    path.write_text("# mine\n")
    assert setup.run_setup(Config(), check_only=False, assume_yes=True, has_config=True) == 0
    assert setup.run_setup(Config(), check_only=False, assume_yes=True, has_config=True, light=True) == 1
    assert path.read_text() == "# mine\n"


def test_doctor_writes_nothing(machine):
    path, set_memory = machine
    set_memory(16)
    assert setup.run_setup(Config(), check_only=True, assume_yes=False) == 0
    assert not path.exists()
