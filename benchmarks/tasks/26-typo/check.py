import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

m = load("validate")


def spelling():
    try:
        m.check(-1)
    except ValueError as e:
        return str(e) == "received a negative number: -1"


run(spelling, lambda: m.check(3) == 3)
