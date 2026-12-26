import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import inspect

m = load("text")
FUNCTIONS = [m.shout, m.repeat, m.initials]


def documented():
    return all(f.__doc__ and all(p.annotation is not p.empty for p in inspect.signature(f).parameters.values())
               and inspect.signature(f).return_annotation is not inspect.Signature.empty for f in FUNCTIONS)


run(documented, lambda: (m.shout("a"), m.repeat("ab"), m.repeat("a", 3), m.initials("Ann Lee")) == ("A!", "abab", "aaa", "AL"))
