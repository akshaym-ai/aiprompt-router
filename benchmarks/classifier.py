"""Score 60 labelled prompts with the local classifier. Free; needs only Ollama.

    python benchmarks/classifier.py

Tests the "score" strategy, whichever one you use. It reads your own config, so
rerun it after changing cutoffs or the classifier model.
"""

import asyncio
import json
import statistics
from collections import Counter
from dataclasses import replace
from pathlib import Path

from claude_router.classifier import classify
from claude_router.config import Config

WANT = {"easy": "haiku", "medium": "sonnet", "hard": "opus", "follow_up": "keep"}


async def main() -> None:
    cfg = replace(Config.load(), strategy="score")
    prompts = json.loads((Path(__file__).parent / "prompts.json").read_text())
    await classify("warm up", cfg)
    table, scores, times, misses = {}, {}, [], []
    for label, texts in prompts.items():
        picks, scores[label] = Counter(), Counter()
        for text in texts:
            r = await classify(text, cfg)
            if not r.ok:
                raise SystemExit(f"classifier failed: {r.error}")
            tier = next((t for t in cfg.active_tiers() if r.complexity <= t.max_complexity), cfg.active_tiers()[-1])
            pick = "keep" if r.follow_up else tier.model
            picks[pick] += 1
            scores[label][f"{r.complexity:.2f}"] += 1
            times.append(r.latency_ms)
            if pick != WANT[label]:
                misses.append(f"{label:10} -> {pick:7} {r.complexity:.2f} q={r.quality:.2f}  {text}")
        table[label] = picks
    columns = [*dict.fromkeys(t.model for t in cfg.active_tiers()), "keep"]
    print(f"{'':10}" + "".join(f"{c:>8}" for c in columns))
    for label, picks in table.items():
        print(f"{label:10}" + "".join(f"{picks[c]:8}" for c in columns))
    total = sum(map(len, prompts.values()))
    print(f"\ncorrect {total - len(misses)}/{total}")
    print(f"latency median {statistics.median(times):.0f} ms, p95 {statistics.quantiles(times, n=20)[-1]:.0f} ms")
    print("\nscores:")
    for label, counts in scores.items():
        print(f"{label:10} " + "  ".join(f"{k} x{n}" for k, n in sorted(counts.items())))
    print("\nmisses:\n" + "\n".join(misses))


asyncio.run(main())
