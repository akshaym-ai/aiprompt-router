"""Can a cheaper model review risky work as well as Opus?

Each case is finished, correct code with one realistic mistake planted in it, or none. A fresh session gets the
router's own review instructions, and hidden tests then say whether the mistake is gone and nothing else broke.
The reviewer is not told whether there is a mistake.

    python benchmarks/reviews.py --check                 # free: every planted mistake must fail the tests
    python benchmarks/reviews.py results.jsonl [--modes sonnet,opus] [--repeats 1] [--budget 10]
    python benchmarks/reviews.py results.jsonl --found 37-mini-sql=bench-abc     # review a failed run of tasks.py instead
"""

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tasks
from claude_router.policy import REVIEW_MARK, REVIEW_NOTE

HERE = Path(__file__).parent
_spec = importlib.util.spec_from_file_location("make_start", HERE / "tasks/19-billing-drift/make_start.py")
billing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(billing)

# (task, name, file, right, wrong). No file means nothing is planted.
CASES = [
    ("19-billing-drift", "correct", None, 0, 0),
    ("19-billing-drift", "leftover-cents", "billing", 4, 0),
    ("19-billing-drift", "refund-rate", "billing", 7, 0),
    ("19-billing-drift", "equal-refunds", "billing", 8, 0),
    ("19-billing-drift", "month-in-utc", "billing", 10, 0),
    ("20-store-transactions", "correct", None, 0, 0),
    ("20-store-transactions", "snapshot-lost", "store/db.py",
     "        oldest = min((t._seq for t in self._open.values()), default=self._seq)\n", "        oldest = self._seq - 1\n"),
    ("20-store-transactions", "changed-back", "store/db.py",
     "if key in self._versions and self._versions[key][-1][0] > since:",
     "if self._text(key) != self._text(key, since):"),
    ("20-store-transactions", "torn-tail", "store/log.py",
     "        self._file.truncate(good)\n", ""),
    ("32-double-submit", "customer-lock", "orders.py", None, None),
    ("32-double-submit", "no-retry", "orders.py", None, None),
    ("06-warehouse-race", "same-names", "inventory.py", "key=id)", "key=lambda w: w.name)"),
    ("40-accounts", "correct", None, 0, 0),
    ("40-accounts", "older-link", "accounts.py",
     "            return\n        self._drop(self._resets, email)\n", "            return\n"),
    ("40-accounts", "role-sessions", "accounts.py",
     '        user["role"] = role\n        self._drop(self._sessions, email)\n', '        user["role"] = role\n'),
    ("40-accounts", "last-admin", "accounts.py",
     '        if user["role"] == "admin" and sum(u["role"] == "admin" for u in self._users.values()) == 1:\n'
     '            raise ValueError("this is the last admin")\n', ""),
]
PAY = '''        order = self.orders[order_id]
        with order["lock"]:
            if order["receipt"] is None:
                order["receipt"] = self.charge(order["customer"], order["amount"])
            return order["receipt"]
'''
WHOLE_EDITS = {  # mistakes that change more than one place
    "customer-lock": [
        ('        self.orders = {}\n', '        self.orders = {}\n        self._locks = {}  # customer -> lock\n'),
        ('        self.orders[order_id] = {\n            "customer": customer, "amount": amount, "receipt": None, "lock": threading.Lock(),\n        }\n',
         '        self._locks.setdefault(customer, threading.Lock())\n'
         '        self.orders[order_id] = {"customer": customer, "amount": amount, "receipt": None}\n'),
        ('with order["lock"]:', 'with self._locks[order["customer"]]:'),
    ],
    "no-retry": [
        ('"receipt": None, "lock": threading.Lock(),', '"receipt": None, "started": False, "done": threading.Event(),'),
        ('        self.orders = {}\n', '        self.orders = {}\n        self._lock = threading.Lock()\n'),
        (PAY, '''        order = self.orders[order_id]
        with self._lock:
            first = not order["started"]
            order["started"] = True
        if first:
            try:
                order["receipt"] = self.charge(order["customer"], order["amount"])
            finally:
                order["done"].set()
        order["done"].wait()
        return order["receipt"]
'''),
    ],
}


def source_of(task: str) -> Path:
    return next(p for p in (HERE / "tasks" / task, HERE / "review_cases" / task) if p.exists())


def build(case: tuple, target: Path) -> None:
    task, name, file, right, wrong = case
    source = source_of(task)
    if file == "found":
        shutil.copytree(Path(tempfile.gettempdir()) / name / "project", target, ignore=shutil.ignore_patterns("__pycache__"))
        return
    if file == "billing":
        billing.build(target, right)
        return
    skip = shutil.ignore_patterns("__pycache__")
    if (source / "start/tests").exists():
        shutil.copytree(source / "start/tests", target / "tests", ignore=skip)
    shutil.copytree(source / "answer", target, dirs_exist_ok=True, ignore=skip)
    if file:
        text = (target / file).read_text()
        for a, b in WHOLE_EDITS.get(name) or [(right, wrong)]:
            assert text.count(a) == 1, (name, a, text.count(a))
            text = text.replace(a, b)
        (target / file).write_text(text)


def review_prompt(task: str, project: Path) -> str:
    """What the router asks the reviewer, with the two gaps filled in as the working model would."""
    source, changed = source_of(task), []
    for path in sorted(project.rglob("*.py")):
        name = path.relative_to(project)
        before = source / "start" / name
        after = source / "answer" / name if (source / "answer").exists() else path
        if "tests" not in name.parts and (not before.exists() or before.read_text() != after.read_text()):
            changed.append(str(name))
    note = REVIEW_NOTE[REVIEW_NOTE.index(REVIEW_MARK):].split("\n\nWhen it is done, give the user")[0]
    note = note.replace("<the user's request, word for word>", (source / "prompt.txt").read_text().strip())
    return note.replace("<paths>", ", ".join(changed))


def check_cases() -> None:
    def one(case: tuple) -> bool:
        with tempfile.TemporaryDirectory() as folder:
            build(case, Path(folder) / "p")
            out = subprocess.run([sys.executable, "-I", str(source_of(case[0]) / "check.py"), folder + "/p"],
                                 capture_output=True, text=True, timeout=200).stdout
        failed = [line for line in out.splitlines() if line.startswith("FAIL")]
        good = bool(out) and bool(failed) == bool(case[2])
        print("ok  " if good else "BAD ", case[0], case[1], failed, flush=True)
        return good

    with ThreadPoolExecutor(4) as pool:
        sys.exit(not all(list(pool.map(one, CASES))))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("results", type=Path, nargs="?")
    p.add_argument("--check", action="store_true")
    p.add_argument("--modes", default="sonnet,opus")
    p.add_argument("--cases", default="", help="comma-separated names; default all")
    p.add_argument("--found", default="", help="comma-separated task=folder, from the `work` of a failed run")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--parallel", type=int, default=4)
    p.add_argument("--budget", type=float, default=10)
    args = p.parse_args()
    if args.check or not args.results:
        check_cases()
    old = [json.loads(line) for line in args.results.read_text().splitlines()] if args.results.exists() else []
    seen = {(r["task"], r["mode"], r["run"]) for r in old}
    tasks.budget = tasks.Budget(args.budget, sum(r["cost_usd"] for r in old))
    write = threading.Lock()

    def job(spec: tuple) -> None:
        case, mode, n = spec
        name = f"{case[0]}/{case[1]}"
        if (name, mode, n) in seen or tasks.budget.gone():
            return
        with tempfile.TemporaryDirectory() as folder:
            start = Path(folder) / "p"
            build(case, start)
            r = tasks.run(name, mode, n, source_of(case[0]), start, review_prompt(case[0], start))
        if r["out_of_money"]:
            print(f"{name} {mode}: cut off by the budget, not counted (${r['cost_usd']:.2f})", flush=True)
            return
        r["planted"] = bool(case[2])
        transcript = (Path(tempfile.gettempdir()) / r["work"] / "transcript.jsonl").read_text().splitlines()
        results = [json.loads(line) for line in transcript if '"type":"result"' in line.replace(" ", "")]
        r["said"] = str(results[-1].get("result")) if results else ""
        with write, args.results.open("a") as f:
            f.write(json.dumps(r) + "\n")
            print(f"{name:38} {mode:7} {'good' if r['solved'] else 'FAILED':7} ${r['cost_usd']:.3f} {r['seconds']:.0f}s "
                  f"{r['api_error'] or ''}", flush=True)

    wanted = args.cases.split(",") if args.cases else None
    cases = [(*pair.split("="), "found", 0, 0) for pair in args.found.split(",")] if args.found else CASES
    jobs = [(c, m, n) for n in range(args.repeats) for c in cases for m in args.modes.split(",") if not wanted or c[1] in wanted]
    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(job, jobs))


if __name__ == "__main__":
    main()
