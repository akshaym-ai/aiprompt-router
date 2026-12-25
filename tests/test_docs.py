"""Every TOML example in the docs must load."""

import re
import tomllib
from pathlib import Path

import pytest

from claude_router.classifier import ClassifierResult
from claude_router.config import Config
from claude_router.policy import decide

ROOT = Path(__file__).parent.parent
BLOCKS = [
    (name, block)
    for name in ("README.md", "docs/complexity.md")
    for block in re.findall(r"```toml\n(.*?)```", (ROOT / name).read_text(), re.DOTALL)
]


@pytest.mark.parametrize("name,block", BLOCKS)
def test_example_loads(name, block):
    Config()._merge(tomllib.loads(block))


def picks(marker):
    text = (ROOT / "docs/complexity.md").read_text().split(marker, 1)[1]
    cfg = Config()._merge(tomllib.loads(re.search(r"```toml\n(.*?)```", text, re.DOTALL)[1]))
    return [decide(ClassifierResult(complexity=c), cfg).model.split("-")[1] for c in (0.3, 0.5, 0.7, 0.8, 0.9)]


def test_presets_do_what_the_guide_says():
    assert picks("**Quality first.**") == ["haiku", "sonnet", "opus", "opus", "opus"]
    assert picks("**Lowest cost.**") == ["haiku", "sonnet", "sonnet", "sonnet", "sonnet"]
    assert picks("**No Haiku.**") == ["sonnet", "sonnet", "sonnet", "opus", "opus"]
    assert picks("**Use Fable") == ["haiku", "sonnet", "sonnet", "opus", "fable"]
