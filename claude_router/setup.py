"""`claude-router setup` / `doctor`: check the machine and fetch what's missing."""

from __future__ import annotations

import shutil
import subprocess

import httpx

from .config import EXAMPLE_TOML, HOME_CONFIG, Config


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


def run_setup(cfg: Config, *, check_only: bool, assume_yes: bool) -> int:
    ok = True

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
        path.write_text(EXAMPLE_TOML)
        print(f"ok    wrote {path}")
    else:
        found = Config.find()
        print(f"ok    config: {found or 'built-in defaults'}")

    print("\nReady. Start with:  ccr" if ok else "\nFix the items above, then run `claude-router setup` again.")
    return 0 if ok else 1
