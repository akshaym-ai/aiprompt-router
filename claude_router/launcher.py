"""`claude-router claude`: run Claude Code through a private router."""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import uvicorn

from .config import AUTO_MODEL, Config
from .policy import SIZED
from .proxy import create_app
from .setup import ollama_problem


def child_env(cfg: Config, base_url: str, environ: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Return (full environment, just the variables we add) for Claude Code."""
    env = dict(environ)
    added = {
        "ANTHROPIC_BASE_URL": base_url,
        "CLAUDE_CODE_GATEWAY_HINT_HEADERS": "1",
        "ANTHROPIC_CUSTOM_MODEL_OPTION": AUTO_MODEL,
        "ANTHROPIC_CUSTOM_MODEL_OPTION_NAME": "Router (auto)",
        "ANTHROPIC_CUSTOM_MODEL_OPTION_DESCRIPTION": "Picks a Claude model per prompt",
    }
    if cfg.auth_mode == "subscription":
        env.pop("ANTHROPIC_API_KEY", None)
        env.pop("ANTHROPIC_AUTH_TOKEN", None)
    elif cfg.auth_mode == "api_key":
        key = env.get(cfg.api_key_env)
        if not key:
            raise ValueError(f'auth mode is "api_key" but ${cfg.api_key_env} is not set')
        env.pop("ANTHROPIC_AUTH_TOKEN", None)
        env["ANTHROPIC_API_KEY"] = key
    env.update(added)
    return env, added


def has_chosen_effort(environ: dict[str, str]) -> bool:
    if environ.get("CLAUDE_CODE_EFFORT_LEVEL"):
        return True
    home = Path(environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser()
    try:
        return bool(json.loads((home / "settings.json").read_text()).get("effortLevel"))
    except (OSError, ValueError, AttributeError):
        return False


def hooks(cfg: Config, base_url: str) -> dict:
    """Lets the router add a planning step and a final review to complex tasks."""
    if cfg.strategy not in SIZED:
        return {}
    wait = int(cfg.ollama_timeout_s) + 5
    command = f"curl -s -m {wait} --noproxy '*' --data-binary @- {base_url}/claude-router/hook || true"
    entry = [{"hooks": [{"type": "command", "command": command, "timeout": wait + 5}]}]
    return {"UserPromptSubmit": entry, "Stop": entry}


def claude_args(
    user_args: list[str], added_env: dict[str, str], effort_chosen: bool = True, hooks: dict | None = None
) -> list[str]:
    def given(*flags: str) -> bool:
        return any(a == f or a.startswith(f + "=") for a in user_args for f in flags)

    args = []
    if not given("--model"):
        args += ["--model", AUTO_MODEL]
        if not effort_chosen and not given("--effort"):
            # Claude Code does not know our model name and would ask for "high".
            # Current Haiku, Sonnet and Opus all default to "medium".
            args += ["--effort", "medium"]
    if not given("--settings"):
        # A base URL in the user's settings file would beat our environment.
        args += ["--settings", json.dumps({"env": added_env, **({"hooks": hooks} if hooks else {})})]
    return args + user_args


def run_claude(cfg: Config, user_args: list[str]) -> int:
    binary = shutil.which("claude")
    if not binary:
        print("Claude Code is not installed: https://code.claude.com/docs/en/setup", file=sys.stderr)
        return 127
    problem = ollama_problem(cfg)
    if problem:
        default = cfg.resolve(cfg.default_model)
        print(f"claude-router: {problem}\nWithout it, prompts may all go to {default}.", file=sys.stderr)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    base_url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    env, added = child_env(cfg, base_url, dict(os.environ))

    server = uvicorn.Server(uvicorn.Config(create_app(cfg), log_level="critical", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            print("claude-router: the proxy failed to start", file=sys.stderr)
            return 1
        time.sleep(0.02)

    # Ctrl-C belongs to Claude Code; the router must outlive it.
    previous = signal.signal(signal.SIGINT, lambda *_: None)
    try:
        code = subprocess.call(
            [binary, *claude_args(user_args, added, has_chosen_effort(env), hooks(cfg, base_url))], env=env
        )
    finally:
        signal.signal(signal.SIGINT, previous)
        server.should_exit = True
        thread.join(timeout=5)
    return code if code >= 0 else 128 - code
