"""Check that real sessions climb from Haiku to Opus. Uses your Claude login or key.

    python benchmarks/move_up.py

The complaints and failing commands are staged. This tests the switching, not
whether the stronger model gives a better answer.
"""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CART = "def total(prices, discount):\n    return sum(prices) - discount\n"
# Fails eight times, then works.
SYNC = '''from pathlib import Path
import sys
f = Path("tries.txt")
n = int(f.read_text()) + 1 if f.exists() else 1
f.write_text(str(n))
if n < 9:
    sys.exit("error: server busy, try again")
print("synced")
'''
SCENARIOS = {
    "complaints": [
        "discount in cart.py should be a percentage, fix it",
        "still broken, the total is wrong",
        "no, that's still not right",
        "yes go ahead",
        "what does cart.py do? one sentence",
    ],
    "failing commands": [
        "run python3 sync.py until it prints synced. the server is flaky so it can take around ten tries. "
        "one plain call at a time, no loops, and don't edit or read any files",
    ],
    "risky start": [
        "write hash_password(password) in auth.py, standard library only",
        "that's wrong, it has to use scrypt with a random salt",
    ],
}


def run(name: str) -> tuple[str, list[dict], list[str]]:
    work = Path(tempfile.mkdtemp(prefix="moveup-"))
    project = work / "project"
    project.mkdir()
    (project / "cart.py").write_text(CART)
    (project / "sync.py").write_text(SYNC)
    config, log = work / "router.toml", work / "log.jsonl"
    config.write_text(f'[logging]\ndecisions_path = "{log}"\nlearning_path = "{work / "learning.db"}"\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_EFFORT"))}
    env["CLAUDE_ROUTER_CONFIG"] = str(config)
    process = subprocess.Popen(
        [str(Path(sys.executable).parent / "ccr"), "-p", "--verbose",
         "--input-format", "stream-json", "--output-format", "stream-json",
         "--effort", "medium", "--strict-mcp-config", "--permission-mode", "acceptEdits",
         "--allowedTools", "Read,Edit,Write,Grep,Glob,Bash(python3:*)",
         "--append-system-prompt", f"Benchmark run {uuid.uuid4()}"],
        cwd=project, env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    killer = threading.Timer(240, process.kill)
    killer.start()
    replies = []
    for prompt in SCENARIOS[name]:
        process.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            event = json.loads(line)
            if event.get("type") == "result":
                replies.append(str(event.get("result"))[:200].replace("\n", " "))
                break
    process.stdin.close()
    process.wait(30)
    killer.cancel()
    if (work / "learning.db").exists():
        replies += [f"learned: {row}" for row in sqlite3.connect(work / "learning.db").execute(
            "SELECT family, size, success, signal, round(dollars, 3), round(seconds) FROM tasks")]
    return name, [json.loads(line) for line in log.read_text().splitlines()], replies


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for name, rows, replies in pool.map(run, SCENARIOS):
            print(f"\n== {name}: ${sum(r.get('cost_usd') or 0 for r in rows):.3f}, "
                  f"{sum(r['status'] != 200 for r in rows)} failed requests")
            previous = None
            for r in rows:
                if r["path"] == "models":
                    continue
                step = (r["model"], r["reason"])
                if step != previous:
                    print(f"  {r['model']:20} {r['reason']}")
                previous = step
            for reply in replies:
                print(f"  > {reply}")
