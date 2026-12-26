import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

f = load().slugify


def examples():
    cases = {"Hello, World!": "hello-world", "  a--b  ": "a-b", "": "", "!!!": "", "Caf\u00e9 9": "caf-9", "a_b": "a-b", "X": "x"}
    return all(f(k) == v for k, v in cases.items())


run(examples)
