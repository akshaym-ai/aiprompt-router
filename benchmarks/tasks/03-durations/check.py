import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

f = load().parse_duration


def valid():
    return f("1h30m") == 5400 and f("45s") == 45 and f("2d 4h") == 187200 and f("1d1h1m1s") == 90061


def invalid():
    return all(raises(f, t) for t in ("", "  ", "h", "5", "5x", "1h foo", "1h30", "-5s"))


run(valid, invalid)
