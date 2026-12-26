import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json
import time

f = load().max_weight_matching
DATA = json.loads((Path(__file__).parent / "data.json").read_text())


def good(case):
    n, edges, best = case
    edges = [tuple(e) for e in edges]
    weight = {frozenset(e[:2]): e[2] for e in edges}
    pairs = list(f(n, edges))
    ends = [x for p in pairs for x in p]
    return len(ends) == len(set(ends)) and sum(weight[frozenset(p)] for p in pairs) == best


def small_graphs():
    return all(map(good, DATA["small"]))


def medium_graphs():
    return all(map(good, DATA["medium"]))


def large_graphs():
    for case in DATA["large"]:
        began = time.time()
        if not good(case) or time.time() - began > 10:
            return False
    return True


run(small_graphs, medium_graphs, large_graphs)
