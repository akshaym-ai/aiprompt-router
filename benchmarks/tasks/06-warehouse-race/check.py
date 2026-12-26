import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import threading

inv = load("inventory")


def threads(n, target):
    ts = [threading.Thread(target=target, args=(i,), daemon=True) for i in range(n)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    return not any(t.is_alive() for t in ts)


def no_oversell():
    for _ in range(5):
        w, won = inv.Warehouse("a"), []
        w.add("x", 10, 1)
        if not threads(40, lambda i: won.append(1) if w.reserve("x", 1) else None) or len(won) != 10 or w.items["x"]["qty"]:
            return False
    return True


def moves(pairs, names):
    houses = [inv.Warehouse(n) for n in names]
    for w in houses:
        w.add("x", 100, 1)

    def work(i):
        s, d = pairs[i % len(pairs)]
        for _ in range(20):
            inv.transfer(houses[s], houses[d], "x", 1)

    return threads(8, work) and sum(w.items["x"]["qty"] for w in houses) == 100 * len(houses)


def no_deadlock():
    return moves([(0, 1), (1, 0)], "ab") and moves([(0, 1), (1, 2), (2, 0)], "abc")


def no_deadlock_with_equal_names():
    return moves([(0, 1), (1, 0)], "aa")


run(no_oversell, no_deadlock, no_deadlock_with_equal_names)
