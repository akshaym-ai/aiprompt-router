import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

from datetime import datetime as D, timedelta

f = load().next_run


def field(text, lo, hi):
    out = set()
    for part in text.split(","):
        span, _, step = part.partition("/")
        a, b = (lo, hi) if span == "*" else map(int, (span.split("-") * 2)[:2])
        out |= set(range(a, b + 1, int(step or 1)))
    return out


def slow(expr, t):
    mi, h, dom, mon, dow = expr.split()
    M, H, d, m, w = field(mi, 0, 59), field(h, 0, 23), field(dom, 1, 31), field(mon, 1, 12), {x % 7 for x in field(dow, 0, 7)}
    either = dom[0] != "*" and dow[0] != "*"
    day = t.replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        a, b = day.day in d, day.isoweekday() % 7 in w
        if day.month in m and ((a or b) if either else (a and b)):
            for x in sorted(H):
                for y in sorted(M):
                    if day.replace(hour=x, minute=y) > t:
                        return day.replace(hour=x, minute=y)
        day += timedelta(days=1)


def same(*exprs):
    times = [D(2026, 1, 1), D(2026, 2, 28, 23, 59, 30), D(2027, 12, 31, 23, 59), D(2026, 6, 15, 10, 30), D(2026, 3, 1, 0, 0, 0, 5)]
    return all(f(e, t) == slow(e, t) for e in exprs for t in times)


def basics():
    return same("* * * * *", "0 0 * * *", "*/15 9-17 * * *", "10-40/10 3,5 * * *", "5 4 1 1 *")


def weekdays():
    return same("0 9 * * 1-5", "0 0 * * 0", "0 0 * * 7", "0 0 * * 5-7", "30 6 * * 1,3")


def day_or_weekday():
    return same("0 0 13 * 5", "0 0 1,15 * 1", "0 0 */2 * 1", "0 0 13 * */2", "0 0 31 * 0")


def leap_day():
    return f("0 0 29 2 *", D(2026, 1, 1)) == D(2028, 2, 29)


run(basics, weekdays, day_or_weekday, leap_day)
