import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json
import time

solve = load().solve
CASES = json.loads((Path(__file__).parent / "data.json").read_text())


def check(case):
    jobs = [[tuple(o) for o in j] for j in case["jobs"]]
    began = time.time()
    starts = solve(jobs, 20)
    if time.time() - began > 22:
        raise RuntimeError("over the time limit")
    busy, end = {}, 0
    for job, row in zip(jobs, starts, strict=True):
        ready = 0
        for (m, d), s in zip(job, row, strict=True):
            if s < ready - 1e-9:
                raise RuntimeError("job order broken")
            ready = s + d
            busy.setdefault(m, []).append((s, ready))
        end = max(end, ready)
    for spans in busy.values():
        spans.sort()
        if any(a[1] > b[0] + 1e-9 for a, b in zip(spans, spans[1:])):
            raise RuntimeError("machine overlap")
    if end > case["best"] * 1.04:
        raise RuntimeError(f"makespan {end}, optimal {case['best']}")
    return True


def instance_1():
    return check(CASES[0])


def instance_2():
    return check(CASES[1])


def instance_3():
    return check(CASES[2])


run(instance_1, instance_2, instance_3)
