import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import threading
import time
from concurrent.futures import ThreadPoolExecutor

Orders = load("orders").Orders


def charged_once():
    calls = []

    def charge(customer, amount):
        time.sleep(0.05)
        calls.append(amount)
        return f"r{len(calls)}"

    o = Orders(charge)
    o.create("a", "ann", 5)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: o.pay("a"), range(8)))
    return got == ["r1"] * 8 and len(calls) == 1


def orders_do_not_block_each_other():
    both = threading.Barrier(2, timeout=3)

    def charge(customer, amount):
        both.wait()
        return amount

    o = Orders(charge)
    o.create("a", "ann", 1)
    o.create("b", "ann", 2)
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(o.pay, "ab")) == [1, 2]


def can_retry():
    answers = [RuntimeError("declined"), "ok"]

    def charge(customer, amount):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    o = Orders(charge)
    o.create("a", "ann", 1)
    try:
        o.pay("a")
        return False
    except RuntimeError:
        return o.pay("a") == "ok" and o.pay("a") == "ok"


run(charged_once, orders_do_not_block_each_other, can_retry)
