"""Route Claude requests to the right model using a local classifier."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .classifier import classify
from .config import EXAMPLE_TOML, Config
from .policy import decide


def _load(path: str | None) -> Config:
    try:
        return Config.load(path)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"config error: {e}", file=sys.stderr)
        raise SystemExit(2) from None


def cmd_init(args: argparse.Namespace) -> int:
    dest = Path(args.path)
    if dest.exists() and not args.force:
        print(f"{dest} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    dest.write_text(EXAMPLE_TOML)
    print(f"wrote {dest}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    from .setup import run_setup

    return run_setup(_load(args.config), check_only=args.cmd == "doctor", assume_yes=getattr(args, "yes", False))


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .proxy import create_app

    cfg = _load(args.config)
    host, port = args.host or cfg.host, args.port or cfg.port
    tiers = ", ".join(f"<= {t.max_complexity}: {cfg.resolve(t.model)}" for t in cfg.active_tiers())
    print(f"claude-router on http://{host}:{port} -> {cfg.upstream_base_url}")
    if cfg.strategy == "start_cheap":
        tiers = f"start on {cfg.at_least(cfg.start)}, careful work on {cfg.at_least(cfg.careful)}"
    print(f"classifier {cfg.ollama_model} | sticky {'on' if cfg.sticky else 'off'} | {tiers}")
    uvicorn.run(create_app(cfg), host=host, port=port, log_level=args.log_level)
    return 0


def cmd_classify(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    result = asyncio.run(classify(args.text if args.text != "-" else sys.stdin.read(), cfg))
    out = asdict(result)
    out.pop("raw")
    if args.cmd == "route":
        decision = decide(result, cfg)
        out = {"model": decision.model, "reason": decision.reason, **out}
    print(json.dumps(out, indent=2))
    return 0 if result.ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="claude-router", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name: str, func, help: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help)
        sp.set_defaults(func=func)
        if name != "init":
            sp.add_argument("-c", "--config", help="path to a config file")
        return sp

    command("setup", cmd_setup, "check requirements, download the classifier, write a config").add_argument(
        "-y", "--yes", action="store_true", help="download without asking"
    )
    command("doctor", cmd_setup, "check requirements without changing anything")
    sub.add_parser("claude", help="run Claude Code through the router (same as `ccr`)")

    sp = command("serve", cmd_serve, "run only the proxy, for other clients")
    sp.add_argument("--host")
    sp.add_argument("--port", type=int)
    sp.add_argument("--log-level", default="info")

    sp = command("init", cmd_init, "write an example config file")
    sp.add_argument("path", nargs="?", default="router.toml")
    sp.add_argument("--force", action="store_true")

    for name, text in (("classify", "score a prompt"), ("route", "score a prompt and show the model choice")):
        command(name, cmd_classify, text).add_argument("text", help="prompt text, or '-' for stdin")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["claude"]:  # everything after it belongs to Claude Code
        return main_claude(argv[1:])
    args = build_parser().parse_args(argv)
    return args.func(args)


def main_claude(argv: list[str] | None = None) -> int:
    from .launcher import run_claude

    cfg = _load(None)
    try:
        return run_claude(cfg, sys.argv[1:] if argv is None else argv)
    except ValueError as e:
        print(f"claude-router: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
