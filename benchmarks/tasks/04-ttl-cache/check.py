import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

C = load().Cache


def make(capacity, ttl):
    now = [0]
    return C(capacity, ttl, lambda: now[0]), now


def lru():
    c, _ = make(2, 100)
    c.put("a", 1), c.put("b", 2), c.get("a"), c.put("c", 3)
    return (c.get("a"), c.get("b"), c.get("c"), c.get("z", 9), len(c)) == (1, None, 3, 9, 2)


def expiry_is_exact_and_not_extended_by_get():
    c, now = make(2, 10)
    c.put("a", 1)
    now[0] = 9
    alive = c.get("a") == 1
    now[0] = 10
    return alive and c.get("a") is None and len(c) == 0


def put_renews():
    c, now = make(2, 10)
    c.put("a", 1)
    now[0] = 9
    c.put("a", 2)
    now[0] = 18
    return c.get("a") == 2


def expired_dropped_before_live():
    c, now = make(2, 10)
    c.put("old", 1)
    now[0] = 5
    c.put("live", 2)
    now[0] = 9
    c.get("old")  # most recently used, but about to expire
    now[0] = 11
    c.put("new", 3)
    return c.get("live") == 2 and c.get("new") == 3 and len(c) == 2


def stored_none_is_a_hit():
    c, _ = make(2, 10)
    c.put("a", None)
    return c.get("a", "missing") is None


run(lru, expiry_is_exact_and_not_extended_by_get, put_renews, expired_dropped_before_live, stored_none_is_a_hit)
