import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json
import time

f = load().factor
DATA = json.loads((Path(__file__).parent / "data.json").read_text())


def group(name):
    def check():
        for coeffs, content, factors in DATA[name]:
            began = time.time()
            c, fs = f(list(coeffs))
            if time.time() - began > 10:
                raise RuntimeError("too slow")
            if c != content or sorted((list(p), m) for p, m in fs) != sorted((p, m) for p, m in factors):
                return False
        return True

    check.__name__ = name
    return check


run(*map(group, DATA))
