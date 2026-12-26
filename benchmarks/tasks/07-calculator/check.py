import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import random

f = load().evaluate


def precedence():
    cases = ["-2**2", "2**-1", "2**3**2", "1-2-3", "8/4/2", "2*-3", "--3", "-+-3", "2**-2**2", "(1+2)*3", " 1 +\t2 ", ".5+2", "-(2)**2", "2 - -2"]
    return all(abs(f(c) - eval(c)) < 1e-9 for c in cases)


def random_expressions():
    r = random.Random(1)

    def make(d):
        k = r.random()
        if d == 0 or k < 0.2:
            return r.choice(["1", "2", "3", "1.5", ".5"])
        if k < 0.35:
            return r.choice("+-") + make(d - 1)
        if k < 0.5:
            return "(" + make(d - 1) + ")"
        return make(d - 1) + r.choice([" + ", "-", "*", " /", "**"]) + make(d - 1)

    n = 0
    while n < 500:
        e = make(4)
        try:
            want = eval(e)
        except ArithmeticError:
            continue
        if isinstance(want, complex) or abs(want) > 1e12:
            continue
        n += 1
        if abs(f(e) - want) > 1e-9 * max(1, abs(want)):
            return False
    return True


def invalid():
    return all(raises(f, t) for t in ("", " ", "1+", "(1", "1)", "1 2", "a", "1..2", "* 2", "()", "2 * * 3", "1//2", "."))


run(precedence, random_expressions, invalid)
