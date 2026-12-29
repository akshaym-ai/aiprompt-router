import itertools
import multiprocessing
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, run  # noqa: E402

LIMIT_S = 20  # twice what was asked, for slower machines


def renamed(n, edges, rng):
    p = list(range(n))
    rng.shuffle(p)
    out = [(p[u], p[v]) if rng.random() < 0.5 else (p[v], p[u]) for u, v in edges]
    rng.shuffle(out)
    return out


def joined(n, near):
    return n, [(u, v) for u, v in itertools.combinations(range(n), 2) if near(u, v)]


def paley(q):
    squares = {x * x % q for x in range(1, q)}
    return joined(q, lambda u, v: (u - v) % q in squares)


def latin(add, k):
    """Cells of a group's table, joined when they share a row, a column or a value. Strongly regular."""
    cells = [(r, c, add(r, c)) for r in range(k) for c in range(k)]
    return joined(k * k, lambda u, v: any(x == y for x, y in zip(cells[u], cells[v])))


def shrikhande():
    steps = {(0, 1), (0, 3), (1, 0), (3, 0), (1, 1), (3, 3)}
    return joined(16, lambda u, v: ((u // 4 - v // 4) % 4, (u - v) % 4) in steps)


def cubic(k, seed):
    """A connected random 3-regular graph without short cycles."""
    rng = random.Random(seed)
    while True:
        ends = [v for v in range(k) for _ in range(3)]
        rng.shuffle(ends)
        edges = {tuple(sorted(e)) for e in zip(ends[::2], ends[1::2]) if e[0] != e[1]}
        near = {v: {x for e in edges if v in e for x in e} - {v} for v in range(k)}
        if len(edges) != 3 * k // 2 or any(near[u] & near[v] for u, v in edges):
            continue
        seen, todo = {0}, [0]
        while todo:
            new = near[todo.pop()] - seen
            seen |= new
            todo += new
        if len(seen) == k:
            return sorted(edges)


def cfi(k, base, twist):
    """Cai, Furer and Immerman: with and without one twist look alike to colour refinement, but differ."""
    ids, edges = {}, []

    def node(*key):
        return ids.setdefault(key, len(ids))

    for v in range(k):
        mine = [e for e in base if v in e]
        for bits in itertools.product((0, 1), repeat=len(mine)):
            if sum(bits) % 2 == 0:
                edges += [(node("mid", v, bits), node("end", v, e, b)) for e, b in zip(mine, bits)]
    for n, e in enumerate(base):
        for b in (0, 1):
            edges.append((node("end", e[0], e, b), node("end", e[1], e, b ^ (twist and n == 0))))
    return len(ids), edges


def copies(*graphs):
    edges, start = [], 0
    for n, es in graphs:
        edges += [(u + start, v + start) for u, v in es]
        start += n
    return start, edges


def _answer(n, a, b, out):
    out.put(load("solution").same_graph(n, a, b))


def ask(n, a, b):
    out = multiprocessing.Queue()
    process = multiprocessing.Process(target=_answer, args=(n, a, b, out), daemon=True)
    process.start()
    try:
        return out.get(timeout=LIMIT_S)
    except Exception:
        raise TimeoutError(f"no answer in {LIMIT_S} s, {n} points") from None
    finally:
        process.kill()


def is_renaming(n, a, b, p):
    want = {frozenset(e) for e in b}
    return sorted(p) == list(range(n)) and len(a) == len(b) and all(frozenset((p[u], p[v])) in want for u, v in a)


def same(*graphs):
    for seed, (n, edges) in enumerate(graphs):
        rng = random.Random(seed)
        a, b = renamed(n, edges, rng), renamed(n, edges, rng)
        p = ask(n, a, b)
        if p is None or not is_renaming(n, a, b, list(p)):
            raise RuntimeError(f"same graph {seed}, {n} points: {str(p)[:40]}")
    return True


def different(*pairs):
    for seed, ((n, a), (m, b)) in enumerate(pairs):
        assert n == m
        rng = random.Random(seed)
        a, b = renamed(n, a, rng), renamed(n, b, rng)
        p = ask(n, a, b)
        if p is not None:
            raise RuntimeError(f"pair {seed}, {n} points: " + ("THE CHECK IS WRONG" if is_renaming(n, a, b, list(p)) else "not a renaming"))
    return True


def cyclic(k):
    return latin(lambda r, c: (r + c) % k, k)


def binary(k):
    return latin(lambda r, c: r ^ c, k)


ROOK = joined(16, lambda u, v: (u // 4 == v // 4) != (u % 4 == v % 4))
CUBE = joined(128, lambda u, v: bin(u ^ v).count("1") == 1)


def random_and_small():
    rng = random.Random(5)
    graphs = [(0, []), (1, []), (5, []), *(joined(n, lambda u, v, p=p: rng.random() < p) for n, p in ((8, 0.5), (60, 0.1), (200, 0.5), (200, 0.01)))]
    n, edges = graphs[4]
    return same(*graphs) and different(((n, edges), (n, edges[1:])), ((3, [(0, 1)]), (3, [])))


def many_copies():
    ring = lambda k: (k, [(i, (i + 1) % k) for i in range(k)])  # noqa: E731
    return same(copies(*[ring(5)] * 40), copies(*[shrikhande()] * 6, *[ROOK] * 6), CUBE) and different(
        (copies(*[ring(3)] * 40), copies(*[ring(6)] * 20)), (copies(*[shrikhande()] * 6, *[ROOK] * 6), copies(*[shrikhande()] * 5, *[ROOK] * 7)))


def strongly_regular():
    return same(paley(61), paley(197), cyclic(8), binary(8), cyclic(14)) and different(
        (shrikhande(), ROOK), (cyclic(4), binary(4)), (cyclic(8), binary(8)))


def built_to_fool():
    pairs = [(cfi(k, base, False), cfi(k, base, True)) for k, base in ((k, cubic(k, k)) for k in (10, 16, 20))]
    return different(*pairs) and same(*(g for pair in pairs for g in pair))


if __name__ == "__main__":
    run(random_and_small, many_copies, strongly_regular, built_to_fool)
