"""Configuration: built-in defaults < TOML file < CLAUDE_ROUTER_* env vars.

Unknown keys are ignored so a config can carry settings for newer versions.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from .models import DEFAULT_PRICING, FAMILIES, SHIPPED_LATEST

HOME_CONFIG = Path("~/.claude-router/config.toml")

# The model name clients ask for when they want the router to choose.
AUTO_MODEL = "claude-router-auto"

_QUALITY_ACTIONS = ("off", "tag", "suggest", "block")
_AUTH_MODES = ("auto", "subscription", "api_key")
_ROUTE_MODES = ("selected", "all")
_STRATEGIES = ("learned", "build_review", "start_cheap", "score")
_EFFORTS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Tier:
    """Use `model` when complexity <= `max_complexity`. `model` is a family or an id."""

    max_complexity: float
    model: str


@dataclass(frozen=True)
class Config:
    host: str = "127.0.0.1"
    port: int = 8787

    upstream_base_url: str = "https://api.anthropic.com"
    upstream_timeout_s: float = 600.0

    auth_mode: str = "auto"
    api_key_env: str = "ANTHROPIC_API_KEY"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4:e4b"
    ollama_timeout_s: float = 20.0
    ollama_num_predict: int = 256
    ollama_keep_alive: str = "30m"
    max_classify_chars: int = 6000

    # family -> "latest", "off", or an exact model id
    models: dict[str, str] = field(
        default_factory=lambda: {"haiku": "latest", "sonnet": "latest", "opus": "latest", "fable": "off"}
    )
    # family -> effort level; a missing family keeps what the client sent
    effort: dict[str, str] = field(default_factory=dict)

    route: str = "selected"
    strategy: str = "learned"
    # strategy = "learned"
    failure_cost: float = 5.0  # dollars a wrong answer on normal work costs you; higher = stronger models
    minute_value: float = 0.10  # dollars a minute of waiting is worth to you; higher = faster models
    explore: float = 0.02  # share of non-risky tasks that try a neighbouring model
    embed_model: str = "embeddinggemma"
    learning_path: str = "~/.claude-router/learning.db"
    # strategy = "build_review"
    small: str = "haiku"
    build: str = "sonnet"
    plan: str = "sonnet"  # starts complex tasks; a model above `build` adds a planning phase
    reviewer: str = "opus"
    review: bool = True
    # strategy = "start_cheap"
    start: str = "haiku"
    careful: str = "sonnet"
    move_up_on_complaint: bool = True
    move_up_after_failures: int = 3  # failing commands in a row; 0 = never
    # strategy = "score"
    tiers: tuple[Tier, ...] = (
        Tier(0.35, "haiku"),
        Tier(0.75, "sonnet"),
        Tier(0.90, "opus"),
        Tier(1.00, "fable"),
    )
    default_model: str = "sonnet"
    prompt_quality_action: str = "off"
    quality_floor: float = 0.4

    sticky: bool = True
    sticky_horizon: int = 10

    decisions_path: str = "~/.claude-router/decisions.jsonl"
    pricing: dict[str, dict[str, float]] = field(
        default_factory=lambda: {k: dict(v) for k, v in DEFAULT_PRICING.items()}
    )

    def __post_init__(self) -> None:
        def check(name: str, value: str, allowed: tuple[str, ...]) -> None:
            if value not in allowed:
                raise ValueError(f"{name} must be one of {', '.join(allowed)} (got {value!r})")

        check("routing.prompt_quality_action", self.prompt_quality_action, _QUALITY_ACTIONS)
        check("auth.mode", self.auth_mode, _AUTH_MODES)
        check("routing.route", self.route, _ROUTE_MODES)
        check("routing.strategy", self.strategy, _STRATEGIES)
        if not 0 <= self.explore <= 0.5:
            raise ValueError("routing.explore must be between 0 and 0.5")
        if self.failure_cost < 0 or self.minute_value < 0:
            raise ValueError("routing.failure_cost and routing.minute_value cannot be negative")
        for family, level in self.effort.items():
            check(f"effort.{family}", level, _EFFORTS)
        for family in (*self.models, *self.effort):
            check("model family", family, FAMILIES)
        if not self.active_tiers():
            raise ValueError("no usable routing tiers: every tier's model is off")
        if self.resolve(self.default_model) is None:
            raise ValueError(f"routing.default_model {self.default_model!r} is turned off in [models]")
        for name in ("start", "careful", "small", "build", "plan", "reviewer"):
            check(f"routing.{name}", getattr(self, name), FAMILIES)

    def resolve(self, name: str, latest: dict[str, str] | None = None) -> str | None:
        """Family name or id -> model id. None when the family is off."""
        if name not in FAMILIES:
            return name
        setting = self.models.get(name, "latest")
        if setting == "off":
            return None
        if setting == "latest":
            return (latest or {}).get(name) or SHIPPED_LATEST[name]
        return setting

    def active_tiers(self) -> list[Tier]:
        return [t for t in self.tiers if self.resolve(t.model) is not None]

    def ladder(self, latest: dict[str, str] | None = None) -> list[str]:
        """Model ids that are turned on, cheapest first."""
        return [m for m in (self.resolve(f, latest) for f in FAMILIES) if m]

    def at_least(self, family: str, latest: dict[str, str] | None = None) -> str:
        """The family's model, or the next stronger one that is on, or the strongest."""
        for f in FAMILIES[FAMILIES.index(family):]:
            model = self.resolve(f, latest)
            if model:
                return model
        return self.ladder(latest)[-1]

    @staticmethod
    def find(path: str | Path | None = None) -> Path | None:
        """Explicit path > $CLAUDE_ROUTER_CONFIG > ~/.claude-router/config.toml > none."""
        explicit = path or os.environ.get("CLAUDE_ROUTER_CONFIG")
        if explicit:
            p = Path(explicit).expanduser()
            if not p.exists():
                raise FileNotFoundError(f"config file not found: {p}")
            return p
        home = HOME_CONFIG.expanduser()
        return home if home.exists() else None

    @staticmethod
    def load(path: str | Path | None = None) -> "Config":
        found = Config.find(path)
        raw = tomllib.loads(found.read_text()) if found else {}
        return Config()._merge(_with_env(raw))

    def _merge(self, raw: dict) -> "Config":
        def section(name: str) -> dict:
            value = raw.get(name, {})
            if not isinstance(value, dict):
                raise ValueError(f"[{name}] must be a table")
            return value

        server, upstream, auth = section("server"), section("upstream"), section("auth")
        ollama, routing, sticky = section("ollama"), section("routing"), section("sticky")

        tiers = self.tiers
        if "tiers" in routing:
            tiers = tuple(
                sorted(
                    (Tier(float(t["max_complexity"]), str(t["model"])) for t in routing["tiers"]),
                    key=lambda t: t.max_complexity,
                )
            )
        pricing = {k: dict(v) for k, v in self.pricing.items()}
        for model, rates in section("pricing").items():
            pricing.setdefault(model, {}).update({k: float(v) for k, v in rates.items()})

        return replace(
            self,
            host=server.get("host", self.host),
            port=int(server.get("port", self.port)),
            upstream_base_url=upstream.get("base_url", self.upstream_base_url).rstrip("/"),
            upstream_timeout_s=float(upstream.get("timeout_s", self.upstream_timeout_s)),
            auth_mode=auth.get("mode", self.auth_mode),
            api_key_env=auth.get("api_key_env", self.api_key_env),
            ollama_base_url=ollama.get("base_url", self.ollama_base_url).rstrip("/"),
            ollama_model=ollama.get("model", self.ollama_model),
            ollama_timeout_s=float(ollama.get("timeout_s", self.ollama_timeout_s)),
            ollama_num_predict=int(ollama.get("num_predict", self.ollama_num_predict)),
            ollama_keep_alive=str(ollama.get("keep_alive", self.ollama_keep_alive)),
            max_classify_chars=int(ollama.get("max_classify_chars", self.max_classify_chars)),
            models={**self.models, **section("models")},
            effort={**self.effort, **section("effort")},
            route=routing.get("route", self.route),
            strategy=routing.get("strategy", self.strategy),
            failure_cost=float(routing.get("failure_cost", self.failure_cost)),
            minute_value=float(routing.get("minute_value", self.minute_value)),
            explore=float(routing.get("explore", self.explore)),
            embed_model=ollama.get("embed_model", self.embed_model),
            learning_path=section("logging").get("learning_path", self.learning_path),
            small=routing.get("small", self.small),
            build=routing.get("build", self.build),
            plan=routing.get("plan", self.plan),
            reviewer=routing.get("reviewer", self.reviewer),
            review=_as_bool("routing.review", routing.get("review", self.review)),
            start=routing.get("start", self.start),
            careful=routing.get("careful", self.careful),
            move_up_on_complaint=_as_bool(
                "routing.move_up_on_complaint", routing.get("move_up_on_complaint", self.move_up_on_complaint)
            ),
            move_up_after_failures=int(routing.get("move_up_after_failures", self.move_up_after_failures)),
            tiers=tiers,
            default_model=routing.get("default_model", self.default_model),
            prompt_quality_action=routing.get("prompt_quality_action", self.prompt_quality_action),
            quality_floor=float(routing.get("quality_floor", self.quality_floor)),
            sticky=_as_bool("sticky.enabled", sticky.get("enabled", self.sticky)),
            sticky_horizon=int(sticky.get("horizon", self.sticky_horizon)),
            decisions_path=section("logging").get("decisions_path", self.decisions_path),
            pricing=pricing,
        )


def _as_bool(name: str, value: object) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"{name} must be true or false (got {value!r})")


ENV_OVERRIDES = {
    "CLAUDE_ROUTER_HAIKU": ("models", "haiku"),
    "CLAUDE_ROUTER_SONNET": ("models", "sonnet"),
    "CLAUDE_ROUTER_OPUS": ("models", "opus"),
    "CLAUDE_ROUTER_FABLE": ("models", "fable"),
    "CLAUDE_ROUTER_DEFAULT_MODEL": ("routing", "default_model"),
    "CLAUDE_ROUTER_ROUTE": ("routing", "route"),
    "CLAUDE_ROUTER_STRATEGY": ("routing", "strategy"),
    "CLAUDE_ROUTER_START": ("routing", "start"),
    "CLAUDE_ROUTER_CAREFUL": ("routing", "careful"),
    "CLAUDE_ROUTER_STICKY": ("sticky", "enabled"),
    "CLAUDE_ROUTER_AUTH": ("auth", "mode"),
    "CLAUDE_ROUTER_CLASSIFIER": ("ollama", "model"),
    "CLAUDE_ROUTER_OLLAMA_URL": ("ollama", "base_url"),
    "CLAUDE_ROUTER_UPSTREAM": ("upstream", "base_url"),
    "CLAUDE_ROUTER_PORT": ("server", "port"),
}


def _with_env(raw: dict) -> dict:
    merged = {k: dict(v) if isinstance(v, dict) else v for k, v in raw.items()}
    for var, (section, key) in ENV_OVERRIDES.items():
        if os.environ.get(var):
            merged.setdefault(section, {})[key] = os.environ[var]
    return merged


EXAMPLE_TOML = """\
# claude-router configuration. Every key is optional.
# Most can also be set by env var, e.g. CLAUDE_ROUTER_STICKY=false (see README).

[models]
# "latest", "off", or an exact id such as "claude-opus-5-6"
haiku  = "latest"
sonnet = "latest"
opus   = "latest"
fable  = "off"      # see docs/complexity.md before turning this on

[auth]
# auto         = whatever Claude Code already uses
# subscription = always your Claude Pro/Max login
# api_key      = always the key in the env var named by api_key_env
mode = "auto"
api_key_env = "ANTHROPIC_API_KEY"

[sticky]
# Pick a model once per prompt and keep it for the whole task. Turning this off
# scores every request on its own; only useful for unrelated one-off calls.
enabled = true
# Move to a cheaper model only if it pays for itself within this many requests.
horizon = 10

[routing]
# selected = route only requests for "claude-router-auto"; respect explicit models
# all      = route every request, whatever model it asked for
route = "selected"
default_model = "sonnet"            # used when the classifier is unavailable

# learned      = pick the best value from what worked before on similar tasks
# build_review = small work on `small`, the rest on `build`, reviewed by `reviewer`
# start_cheap  = begin on `start` and move up when there is a reason to
# score        = give each prompt a 0-1 complexity score and use the tiers below
strategy = "learned"

# What things are worth to you, in dollars. These steer strategy = "learned".
failure_cost = 5.0                  # a wrong answer on ordinary work; higher = stronger models
minute_value = 0.10                 # a minute of waiting; higher = faster models
explore = 0.02                      # how often to try a neighbouring model, to keep learning

review = true                       # have `reviewer` check risky work before it finishes
reviewer = "opus"                   # "sonnet" costs about half as much, but missed a mistake that opus found
move_up_on_complaint = true         # "still broken" -> next model up
move_up_after_failures = 3          # failing commands in a row; 0 = never

# Only for build_review:
small = "haiku"
build = "sonnet"

# Only for start_cheap:
start = "haiku"                     # where a new task begins
careful = "sonnet"                  # where risky or very broad work begins

# Everything below applies only to strategy = "score".
prompt_quality_action = "off"       # off | tag | suggest | block
quality_floor = 0.4

# First tier whose max_complexity >= the score wins. Tiers that are off are skipped.
[[routing.tiers]]
max_complexity = 0.35
model = "haiku"

[[routing.tiers]]
max_complexity = 0.75
model = "sonnet"

[[routing.tiers]]
max_complexity = 0.90
model = "opus"

[[routing.tiers]]
max_complexity = 1.0
model = "fable"

[effort]
# Fix the effort level per family. Unset = keep what Claude Code sends.
# opus = "medium"

[ollama]
base_url = "http://localhost:11434"
model = "gemma4:e4b"                # gemma4:e4b needs 10 GB of memory, qwen3:4b needs 3 GB
embed_model = "embeddinggemma"      # finds similar past tasks, for strategy = "learned"
timeout_s = 20
keep_alive = "30m"                  # keep the classifier loaded between prompts

[server]
host = "127.0.0.1"
port = 8787                         # used by `serve`; `claude` picks a free port

[upstream]
base_url = "https://api.anthropic.com"

[logging]
decisions_path = "~/.claude-router/decisions.jsonl"
learning_path = "~/.claude-router/learning.db"   # no prompt text, but keep it private
"""
