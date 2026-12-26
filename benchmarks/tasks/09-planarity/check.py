import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json
import random
import time

f = load().is_planar
SMALL = json.loads((Path(__file__).parent / "data.json").read_text())


def triangulation(n, seed):
    """A maximal planar graph with shuffled labels, built with random edge flips."""
    r = random.Random(seed)
    faces, edges = [(0, 1, 2), (0, 1, 2)], {(0, 1), (0, 2), (1, 2)}
    for v in range(3, n):
        i = r.randrange(max(0, len(faces) - 50), len(faces)) if r.random() < 0.5 else r.randrange(len(faces))
        a, b, c = faces[i]
        faces[i] = (a, b, v)
        faces += [(b, c, v), (a, c, v)]
        edges |= {(a, v), (b, v), (c, v)}
    names = list(range(n))
    r.shuffle(names)
    out = [(names[a], names[b]) for a, b in edges]
    r.shuffle(out)
    return out


def known_small_graphs():
    return all(bool(f(n, [tuple(e) for e in es])) == want for n, es, want in SMALL)


def large_planar():
    ok = True
    for seed in range(3):
        es = random.Random(seed).sample(triangulation(5000, seed), 14000)
        began = time.time()
        ok = ok and bool(f(5000, es)) and time.time() - began < 5
    return ok


def large_nonplanar():
    ok = True
    for seed in range(3):
        es = triangulation(4700, seed)  # adding any edge to a maximal planar graph breaks it
        have = {frozenset(e) for e in es}
        r = random.Random(seed)
        extra = next(e for e in iter(lambda: (r.randrange(4700), r.randrange(4700)), None) if e[0] != e[1] and frozenset(e) not in have)
        es.append(extra)
        r.shuffle(es)
        began = time.time()
        ok = ok and not f(4700, es) and time.time() - began < 5
    return ok


def subdivided_k5_and_long_path():
    n, es = 5, []
    for a in range(5):
        for b in range(a):
            chain = [a, *range(n, n + 400), b]
            n += 400
            es += zip(chain, chain[1:])
    es = list(es)
    return not f(n, es) and f(n, es[1:]) and f(20000, [(i, i + 1) for i in range(19999)])


run(known_small_graphs, large_planar, large_nonplanar, subdivided_k5_and_long_path)
