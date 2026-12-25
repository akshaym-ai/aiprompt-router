"""Hidden checks for the session benchmark: python check.py <project dir>"""

import sys
import threading

sys.path.insert(0, sys.argv[1])
import inventory as inv  # noqa: E402


def threads(n, target):
    ts = [threading.Thread(target=target, args=(i,), daemon=True) for i in range(n)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    return not any(t.is_alive() for t in ts)


def renamed():
    w = inv.Warehouse("a")
    w.add("x", 2, 3)
    return w.total_value() == 6 and not hasattr(w, "calc") and inv.report([w]) == {"a": 6}


def low_stock():
    w = inv.Warehouse("a")
    for name, qty in (("c", 3), ("a", 1), ("z", 50), ("b", 2)):
        w.add(name, qty, 1)
    return list(w.low_stock(10)) == ["a", "b", "c"]


def no_oversell():
    for _ in range(5):
        w, won = inv.Warehouse("a"), []
        w.add("x", 10, 1)
        if not threads(40, lambda i: won.append(1) if w.reserve("x", 1) else None):
            return False
        if len(won) != 10 or w.items["x"]["qty"] != 0:
            return False
    return True


def no_deadlock():
    a, b = inv.Warehouse("a"), inv.Warehouse("b")
    a.add("x", 100, 1), b.add("x", 100, 1)

    def work(i):
        for _ in range(20):
            inv.transfer(*((a, b) if i % 2 else (b, a)), "x", 1)

    return threads(8, work) and a.items["x"]["qty"] + b.items["x"]["qty"] == 200


passed = 0
for check in (renamed, low_stock, no_oversell, no_deadlock):
    try:
        ok = check()
    except Exception:
        ok = False
    passed += ok
    print(("pass " if ok else "FAIL ") + check.__name__)
print(f"{passed}/4")
