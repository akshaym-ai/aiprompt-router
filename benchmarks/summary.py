"""Add up every recorded run into the tables used in the docs. Free.

    python benchmarks/summary.py [--tasks]     # --tasks: one row per task
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
FILES = [
    "tasks-2026-12-26", "fresh-2026-12-26", "long-2026-12-27", "suites-2026-12-27", "everyday-2026-12-27",
    "learned-2026-12-27", "learned-pass2-2026-12-27", "sonnet-pass2-2026-12-27",
    "repeats-2026-12-27", "repeats-opus-2026-12-27", "v2-pass2-2026-12-28", "v2-pass3-2026-12-28",
]
# Left out: v2-2026-12-28, a pass with an earlier wording of the risk question.
MODES = {"haiku": "Always Haiku", "sonnet": "Always Sonnet", "opus": "Always Opus", "router_learned": "Router v0.2.0", "router_v2": "**Router v0.3.0**"}


def main() -> None:
    runs = defaultdict(list)
    for name in FILES:
        path = HERE / f"results/{name}.jsonl"
        for line in path.read_text().splitlines() if path.exists() else []:
            r = json.loads(line)
            if name.startswith("v2-") and r["mode"] == "router_learned":
                r["mode"] = "router_v2"
            if r["mode"] in MODES and not r.get("out_of_money"):
                runs[r["task"], r["mode"]].append(r)
    tasks = sorted({t for t, _ in runs})

    def mean(task: str, mode: str, key: str) -> float:
        got = runs[task, mode]
        return sum(r[key] for r in got) / len(got)

    print("Averaged per task first, so tasks we repeated do not count more.\n")
    print("| Setup | Expected solved | Cost | Time | Runs |\n|---|---:|---:|---:|---:|")
    for mode, label in MODES.items():
        done = [t for t in tasks if runs[t, mode]]
        print(f"| {label} | {sum(mean(t, mode, 'solved') for t in done):.1f} of {len(done)}"
              f" | ${sum(mean(t, mode, 'cost_usd') for t in done):.2f}"
              f" | {sum(mean(t, mode, 'seconds') for t in done) / 60:.0f} min | {sum(len(runs[t, mode]) for t in done)} |")
    if "--tasks" in sys.argv:
        print("\n| Task | " + " | ".join(MODES.values()) + " |\n|---|" + "---:|" * len(MODES))
        for t in tasks:
            cells = []
            for mode in MODES:
                got = runs[t, mode]
                cells.append(f"{sum(r['solved'] for r in got)}/{len(got)} ${mean(t, mode, 'cost_usd'):.3f}"
                             f" {mean(t, mode, 'seconds'):.0f}s" if got else "")
            print(f"| {t} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
