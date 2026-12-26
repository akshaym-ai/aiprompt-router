"""Turn recorded judge answers into one table, scored the way the router uses them. Free, no models needed.

    python benchmarks/judge_report.py benchmarks/results/judges-2026-12-27.jsonl [--route 6]

--route 6 also plays the learning simulation with each judge's own mistakes, to see
how much a better judge is worth, on 6 cores. It takes a few minutes.
"""

import json
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

import learning

from claude_router.classifier import _RISKY_WORDS

SIZES = ("small", "normal", "complex")
WORLDS = ("haiku is strong", "sonnet is enough", "some work needs opus", "sonnet gets worse")


def mistakes(rows: list[dict]) -> dict:
    """How often each real size is called small, normal or complex, with one imaginary answer spread out."""
    table = {}
    for size in SIZES:
        got = [r["size"] for r in rows if r["label"] == size]
        table[size] = tuple((got.count(s) + 1 / 3) / (len(got) + 1) for s in SIZES)
    return table


def routed(args: tuple) -> tuple:
    model, table, world, seed = args
    learning.JUDGE = table
    return model, learning.play((world, "learned", seed, {}))[5]


def main() -> None:
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
    models = list(dict.fromkeys(r["model"] for r in rows))
    totals: dict[str, list[float]] = {m: [] for m in models}
    ours = {m: [r for r in rows if r["model"] == m and r["set"] in ("fresh", "wide")] for m in models}
    if "--route" in sys.argv:
        jobs = [(m, mistakes(ours[m]), w, s) for m in models for w in WORLDS for s in range(700, 703)]
        with Pool(int(sys.argv[sys.argv.index("--route") + 1])) as pool:
            for model, total in pool.imap_unordered(routed, jobs):
                totals[model].append(total)
    print("| Judge | Size right | Complex called small | Carry-on | Complaint | New task | Risky found, with word list "
          "| False risk, with word list | Median ms | Routing total |\n|---|" + "---:|" * 9)
    for m in models:
        sized = [r for r in ours[m] if r["label"] in SIZES]
        risk = [r["risky"] is True or bool(_RISKY_WORDS.search(r["text"])) for r in ours[m] if r["label"] == "risky"]
        false = [r["risky"] is True or bool(_RISKY_WORDS.search(r["text"])) for r in sized]

        def kind(label: str) -> str:
            got = [r["kind"] in (label, "follow_up") for r in ours[m] if r["label"] == label]
            return f"{sum(got)}/{len(got)}"
        print(f"| {m} | {sum(r['size'] == r['label'] for r in sized)}/{len(sized)}"
              f" | {sum(r['label'] == 'complex' and r['size'] == 'small' for r in sized)}"
              f" | {kind('continue')} | {kind('complaint')} | {sum(r['kind'] == 'new' for r in sized)}/{len(sized)}"
              f" | {sum(risk)}/{len(risk)} | {sum(false)}/{len(false)}"
              f" | {statistics.median(r['ms'] for r in rows if r['model'] == m):.0f}"
              f" | {f'{statistics.mean(totals[m]):.3f}' if totals[m] else ''} |")


if __name__ == "__main__":
    main()
