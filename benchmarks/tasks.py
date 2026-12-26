"""Run graded coding tasks on Haiku, Sonnet, Opus and the router.

Uses your Claude login or key, so it costs real usage. Finished runs are kept
in the results file, so an interrupted benchmark continues where it stopped.

    python benchmarks/tasks.py results.jsonl [--repeats 1] [--tasks 09,12] [--modes router]
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
TASKS = sorted(p.name for p in (HERE / "tasks").iterdir() if p.is_dir())
MODES = {
    "haiku": ["--model", "claude-haiku-5-5"],
    "sonnet": ["--model", "claude-sonnet-5-6"],
    "opus": ["--model", "claude-opus-5-6"],
    "router": [],
    "router_score": [],
}
MODE_ENV = {"router": {"CLAUDE_ROUTER_STRATEGY": "start_cheap"}, "router_score": {"CLAUDE_ROUTER_STRATEGY": "score"}}
TIME_LIMIT_S = 12 * 60
_one_check_at_a_time = threading.Lock()  # some checks measure speed


def stop_leftovers(work: Path) -> int:
    """Kill anything still running from this run's folder.

    Claude Code starts background commands in their own process group, so killing
    the main group misses them. Left alone, they use a full CPU core each.
    """
    listing = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn"], capture_output=True, text=True).stdout
    pid, stopped = 0, 0
    for line in listing.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("n") and f"/{work.name}/" in line + "/" and pid != os.getpid():
            try:
                os.kill(pid, signal.SIGKILL)
                stopped += 1
            except ProcessLookupError:
                pass
    return stopped


def run(task: str, mode: str, n: int) -> dict:
    source = HERE / "tasks" / task
    work = Path(tempfile.mkdtemp(prefix="bench-"))  # away from the repo and its answers
    project, config, log = work / "project", work / "router.toml", work / "log.jsonl"
    shutil.copytree(source / "start", project) if (source / "start").exists() else project.mkdir()
    config.write_text(f'[logging]\ndecisions_path = "{log}"\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_EFFORT"))}
    env["CLAUDE_ROUTER_CONFIG"] = str(config)
    env.update(MODE_ENV.get(mode, {}))
    started = time.time()
    with (work / "transcript.jsonl").open("w") as out:
        process = subprocess.Popen(
            [str(Path(sys.executable).parent / "ccr"), "-p", (source / "prompt.txt").read_text().strip(),
             "--output-format", "stream-json", "--verbose", "--effort", "medium", "--strict-mcp-config",
             "--permission-mode", "acceptEdits", "--allowedTools", "Read,Edit,Write,Grep,Glob,Bash(python3:*)",
             # Unique text so runs do not share a prompt cache with each other.
             "--append-system-prompt", f"Benchmark run {uuid.uuid4()}", *MODES[mode]],
            cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            process.wait(TIME_LIMIT_S)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
        try:
            os.killpg(process.pid, signal.SIGKILL)  # also stops anything it left running
        except ProcessLookupError:
            pass
        process.wait()
    leftovers = stop_leftovers(work)
    seconds = time.time() - started

    transcript = (work / "transcript.jsonl").read_text()
    events = []
    for line in transcript.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    with _one_check_at_a_time:
        try:
            check = subprocess.run(
                [sys.executable, "-I", str(source / "check.py"), str(project)],
                capture_output=True, text=True, timeout=300,
            ).stdout.strip().splitlines()
        except subprocess.TimeoutExpired:
            check = ["FAIL check timed out", "0"]
    rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    rows = [r for r in rows if r["path"] != "models"]
    moves = [r["reason"] for r in rows if r.get("switched_from")]
    main = [r for r in rows if r.get("class") == "main"]
    models: dict[str, int] = {}
    for r in rows:
        if r["status"] == 200:
            models[r["model"]] = models.get(r["model"], 0) + 1
    usage = [r.get("usage") or {} for r in rows]
    return {
        "task": task, "mode": mode, "run": n,
        "solved": bool(check) and not any(c.startswith("FAIL") for c in check) and check[-1] != "0",
        "check": check, "timed_out": timed_out, "leftovers_stopped": leftovers,
        "api_error": str(final.get("result"))[:200] if final.get("is_error") else None,
        "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 4), "seconds": round(seconds, 1),
        "requests": len(rows), "failed_requests": sum(r["status"] != 200 for r in rows), "models": models,
        "output_tokens": sum(u.get("output_tokens") or 0 for u in usage),
        "complexity": next((r["classifier"]["complexity"] for r in main if r.get("classifier")), None),
        "moves": moves, "saw_answers": "benchmarks/tasks" in transcript, "work": work.name,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("results", type=Path)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--tasks", default="", help="comma-separated task numbers; default all")
    p.add_argument("--modes", default=",".join(MODES))
    p.add_argument("--parallel", type=int, default=3)
    args = p.parse_args()
    wanted = tuple(filter(None, args.tasks.split(",")))
    seen = set()
    if args.results.exists():
        for r in map(json.loads, args.results.read_text().splitlines()):
            seen.add((r["task"], r["mode"], r["run"]))
    jobs = [
        (task, mode, n) for n in range(args.repeats) for task in TASKS for mode in args.modes.split(",")
        if (not wanted or task.startswith(wanted)) and (task, mode, n) not in seen
    ]
    write = threading.Lock()

    def job(spec: tuple) -> None:
        result = run(*spec)
        with write, args.results.open("a") as f:
            f.write(json.dumps(result) + "\n")
            print(f"{result['task']:24} {result['mode']:7} {'solved' if result['solved'] else 'FAILED':7}"
                  f" ${result['cost_usd']:.3f} {result['seconds']:.0f}s {result['api_error'] or ''}", flush=True)

    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(job, jobs))


if __name__ == "__main__":
    main()
