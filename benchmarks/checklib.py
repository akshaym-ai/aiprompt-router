"""Shared by the hidden checks: python <task>/check.py <solution dir>"""

import importlib
import sys
import time


def load(name="solution"):
    sys.path.insert(0, sys.argv[1])
    return importlib.import_module(name)


def run(*checks):
    passed = 0
    for check in checks:
        started = time.time()
        try:
            ok, note = bool(check()), ""
        except BaseException as e:  # a crash or SystemExit in the solution is a failure
            ok, note = False, f" ({type(e).__name__}: {e})"[:150]
        passed += ok
        print(f"{'pass' if ok else 'FAIL'} {check.__name__} {time.time() - started:.1f}s{note}")
    print(f"{passed}/{len(checks)}")
    sys.stdout.flush()
    sys.exit(passed != len(checks))


def raises(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False
