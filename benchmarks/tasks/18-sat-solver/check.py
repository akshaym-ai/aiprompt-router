import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import itertools
import json
import time

f = load().solve
DATA = json.loads((Path(__file__).parent / "data.json").read_text())


def good(n, clauses, satisfiable):
    began = time.time()
    model = f(n, [list(c) for c in clauses])
    took = time.time() - began
    if took > 20:
        raise RuntimeError(f"took {took:.0f}s")
    if model is None:
        return not satisfiable
    return satisfiable and len(model) == n and all(any(model[abs(x) - 1] == (x > 0) for x in c) for c in clauses)


def tiny_and_edge_cases():
    return good(0, [], True) and good(3, [], True) and good(1, [[1], [-1]], False) and good(2, [[]], False) and good(2, [[1, 1], [-1, 1, 2, -2]], True)


def small_random():
    return all(good(*c) for c in DATA["small"])


def hard_random():
    return all(good(*c) for c in DATA["large"])


def pigeonhole():
    v = lambda p, h: p * 6 + h + 1  # noqa: E731
    clauses = [[v(p, h) for h in range(6)] for p in range(7)]
    clauses += [[-v(p, h), -v(q, h)] for h in range(6) for p, q in itertools.combinations(range(7), 2)]
    return good(42, clauses, False)


def sudoku():
    grid = "8..........36......7..9.2...5...7.......457.....1...3...1....68..85...1..9....4.."
    v = lambda r, c, d: r * 81 + c * 9 + d + 1  # noqa: E731
    nine = range(9)
    groups = [[(r, c) for c in nine] for r in nine] + [[(r, c) for r in nine] for c in nine]
    groups += [[(a + i // 3, b + i % 3) for i in nine] for a in (0, 3, 6) for b in (0, 3, 6)]
    clauses = [[v(r, c, d) for d in nine] for r in nine for c in nine]
    for g in groups:
        for d in nine:
            clauses += [[-v(*a, d), -v(*b, d)] for a, b in itertools.combinations(g, 2)]
    clauses += [[v(i // 9, i % 9, int(x) - 1)] for i, x in enumerate(grid) if x != "."]
    return good(729, clauses, True)


run(tiny_and_edge_cases, small_random, hard_random, pigeonhole, sudoku)
