import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import copy

f = load("contacts").dedupe
R = lambda n, e, p: {"name": n, "email": e, "phone": p}  # noqa: E731


def merges():
    rows = [R("Ann", "a@x.com", ""), R("Bob", "b@x.com", "1"), R("Anna", " A@X.com ", "9"), R("", "a@x.com", "7")]
    before = copy.deepcopy(rows)
    out = f(rows)
    return [(r["name"], r["phone"]) for r in out] == [("Ann", "9"), ("Bob", "1")] and rows == before


def no_email():
    return len(f([R("A", "", "1"), R("A", "", "1"), R("B", None, "2"), R("C", "  ", "3")])) == 4


run(merges, no_email, lambda: f([]) == [])
