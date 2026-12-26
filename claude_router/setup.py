"""`claude-router setup` / `doctor`: check the machine and fetch what's missing."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import replace

import httpx

from .config import EXAMPLE_TOML, HOME_CONFIG, Config


LIGHT_JUDGE = "qwen3:4b"  # needs 3 GB of memory instead of 10, but notices less risky work
ENOUGH_MEMORY_GB = 32


def memory_gb() -> float | None:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (AttributeError, ValueError, OSError):  # Windows
        return None


def installed_models(cfg: Config) -> list[str] | None:
    """Names of pulled Ollama models, or None when Ollama is not answering."""
    try:
        r = httpx.get(f"{cfg.ollama_base_url}/api/tags", timeout=3)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def missing_models(cfg: Config, installed: list[str]) -> list[str]:
    needed = [cfg.ollama_model] + ([cfg.embed_model] if cfg.strategy == "learned" else [])
    return [m for m in needed if (m if ":" in m else m + ":latest") not in installed]


def ollama_problem(cfg: Config) -> str | None:
    models = installed_models(cfg)
    if models is None:
        if not shutil.which("ollama"):
            return "Ollama is not installed. Get it from https://ollama.com/download, then run `claude-router setup`."
        return f"Ollama is not running at {cfg.ollama_base_url}. Open the Ollama app or run `ollama serve`."
    for name in missing_models(cfg, models):
        return f"The local model {name} is not downloaded. Run `claude-router setup`."
    return None


def run_setup(cfg: Config, *, check_only: bool, assume_yes: bool, light: bool = False, has_config: bool = False) -> int:
    ok = True

    if light and has_config:
        print(f'You already have a config: {Config.find() or "the file you named"}\n'
              f'Set model = "{LIGHT_JUDGE}" under [ollama] there, then run `claude-router setup`.')
        return 1
    if not has_config and not check_only and cfg.ollama_model == Config.ollama_model:
        memory = memory_gb()
        if light or (memory and memory < ENOUGH_MEMORY_GB):
            cfg = replace(cfg, ollama_model=LIGHT_JUDGE)
            why = "" if light else f"This machine has {memory:.0f} GB of memory. "
            print(f"{why}Using the smaller judge, {LIGHT_JUDGE}. It notices less risky work than {Config.ollama_model}.")

    def report(good: bool, text: str) -> None:
        nonlocal ok
        ok = ok and good
        print(("ok    " if good else "MISSING  ") + text)

    claude = shutil.which("claude")
    report(bool(claude), "Claude Code" if claude else "Claude Code: https://code.claude.com/docs/en/setup")

    models = installed_models(cfg)
    problem = ollama_problem(cfg)
    if problem and models is not None and not check_only:
        missing = missing_models(cfg, models)
        size = " (about 10 GB)" if "gemma4:e4b" in missing else ""
        question = f"Download {' and '.join(missing)}{size}? [Y/n] "
        if assume_yes or input(question).strip().lower() in ("", "y", "yes"):
            if shutil.which("ollama"):
                for name in missing:
                    subprocess.call(["ollama", "pull", name])
            problem = ollama_problem(cfg)
    report(problem is None, problem or f"Ollama with {cfg.ollama_model}")

    path = HOME_CONFIG.expanduser()
    if not path.exists() and not check_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(EXAMPLE_TOML.replace(f'model = "{Config.ollama_model}"', f'model = "{cfg.ollama_model}"'))
        print(f"ok    wrote {path}")
    else:
        found = Config.find()
        print(f"ok    config: {found or 'built-in defaults'}")

    print("\nReady. Start with:  ccr" if ok else "\nFix the items above, then run `claude-router setup` again.")
    return 0 if ok else 1
