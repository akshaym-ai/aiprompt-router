# claude-router

Run Claude Code as usual, and let a small local model pick the Claude model for
each prompt: Haiku for quick things, Sonnet for normal work, Opus for hard
problems, and optionally Fable.

```
Claude Code ──▶ claude-router ──▶ api.anthropic.com
                     │
                     └──▶ Ollama (llama3.1:8b): "complexity 0.80" → opus
```

The prompt is scored on your machine. The router sends your requests only to
Ollama and Anthropic, and its log contains no prompt text and no credentials.

## Setup

You need Python 3.11+, [Claude Code](https://code.claude.com/docs/en/setup) and
[Ollama](https://ollama.com/download) (running).

```bash
cd claude-router
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
claude-router setup     # downloads llama3.1:8b (about 5 GB) and writes the config
```

Then, in any project:

```bash
ccr                     # Claude Code through the router
ccr -p "fix the typo"   # every claude flag works
```

`ccr` starts a private router on a free port and stops it when you exit. Your
normal `claude` command is not changed. `claude-router doctor` checks the setup.

Inside a session, `/model` shows **Router (auto)**. Pick a specific model there
to bypass routing, and pick Router (auto) to turn it back on.

## Sticky routing, and why it is on

One prompt is not one request. "Fix the login bug" becomes many: read a file,
edit it, run the tests, and so on. Sticky routing picks a model once per prompt
and keeps it for all of those steps. Without it:

- **It costs more.** Claude caches your conversation, separately for each model.
  Switching makes the new model process all of it again. With 100k tokens of
  context, staying on Opus 5.6 costs about $0.02 to re-read; moving to
  Sonnet 5.6 costs about $0.40 to write its cache.
- **It loses reasoning.** Haiku and Sonnet cannot read Opus's earlier thinking.
- **It is slower.** Every step waits about half a second for the classifier.

The rules:

| Situation | Model |
|---|---|
| Tool steps within a prompt | Unchanged |
| Follow-ups ("yes do it", "still broken") | Unchanged |
| New prompt that needs a stronger model | Moves up |
| New prompt that a cheaper model could do | Moves down only if it pays for itself within `horizon` requests, or after a compaction |
| Subagents | Routed separately from the main chat |
| Titles, summaries, compaction | The conversation's current model |
| Classifier unavailable | Unchanged, or `default_model` in a new conversation |

Turn it off only if your requests are unrelated one-off calls, such as a script
classifying many short texts:

```toml
[sticky]
enabled = false
```

## Configuration

`~/.claude-router/config.toml`, written by `setup`. Every key is optional.

```toml
[models]
haiku  = "latest"            # "latest", "off", or an exact id
sonnet = "claude-sonnet-5-6"
opus   = "latest"
fable  = "off"

[auth]
mode = "auto"                # auto | subscription | api_key

[effort]
opus = "medium"              # fix the effort per family; unset = Claude Code's
```

`latest` asks Anthropic's Models API once per run and falls back to the versions
shipped in `claude_router/models.py`.

**Login.** `auto` uses whatever Claude Code already uses. `subscription` ignores
API keys in your environment. `api_key` uses the variable named by `api_key_env`
(default `ANTHROPIC_API_KEY`); Claude Code may ask you once to approve the key.
Anthropic does not endorse or audit third-party gateways, so check its terms
before offering this to others with subscription logins.

**Effort.** Claude Code asks for `high` effort on model names it does not know.
`ccr` starts at `medium`, the default for current Haiku, Sonnet and Opus, unless
you pass `--effort` or have saved a level. `/effort` still works.

**Fable.** Llama 3.1 8B rarely scores above 0.9, so turning Fable on is not
enough: also lower the Opus tier's `max_complexity` to about 0.8.

Environment variables override the file: `CLAUDE_ROUTER_HAIKU`, `_SONNET`,
`_OPUS`, `_FABLE`, `_DEFAULT_MODEL`, `_ROUTE`, `_STICKY`, `_AUTH`, `_CLASSIFIER`,
`_OLLAMA_URL`, `_UPSTREAM`, `_PORT`. `CLAUDE_ROUTER_CONFIG` points to another file.

## Other clients

```bash
claude-router serve          # http://127.0.0.1:8787
```

Point any Anthropic SDK at that URL and ask for the model `claude-router-auto`.
To route every request whatever model it names, set `route = "all"` under
`[routing]`. The header `x-force-model: opus` skips the classifier, and
`x-router-passthrough: 1` skips the router.

## The log

One JSON line per request in `~/.claude-router/decisions.jsonl`: the model and
why, classifier time, time to first byte, tokens, cache reads and writes, and an
estimated list-price cost.

```bash
jq -s 'map(select(.cost_usd)) | group_by(.model)
  | map({model: .[0].model, requests: length, usd: (map(.cost_usd) | add)})' \
  ~/.claude-router/decisions.jsonl
```

`claude-router route "<prompt>"` shows the decision for a prompt without sending it.

## Limits

- Claude Code's own cost display (`/cost`, `total_cost_usd`) does not know which
  model the router picked and prices Router (auto) as if it were Opus. Use the
  router's log for cost.
- Claude Code turns off Remote Control when it runs through any proxy.
- The router forgets conversations when it exits, so the first prompt after
  `--resume` is scored fresh.
- The tier cutoffs come from a small hand test, not from evals yet.

## Tests

```bash
pip install -e ".[dev]" && pytest      # no network or API key needed
```

## Next

1. Evals: router vs always Opus, always Sonnet, and Opus at low effort, on pass
   rate, cost per solved task, latency and cache hits.
2. Tune the cutoffs and the classifier from those results.
3. Other harnesses.
