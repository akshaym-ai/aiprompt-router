"""Does the learning router learn? Free: no Claude calls.

    python benchmarks/learning.py            # simulated worlds
    python benchmarks/learning.py --real     # replays our recorded task results (needs Ollama)

Simulated: tasks come in kinds, and each kind has a hidden success rate per
model that the router never sees. It sees only what a real one would: noisy
signals, with most quiet failures missed. Costs are per task, relative to ours.
"""

import json
import math
import multiprocessing
import random
import sys
from multiprocessing import Pool
from pathlib import Path

from claude_router.learner import FAILURE_SCALE, USAGE, Example, Learner, normalise

KINDS, TASKS = 24, 3000
QUIET = 0.5  # share of failures that nobody notices
FALSE_ALARM = 0.03
# How often the judge calls work of each size small, normal or complex. From Gemma 4 E4B's
# answers on our 108 labelled prompts, with a little added where it made no mistakes.
JUDGE = {"small": (0.97, 0.03, 0.0), "normal": (0.10, 0.80, 0.10), "complex": (0.01, 0.09, 0.90)}
FAILURE, MINUTE = 5.0, 0.10  # dollars for a wrong answer, and for a minute of waiting
AUDIT_COST = 0.35  # an Opus review, from our billing run
AUDIT_RIGHT = 0.9  # assumed
SILENCE = 0.8  # weight of "nobody complained"


# How alike requests look. Real embeddings of our 108 labelled prompts score 0.54 against each other
# on average. "blurry" copies that, with 0.72 within a kind of work (assumed). "clear" is the easy case.
LOOKS = {"clear": (0.0, 0.45), "blurry": (1.73, 1.25)}  # (what all requests share, noise)


def world(name: str, rng: random.Random) -> list[dict]:
    kinds = []
    for i in range(KINDS):
        size = ("small", "normal", "complex")[i % 3]
        base = {"small": (0.96, 0.99, 0.99), "normal": (0.88, 0.97, 0.98), "complex": (0.65, 0.95, 0.96)}[size]
        rates = list(base)
        if name == "haiku is strong":  # what our own benchmark looks like
            rates = list({"small": (0.99, 0.99, 0.99), "normal": (0.97, 0.98, 0.99), "complex": (0.91, 0.98, 0.99)}[size])
        elif name != "sonnet is enough" and i % 4 == 2:
            rates = [0.2, 0.55, 0.93]  # needs the strongest, and nothing in the wording says so
        if i % 5 == 1:
            rates[0] = rates[1]  # Haiku is fine here
        kinds.append({"center": [rng.gauss(0, 1) for _ in range(32)], "size": size, "rates": rates,
                      # Kinds of work differ in length, so our averages are only a starting point.
                      "use": [(d * f, s * f * rng.uniform(0.7, 1.4)) for f in [math.exp(rng.gauss(0, 0.5))] for d, s in USAGE[size][:3]]})
    return kinds


def play(args: tuple) -> tuple:
    name, policy, seed, options = *args[:3], dict(args[3])
    rng = random.Random(seed)
    kinds = world(name, rng)
    audit = options.pop("audit", 0.0)
    shared, noise = LOOKS[options.pop("looks", "blurry")]
    other = random.Random(-1 - seed)
    common = [other.gauss(0, shared) for _ in range(32)]
    learner = Learner(seed=seed, **options)
    wait = loss = 0.0
    share = [0, 0, 0]
    solved, cost, late_solved, late_cost, late = 0, 0.0, 0, 0.0, 0
    for n in range(TASKS):
        kind = rng.choice(kinds)
        if name == "sonnet gets worse" and n == TASKS // 2:
            for k in kinds[::3]:
                k["rates"] = [min(k["rates"][0], 0.5), 0.6, k["rates"][2]]
        rates = kind["rates"]
        size = rng.choices(("small", "normal", "complex"), JUDGE[kind["size"]])[0]
        vector = normalise([c + a + rng.gauss(0, noise) for c, a in zip(kind["center"], common)])
        if policy == "learned":
            level = learner.choose(vector, size, 3).level
        elif policy == "fixed rule":
            level = {"small": 0, "normal": 1, "complex": 1}[size]
        elif policy == "perfect":
            level = min(range(3), key=lambda i: (
                kind["use"][i][0] + MINUTE * kind["use"][i][1] / 60 + FAILURE * FAILURE_SCALE[kind["size"]] * (1 - rates[i])))
        else:
            level = {"always haiku": 0, "always sonnet": 1, "always opus": 2}[policy]
        ok = rng.random() < rates[level]
        price, seconds = (x * math.exp(rng.gauss(0, 0.4)) for x in kind["use"][level])
        solved, cost, wait = solved + ok, cost + price, wait + seconds
        total = price + MINUTE * seconds / 60 + (0 if ok else FAILURE * FAILURE_SCALE[kind["size"]])
        loss, share[level] = loss + total, share[level] + 1
        if n >= TASKS * 2 // 3:
            late, late_solved, late_cost = late + 1, late_solved + ok, late_cost + price
        if policy == "learned":
            if rng.random() < audit:  # a strong model checks the finished work
                cost, late_cost = cost + AUDIT_COST, late_cost + AUDIT_COST * (n >= TASKS * 2 // 3)
                right = rng.random() < AUDIT_RIGHT
                learner.add(Example(vector, size, level, float(ok == right), 2.0, price, seconds))
                continue
            noticed = rng.random() > QUIET if not ok else rng.random() < FALSE_ALARM
            learner.add(Example(vector, size, level, 0.0 if noticed else 1.0, 1.0 if noticed else SILENCE,
                                price, seconds))
    return name, policy, solved / TASKS, cost / TASKS, wait / TASKS, loss / TASKS, *(x / TASKS for x in share), late_solved / late, late_cost / late


def simulate(quiet: float) -> None:
    global QUIET
    QUIET = quiet
    print(f"\n#### {quiet:.0%} of mistakes go unnoticed")
    worlds = ["haiku is strong", "sonnet is enough", "some work needs opus", "sonnet gets worse"]
    policies = ["always haiku", "always sonnet", "always opus", "fixed rule", "learned", "perfect"]
    # Settings were chosen on seeds 0 to 2. These worlds are new.
    jobs = [(w, p, s, {}) for w in worlds for p in policies for s in range(600, 606)]
    with Pool(8) as pool:
        rows = pool.map(play, jobs, chunksize=1)
    for w in worlds:
        print(f"\n== {w}\n{'':15}{'solved':>8}{'cost':>8}{'time':>8}{'total':>8}  haiku/sonnet/opus   last third:{'solved':>8}{'cost':>8}")
        for p in policies:
            got = [r[2:] for r in rows if r[:2] == (w, p)]
            a, b, t, loss, h, s, o, c, d = (sum(x) / len(got) for x in zip(*got))
            print(f"{p:15}{a:8.1%}{b:8.3f}{t:6.0f} s{loss:8.3f}  {h:4.0%}/{s:4.0%}/{o:4.0%}            {c:8.1%}{d:8.3f}")


def real() -> None:
    """Leave one task out: learn from the others, then pick for it. Scored with the recorded runs."""
    import httpx

    here = Path(__file__).parent
    runs = {}
    for name in ("tasks-2026-12-26", "fresh-2026-12-26", "long-2026-12-27", "suites-2026-12-27", "everyday-2026-12-27"):
        for line in (here / f"results/{name}.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r["mode"] in ("haiku", "sonnet", "opus"):
                runs[r["task"], ("haiku", "sonnet", "opus").index(r["mode"])] = r
    tasks = sorted({t for t, _ in runs})
    tasks = [t for t in tasks if all((t, i) in runs for i in range(3))]
    prompts = [(here / "tasks" / t / "prompt.txt").read_text() for t in tasks]
    with httpx.Client(base_url="http://127.0.0.1:11434", timeout=60) as http:
        vectors = [normalise(v) for v in
                   http.post("/api/embed", json={"model": "embeddinggemma", "input": ["task: classification | query: " + p for p in prompts]}).json()["embeddings"]]
        from judges import chat_judge
        judge = chat_judge(http, "gemma4:e4b")
        sizes = [judge(p)["size"] for p in prompts]
    solved, cost, wait = 0, 0.0, 0.0
    for i, task in enumerate(tasks):
        learner = Learner(explore=0)
        for j, other in enumerate(tasks):
            if j != i:
                for level in range(3):
                    learner.add(Example(vectors[j], sizes[j], level, float(runs[other, level]["solved"]), 1.0,
                                        runs[other, level]["cost_usd"], runs[other, level]["seconds"]))
        choice = learner.choose(vectors[i], sizes[i], 3)
        r = runs[task, choice.level]
        solved, cost, wait = solved + r["solved"], cost + r["cost_usd"], wait + r["seconds"]
        print(f"{task:24}{sizes[i]:9}{('haiku', 'sonnet', 'opus')[choice.level]:8}{'solved' if r['solved'] else 'FAILED':8}"
              f"${r['cost_usd']:.3f}  chances " + " ".join(f"{c:.2f}" for c in choice.chances))
    print(f"\nlearned: {solved}/{len(tasks)} ${cost:.2f} {wait / 60:.0f} min")
    for level, name in enumerate(("haiku", "sonnet", "opus")):
        print(f"always {name}: {sum(runs[t, level]['solved'] for t in tasks)}/{len(tasks)}"
              f" ${math.fsum(runs[t, level]['cost_usd'] for t in tasks):.2f}"
              f" {sum(runs[t, level]['seconds'] for t in tasks) / 60:.0f} min")


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")  # workers inherit QUIET
    if "--real" in sys.argv:
        real()
    else:
        for share in (0.5, 0.2):
            simulate(share)
