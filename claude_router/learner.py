"""Learns which model is good enough for which work.

Every finished task leaves one example: what the request was like (a small
embedding, never its text), which model did it, and how it seems to have gone.
For a new task the learner estimates each model's chance of success from similar
past work, and picks the one with the lowest expected total: price, plus waiting
time, plus the chance of a wrong answer times what a wrong answer costs you.

Success is judged from signals, not certainty, so each example has a weight.
The weights are kept close together on purpose: if silence counted for much less
than a complaint, every model in use would look worse than one never tried.
"""

from __future__ import annotations

import array
import json
import math
import random
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

DIMENSIONS = 128  # EmbeddingGemma is trained so that a prefix of its vector still works
MAX_EXAMPLES = 5000

# Starting beliefs, worth PRIOR_STRENGTH examples: cheapest model first.
# Much weaker, and one early complaint sends everything to the strongest model, where it then stays.
PRIOR = {
    "small": (0.95, 0.98, 0.99, 0.99),
    "normal": (0.85, 0.96, 0.97, 0.98),
    "complex": (0.70, 0.93, 0.95, 0.96),
}
PRIOR_STRENGTH = 60.0
# Dollars and seconds per task: averages from our benchmarks, cheapest model first.
USAGE = {
    "small": ((0.005, 11), (0.064, 8), (0.145, 11), (0.29, 14)),
    "normal": ((0.018, 130), (0.133, 48), (0.296, 54), (0.59, 70)),
    "complex": ((0.099, 251), (0.407, 166), (1.185, 216), (2.37, 280)),
}
USAGE_STRENGTH = 5.0
CLOSEST = 5  # the closest few past tasks set the scale for "very similar"
FOCUS = 8.0  # higher = only very similar tasks count
CLEARLY_CLOSER = 0.15  # how far above ordinary similarity a task must be to count as related
# What a wrong answer costs, relative to failure_cost: a bad typo fix takes seconds to redo, a bad
# redesign can take hours. Without this every small task would go to a stronger model than it needs.
FAILURE_SCALE = {"small": 0.2, "normal": 1.0, "complex": 3.0}
RISKY_SCALE = 5.0  # whatever the size: a one-line mistake in payments is not a small mistake
HALF_LIFE = 1000  # after this many newer tasks, an example counts half: models and code change
LOCAL_STRENGTH = 8.0  # related tasks needed before they outweigh the overall record


@dataclass(frozen=True)
class Example:
    vector: tuple[float, ...]
    size: str
    level: int  # position of the model on the ladder, cheapest = 0
    success: float
    weight: float
    dollars: float | None = None
    seconds: float | None = None


@dataclass(frozen=True)
class Choice:
    level: int
    chances: tuple[float, ...]  # estimated success per model
    explored: bool = False

    def reason(self, families: list[str], size: str, risky: bool) -> str:
        shown = ", ".join(f"{f} {c:.0%}" for f, c in zip(families, self.chances))
        return (f"{'trying a neighbour' if self.explored else 'best value'} for {'risky ' if risky else ''}{size} work"
                f" ({shown})")


def normalise(vector: list[float]) -> tuple[float, ...]:
    short = vector[:DIMENSIONS]
    length = math.sqrt(sum(x * x for x in short)) or 1.0
    return tuple(x / length for x in short)


class Learner:
    def __init__(
        self, failure_cost: float = 5.0, explore: float = 0.02, optimism: float = 0.0,
        minute_value: float = 0.10, seed: int | None = None,
    ) -> None:
        self.failure_cost, self.explore, self.optimism = failure_cost, explore, optimism  # failure_cost: dollars, for normal work
        self.minute_value = minute_value  # dollars a minute of waiting is worth
        self._examples: dict[str, Example] = {}
        self._random = random.Random(seed)

    @property
    def examples(self) -> list[Example]:
        return list(self._examples.values())

    def add(self, example: Example, key: str | None = None) -> None:
        """Adding the same key again replaces it: later signals know better."""
        self._examples[key or f"#{len(self._examples)}-{self._random.random()}"] = example
        if len(self._examples) > MAX_EXAMPLES:
            for old in list(self._examples)[: MAX_EXAMPLES // 10]:  # models and code change
                del self._examples[old]

    def _related(self, vector: tuple[float, ...]) -> list[tuple[Example, float]]:
        """Every example with how related it is to this task, 0 to 1."""
        examples = list(self._examples.values())
        if not vector:
            return [(e, 0.0) for e in examples]
        closeness = [sum(a * b for a, b in zip(vector, e.vector)) if e.vector else -1.0 for e in examples]
        ranked = sorted(closeness, reverse=True)
        if not ranked:
            return []
        # Embeddings of coding requests are all somewhat alike, so judge closeness against what is
        # ordinary here instead of a fixed cutoff.
        # Everything similar counts, however much there is, so estimates get steadier with experience.
        top = ranked[:CLOSEST]
        near = sum(top) / len(top)
        ordinary = ranked[len(ranked) // 2] if len(ranked) >= 40 else ranked[-1]
        # If most past work is of this very kind, the middle is not "ordinary" but "the same".
        ordinary = min(ordinary, near - 2 * CLEARLY_CLOSER) if near > 1 - 2 * CLEARLY_CLOSER else ordinary
        near = max(near, ordinary + CLEARLY_CLOSER)
        return [(e, min(1.0, max(0.0, (c - ordinary) / (near - ordinary))) ** FOCUS) for e, c in zip(examples, closeness)]

    def chances(self, vector: tuple[float, ...], size: str, levels: int) -> list[tuple[float, float]]:
        """(estimated success, uncertainty) for each model, cheapest first."""
        return self._chances(self._related(vector), size, levels)

    def _chances(self, related: list, size: str, levels: int) -> list[tuple[float, float]]:
        prior = PRIOR.get(size, PRIOR["normal"])
        overall = [[prior[min(i, 3)] * PRIOR_STRENGTH, PRIOR_STRENGTH] for i in range(levels)]
        local = [[0.0, 0.0] for _ in range(levels)]
        for age, (e, closeness) in enumerate(reversed(related)):
            level, weight = min(e.level, levels - 1), e.weight * 0.5 ** (age / HALF_LIFE)
            if e.size == size:
                overall[level][0] += weight * e.success
                overall[level][1] += weight
            local[level][0] += closeness * weight * e.success
            local[level][1] += closeness * weight
        # The overall record is the starting point, and related tasks move it.
        found = [[good + LOCAL_STRENGTH * a / b, n + LOCAL_STRENGTH] for (a, b), (good, n) in zip(overall, local)]
        # A stronger model should not look worse than a weaker one. Where it does, that is noise: pool them.
        pools: list[list[float]] = []
        for good, n in found:
            pools.append([good, n, 1])
            while len(pools) > 1 and pools[-2][0] / pools[-2][1] > pools[-1][0] / pools[-1][1]:
                last = pools.pop()
                pools[-1] = [x + y for x, y in zip(pools[-1], last)]
        means = [good / n for good, n, count in pools for _ in range(int(count))]
        return [(m, math.sqrt(m * (1 - m) / (n + 1))) for m, (_, n) in zip(means, found)]

    def usage(self, vector: tuple[float, ...], size: str, levels: int) -> list[float]:
        """Expected price of each model on this work, with waiting time turned into money."""
        return self._usage(self._related(vector), size, levels)

    def _usage(self, related: list, size: str, levels: int) -> list[float]:
        prior = USAGE.get(size, USAGE["normal"])
        # Averaged as logarithms, so that one huge task does not swamp the rest.
        totals = [[USAGE_STRENGTH * math.log(d), USAGE_STRENGTH * math.log(s), USAGE_STRENGTH]
                  for d, s in (prior[min(i, 3)] for i in range(levels))]
        for e, closeness in related:
            weight = max(closeness, 0.05 if e.size == size else 0.0)
            if weight and e.dollars and e.seconds and e.level < levels:
                total = totals[e.level]
                total[0] += weight * math.log(e.dollars)
                total[1] += weight * math.log(max(e.seconds, 1.0))
                total[2] += weight
        return [math.exp(d / n) + self.minute_value * math.exp(s / n) / 60 for d, s, n in totals]

    def choose(self, vector: tuple[float, ...], size: str, levels: int, risky: bool = False,
               extra: tuple[float, ...] = ()) -> Choice:
        """`extra` is the added price per model in this conversation, such as loading a long chat."""
        related = self._related(vector)
        estimates = self._chances(related, size, levels)
        means = tuple(m for m, _ in estimates)
        failure_cost = self.failure_cost * (RISKY_SCALE if risky else FAILURE_SCALE.get(size, 1.0))
        # Normally a cheaper model gets the benefit of the doubt until the evidence is in; without
        # that it is never tried, and we never learn it was good enough. Risky work is the reverse.
        lean = -1.0 if risky else self.optimism
        price = [a + b for a, b in zip(self._usage(related, size, levels), extra or (0.0,) * levels)]
        level = min(range(levels), key=lambda i: (
            price[i] + failure_cost * (1 - min(1.0, estimates[i][0] + lean * estimates[i][1]))))
        if not risky and self._random.random() < self.explore:
            # Try a neighbour, so that a wrong belief about it can be corrected.
            other = level - 1 if level and means[level - 1] >= max(means) - 0.25 else level + 1
            if 0 <= other < levels:
                return Choice(other, means, explored=True)
        return Choice(level, means)


class Memory:
    """The examples on disk. Holds no prompt text, but an embedding hints at the topic, so keep it private."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # A short wait: saving happens while the user's request does.
        self._db = sqlite3.connect(self.path, timeout=0.5, check_same_thread=False)
        self.path.chmod(0o600)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, at REAL, model TEXT, family TEXT, size TEXT,"
            " risky INTEGER, vector BLOB, success REAL, weight REAL, signal TEXT, chances TEXT, explored INTEGER, dollars REAL, seconds REAL)"
        )
        self._db.commit()
        try:
            self._db.execute("PRAGMA journal_mode=WAL")  # several `ccr` sessions share this file
        except sqlite3.OperationalError:
            pass  # busy, or a disk that cannot do it: works without

    def save(self, task: dict) -> None:
        row = {**task, "at": time.time(), "vector": array.array("f", task["vector"]).tobytes(),
               "chances": json.dumps(task.get("chances")),
               "dollars": task.get("dollars"), "seconds": task.get("seconds")}
        with self._db:  # undoes a failed save, which would otherwise keep the file locked
            self._db.execute(
                "INSERT OR REPLACE INTO tasks VALUES (:id, :at, :model, :family, :size, :risky, :vector, :success,"
                " :weight, :signal, :chances, :explored, :dollars, :seconds)", row)

    def load(self, families: list[str]) -> list[tuple[str, Example]]:
        rows = self._db.execute(
            "SELECT id, vector, size, family, success, weight, dollars, seconds FROM tasks ORDER BY at DESC LIMIT ?", (MAX_EXAMPLES,)
        ).fetchall()
        out = []
        for key, blob, size, family, success, weight, dollars, seconds in reversed(rows):
            if family in families:
                vector = array.array("f")
                vector.frombytes(blob)
                out.append((key, Example(tuple(vector), size, families.index(family), success, weight, dollars, seconds)))
        return out

    def summary(self) -> list[tuple]:
        return self._db.execute(
            "SELECT size, family, count(*), sum(success * weight) / sum(weight), avg(dollars), avg(seconds) FROM tasks GROUP BY size, family"
            " ORDER BY size, family").fetchall()
