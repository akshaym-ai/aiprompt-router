"""Run one coding session through the router, always Opus and always Sonnet.

Uses your Claude login or key, so it costs real usage.

    python benchmarks/session.py [repeats] [output dir] [modes]
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
PROMPTS = [
    "what does inventory.py do? one sentence",
    "rename the method calc to total_value everywhere",
    "add a low_stock(threshold) method to Warehouse that returns the names of items with quantity below "
    "the threshold, lowest quantity first, with unit tests",
    "reserve() sometimes oversells when many threads call it, and transfer() can hang forever when two "
    "warehouses transfer to each other. find both root causes and fix them",
    "yes, run the tests to confirm",
    "which python version is this running on?",
]
MODES = {"router": [], "opus": ["--model", "claude-opus-5-6"], "sonnet": ["--model", "claude-sonnet-5-6"]}


def run(mode: str, n: int, out: Path) -> dict:
    work = out / f"{mode}-{n}"
    shutil.copytree(HERE / "project", work / "project")
    config, log = work / "router.toml", work / "log.jsonl"
    config.write_text(f'[logging]\ndecisions_path = "{log}"\n')
    # Drop variables that mark a nested Claude Code session.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_EFFORT"))}
    env["CLAUDE_ROUTER_CONFIG"] = str(config)
    process = subprocess.Popen(
        [str(Path(sys.executable).parent / "ccr"), "-p", "--verbose",
         "--input-format", "stream-json", "--output-format", "stream-json",
         "--effort", "medium", "--strict-mcp-config", "--permission-mode", "acceptEdits",
         "--allowedTools", "Read,Edit,Write,Grep,Glob,Bash(python3:*)",
         # Unique text so runs do not share a prompt cache with each other.
         "--append-system-prompt", f"Benchmark run {uuid.uuid4()}", *MODES[mode]],
        cwd=work / "project", env=env, text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    killer = threading.Timer(500, process.kill)
    killer.start()
    started, done = time.time(), 0
    for prompt in PROMPTS:
        message = {"type": "user", "message": {"role": "user", "content": prompt}}
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()
        for line in process.stdout:
            if json.loads(line).get("type") == "result":
                done += 1
                break
    seconds = time.time() - started
    process.stdin.close()
    process.wait(30)
    killer.cancel()
    check = subprocess.run(
        [sys.executable, str(HERE / "check.py"), str(work / "project")], capture_output=True, text=True, timeout=120
    ).stdout.strip().splitlines()
    rows = [r for r in map(json.loads, log.read_text().splitlines()) if r["path"] != "models"]

    def tokens(key: str) -> int:
        return sum((r.get("usage") or {}).get(key) or 0 for r in rows)

    models: dict[str, int] = {}
    for r in rows:
        models[r["model"]] = models.get(r["model"], 0) + 1
    read, written, fresh = (
        tokens("cache_read_input_tokens"), tokens("cache_creation_input_tokens"), tokens("input_tokens"))
    return {
        "mode": mode, "run": n, "prompts_done": done, "checks": check[-1] if check else "none",
        "failed": [c for c in check if c.startswith("FAIL")],
        "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 4), "seconds": round(seconds, 1),
        "requests": len(rows), "errors": sum(r["status"] != 200 for r in rows), "models": models,
        "cache_hit": round(read / max(1, read + written + fresh), 3), "output_tokens": tokens("output_tokens"),
        "routing_ms": sum(r.get("routing_ms") or 0 for r in rows),
        "switches": sum(bool(r.get("switched_from")) for r in rows),
        "first_request_cache_read": (rows[0].get("usage") or {}).get("cache_read_input_tokens"),
    }


if __name__ == "__main__":
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else list(MODES)
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    out = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp())
    jobs = [(mode, n) for n in range(repeats) for mode in only]
    with ThreadPoolExecutor(6) as pool:
        for result in pool.map(lambda job: run(*job, out), jobs):
            print(json.dumps(result), flush=True)
