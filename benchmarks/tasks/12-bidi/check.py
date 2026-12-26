import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json

f = load().levels
DATA = json.loads((Path(__file__).parent / "data.json").read_text())


def group(name):
    def check():
        bad = [c for c in DATA[name] if list(f(list(c[0]), c[1])) != c[2]]
        if bad:
            raise RuntimeError(f"{len(bad)} of {len(DATA[name])} wrong")
        return True

    check.__name__ = name
    return check


run(*map(group, DATA))
