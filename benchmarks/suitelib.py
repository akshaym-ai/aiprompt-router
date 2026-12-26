"""Scores a solution on a long list of cases, each with its own time limit."""

import signal
import sys


class TooSlow(BaseException):
    pass


def score(cases, attempt, need=0.95, seconds=3):
    def stop(*_):
        raise TooSlow

    signal.signal(signal.SIGALRM, stop)
    sys.setrecursionlimit(5000)
    wrong = []
    for number, case in enumerate(cases):
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            ok = attempt(*case)
        except (Exception, TooSlow, SystemExit):
            ok = False
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        if not ok:
            wrong.append(number)
    right = len(cases) - len(wrong)
    print(f"wrong: {wrong[:25]}")
    print(f"{'pass' if right >= need * len(cases) else 'FAIL'} score {right}/{len(cases)}")
