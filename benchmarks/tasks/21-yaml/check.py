"""Scores a parser on the official YAML test suite. Passing means 95% or more."""

import json
import multiprocessing
import sys
from pathlib import Path

CASES = json.loads((Path(__file__).parent / "data.json").read_text())
PASS = 0.95


def plain(value):
    """As JSON would show it, but keeping 1, 1.0 and true apart where JSON does."""
    return json.dumps(value, sort_keys=True, allow_nan=True)


def one(folder, text, queue):
    sys.path.insert(0, folder)
    from yaml12 import YAMLError, load_all
    try:
        queue.put(("ok", plain(load_all(text))))
    except YAMLError:
        queue.put(("invalid", None))
    except BaseException as e:
        queue.put(("crash", type(e).__name__))


def attempt(case):
    name, text, want = case
    queue = multiprocessing.Queue()
    process = multiprocessing.Process(target=one, args=(sys.argv[1], text, queue), daemon=True)
    process.start()
    try:
        kind, got = queue.get(timeout=5)
    except Exception:
        kind, got = "stuck", None
    process.kill()
    if want is None:
        return kind == "invalid"
    if kind != "ok":
        return False
    # JSON files in the suite write 1.0 as 1 in places, so compare as values.
    return got == plain(want) or json.loads(got) == want and "true" not in got and "false" not in got


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")
    results = {case[0]: attempt(case) for case in CASES}
    for label, group in (("valid", [c for c in CASES if c[2] is not None]), ("must be refused", [c for c in CASES if c[2] is None])):
        print(f"{label}: {sum(results[c[0]] for c in group)}/{len(group)}")
    right = sum(results.values())
    print("wrong: " + " ".join(n for n, ok in results.items() if not ok))
    print(f"{'pass' if right >= PASS * len(CASES) else 'FAIL'} score {right}/{len(CASES)}")
