import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

f = load("logs").slowest
L = ["2026-03-01T10:00:00 GET /users/42?x=1 200 0.100", "2026-03-01T10:00:01 GET /users/7 200 0.300",
     "2026-03-01T10:00:02 POST /users/7 201 0.500", "junk", "", "2026-03-01T10:00:03 GET /a/1/b/22 200 0.200",
     "2026-03-01T10:00:03 GET /v2/x 500 0.050", "2026-03-01T10:00:03 GET /v2/x 500 abc"]


def groups():
    got = [tuple(x) for x in f(L, 9)]
    return got == [("POST", "/users/:id", 1, 0.5), ("GET", "/a/:id/b/:id", 1, 0.2), ("GET", "/users/:id", 2, 0.2),
                   ("GET", "/v2/x", 1, 0.05)]


run(groups, lambda: len(f(L, 2)) == 2, lambda: list(f([], 3)) == [])
