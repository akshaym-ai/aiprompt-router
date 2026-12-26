"""Route Claude requests to the right model using a local classifier."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

from .classifier import ClassifierResult, classify, embed
from .config import EXAMPLE_TOML, FAMILIES, Config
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

    cfg = _load(args.config)
    return run_setup(cfg, check_only=args.cmd == "doctor", assume_yes=getattr(args, "yes", False),
                     light=getattr(args, "light", False), has_config=Config.find(args.config) is not None)


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .proxy import create_app

    cfg = _load(args.config)
    host, port = args.host or cfg.host, args.port or cfg.port
    tiers = ", ".join(f"<= {t.max_complexity}: {cfg.resolve(t.model)}" for t in cfg.active_tiers())
    print(f"claude-router on http://{host}:{port} -> {cfg.upstream_base_url}")
    if cfg.strategy == "start_cheap":
        tiers = f"start on {cfg.at_least(cfg.start)}, careful work on {cfg.at_least(cfg.careful)}"
    elif cfg.strategy == "learned":
        tiers = f"best value, with a wrong answer costing ${cfg.failure_cost:g}"
    elif cfg.strategy == "build_review":
        tiers = (f"small {cfg.at_least(cfg.small)}, normal {cfg.at_least(cfg.build)}, "
                 f"complex reviewed by {cfg.at_least(cfg.reviewer) if cfg.review else 'nobody'}")
    print(f"classifier {cfg.ollama_model} | sticky {'on' if cfg.sticky else 'off'} | {tiers}")
    uvicorn.run(create_app(cfg), host=host, port=port, log_level=args.log_level)
    return 0


async def _learned_pick(text: str, result: ClassifierResult, cfg: Config) -> ClassifierResult:
    """What the learned strategy would do in a new chat, without trying neighbours."""
    import httpx

    from .learner import Learner, Memory, normalise

    families = [f for f in FAMILIES if cfg.resolve(f)]
    learner = Learner(cfg.failure_cost, explore=0, minute_value=cfg.minute_value)
    if Path(cfg.learning_path).expanduser().exists():
        for key, example in Memory(cfg.learning_path).load(families):
            learner.add(example, key)
    async with httpx.AsyncClient() as client:
        vector = normalise(await embed(text, cfg, client))
    choice = learner.choose(vector, result.size, len(families), result.risky)
    return replace(result, pick=cfg.resolve(families[choice.level]), pick_reason=choice.reason(families, result.size, result.risky))


def cmd_classify(args: argparse.Namespace) -> int:
    cfg = _load(args.config)
    text = args.text if args.text != "-" else sys.stdin.read()
    result = asyncio.run(classify(text, cfg))
    if args.cmd == "route" and cfg.strategy == "learned" and result.ok:
        result = asyncio.run(_learned_pick(text, result, cfg))
    out = asdict(result)
    out.pop("raw")
    if args.cmd == "route":
        decision = decide(result, cfg)
        out = {"model": decision.model, "reason": decision.reason, **out}
    print(json.dumps(out, indent=2))
    return 0 if result.ok else 1


def cmd_learned(args: argparse.Namespace) -> int:
    from .learner import Memory

    cfg = _load(args.config)
    if not Path(cfg.learning_path).expanduser().exists():
        print('Nothing learned yet. Set strategy = "learned" under [routing] and use ccr.')
        return 0
    print(f"{'size':10}{'model':10}{'tasks':>7}{'success':>9}{'price':>9}{'time':>7}")
    for size, family, count, success, dollars, seconds in Memory(cfg.learning_path).summary():
        print(f"{size:10}{family:10}{count:7}{success:9.0%}"
              f"{f'${dollars:.3f}' if dollars else '':>9}{f'{seconds:.0f} s' if seconds else '':>7}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="claude-router", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name: str, func, help: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help)
        sp.set_defaults(func=func)
        if name != "init":
            sp.add_argument("-c", "--config", help="path to a config file")
        return sp

    sp = command("setup", cmd_setup, "check requirements, download the local models, write a config")
    sp.add_argument("-y", "--yes", action="store_true", help="download without asking")
    sp.add_argument("--light", action="store_true", help="use a smaller judge that needs 3 GB of memory instead of 10")
    command("learned", cmd_learned, "show what the learned strategy has seen so far")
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
