# claude-router

**Use Claude Code as usual, and let a router on your own machine pick the Claude model.** It
learns which model is good enough for which work, and weighs price, waiting time and the
risk of a wrong answer.

```mermaid
flowchart LR
    A["You type a prompt<br/>in Claude Code"] --> B["claude-router<br/>on your machine"]
    B <-->|"how big? risky?<br/>what worked before?"| C["Two small local models<br/>via Ollama"]
    B -->|best value| D["Haiku, Sonnet<br/>or Opus"]
    D -.->|"did it work?"| B
```

> **Status: experimental.** It clearly beats always using Opus. On our own tasks it did not beat
> always using Sonnet. See [what we learned](docs/findings.md).

- **No rules to write.** It learns from passed tests, failures and complaints, on its own.
- **Local decisions.** No online model judges your prompts, and nothing it stores holds prompt
  text or credentials.
- **It can change its mind.** If a model gets stuck or you say it is wrong, it moves up one model.
- **A second look at risky work.** Opus reviews changes to things like security and payments.
- **Works with a Claude subscription or an API key.**

## Results

32 coding tasks, from a typo fix to a full HTML parser, checked by hidden tests:

| Setup | Solved, on average | Total cost | Total time | Runs |
|---|---:|---:|---:|---:|
| Always Haiku | 30.2 of 32 | $2.82 | 134 min | 38 |
| Always Sonnet | 31.8 of 32 | $7.68 | 68 min | 68 |
| Always Opus | 32.0 of 32 | $20.52 | 96 min | 36 |
| **Learned router** | 31.0 of 32 | $8.58 | 69 min | 64 |

- **Against always Opus: 58% cheaper and about a quarter faster**, for about one more miss in 32 tasks.
- **Against always Sonnet: no gain on these tasks.** Quality was similar, and the router cost about 12%
  more, because it pays for Opus reviews of risky work.
- **What you get over Sonnet is a router that adapts.** In [simulations](docs/findings.md#the-simulation)
  where some work needs Opus, or Sonnet gets worse, it moved that work up and beat always using Sonnet. We have
  not seen this on real work yet.

Costs are estimated from list prices. Tasks ran one to four times, so small differences are noise.

**Read more**

| Page | What is in it |
|---|---|
| [What we learned](docs/findings.md) | Five designs, what failed and why, the simulation, limits |
| [The benchmark](docs/benchmarks.md) | All 32 problems and how each model did |
| [Local models](docs/judges.md) | 16 models compared as the judge: accuracy, speed, memory |
| [Model choice guide](docs/complexity.md) | How it decides, and how to tune it |

## Quick start

You need Python 3.11 or newer, [Claude Code](https://code.claude.com/docs/en/setup)
and [Ollama](https://ollama.com/download) (running).

```bash
git clone https://github.com/akshaym-ai/aiprompt-router.git
cd aiprompt-router
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
claude-router setup     # downloads two local models (about 10 GB) and writes the config
```

**Less than 32 GB of memory?** Use a judge that needs 3 GB instead of 10. Before `setup`:

```bash
export CLAUDE_ROUTER_CLASSIFIER=qwen3:4b
```

To keep that choice, set `model = "qwen3:4b"` under `[ollama]` in the config.

Then, in any project:

```bash
ccr                     # Claude Code through the router
ccr -p "fix the typo"   # every claude flag works
```

To use `ccr` in every terminal without activating the venv, run this from the repo
folder (for zsh):

```bash
echo "alias ccr=\"$PWD/.venv/bin/ccr\"" >> ~/.zshrc
```

`ccr` starts a private router on a free port and stops it when you exit. Your
normal `claude` command is unchanged. In a session, `/model` shows **Router
(auto)**; pick a specific model there to bypass routing.

If something is off, run `claude-router doctor`.

## How it picks a model

For each new prompt it adds up, for every model:

> price + minutes of waiting + chance of a wrong answer × what a wrong answer costs you

and picks the lowest. The chances, prices and times come from similar work you did before. Until there is
some, it uses our benchmark averages: small work starts on Haiku and most other work on Sonnet.

| What happens next | What the router does |
|---|---|
| You say "yes" or "go ahead" | Keeps the model |
| 3 commands in a row fail | Moves up one model, and remembers |
| You say "still broken" | Moves up one model, and remembers |
| Tests pass, or you move on | Remembers that it worked |
| The work is risky (security, payments, live data) | Opus reviews it before it finishes, or does it |

Three numbers in `~/.claude-router/config.toml` say what matters to you:

```toml
[routing]
failure_cost = 5.0      # dollars a wrong answer costs you; higher = stronger models
minute_value = 0.10     # dollars a minute of waiting costs you; higher = faster models
review = true           # Opus checks risky work
```

See what it has learned with `claude-router learned`. The
**[model choice guide](docs/complexity.md)** explains the rest, and three simpler strategies with fixed rules.

## Sticky routing, and why it is on

One prompt is not one request. "Fix the login bug" becomes many: read a file, edit
it, run the tests. Sticky routing picks a model once per prompt and keeps it for all
of those steps. Without it:

- **It can cost more.** Claude caches your conversation separately for each model.
  With 100k tokens of context, staying on Opus 5.6 costs about $0.02 to re-read,
  while moving to Sonnet 5.6 costs about $0.40 to write its cache.
- **It loses reasoning.** Haiku and Sonnet cannot read Opus's earlier thinking.
- **It is slower.** Every step waits for the local judge.

| Situation | Model |
|---|---|
| Tool steps within a prompt | Unchanged, unless commands keep failing |
| Follow-ups ("yes do it") | Unchanged |
| Something went wrong | Moves up |
| New prompt | Best value, counting the cost of reloading this chat on another model |
| Subagents | Routed separately from the main chat |
| Titles, summaries, compaction | The conversation's current model |
| Classifier unavailable | Unchanged, or `default_model` in a new conversation |

Turn it off only if your requests are unrelated one-off calls, such as a script
labelling many short texts:

```toml
[sticky]
enabled = false
```

## Configuration

Everything lives in `~/.claude-router/config.toml`, and every key is optional.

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

| Setting | What to know |
|---|---|
| `latest` | Asks Anthropic's Models API once per run, and falls back to the versions in `claude_router/models.py`. |
| `auth.mode` | `auto` uses whatever Claude Code already uses. `subscription` ignores API keys in your environment. `api_key` uses the variable named by `api_key_env`; Claude Code may ask you once to approve it. |
| `effort` | Claude Code asks for `high` on model names it does not know, so `ccr` starts at `medium` unless you pass `--effort` or saved a level. `/effort` still works. |

<details>
<summary>Environment variables</summary>

These override the file: `CLAUDE_ROUTER_HAIKU`, `CLAUDE_ROUTER_SONNET`,
`CLAUDE_ROUTER_OPUS`, `CLAUDE_ROUTER_FABLE`, `CLAUDE_ROUTER_DEFAULT_MODEL`,
`CLAUDE_ROUTER_ROUTE`, `CLAUDE_ROUTER_STRATEGY`, `CLAUDE_ROUTER_START`,
`CLAUDE_ROUTER_CAREFUL`, `CLAUDE_ROUTER_STICKY`, `CLAUDE_ROUTER_AUTH`,
`CLAUDE_ROUTER_CLASSIFIER`, `CLAUDE_ROUTER_OLLAMA_URL`, `CLAUDE_ROUTER_UPSTREAM` and
`CLAUDE_ROUTER_PORT`. `CLAUDE_ROUTER_CONFIG` points to a different file.

</details>

## See what it is doing

Every request adds one line to `~/.claude-router/decisions.jsonl`: the model and why,
delay, tokens, cache use and estimated cost.

```bash
# requests and cost per model
jq -s 'map(select(.cost_usd)) | group_by(.model)
  | map({model: .[0].model, requests: length, usd: (map(.cost_usd) | add)})' \
  ~/.claude-router/decisions.jsonl
```

## Other clients

```bash
claude-router serve          # http://127.0.0.1:8787
```

Point any Anthropic SDK at that URL and ask for the model `claude-router-auto`. To
route every request whatever model it names, set `route = "all"` under `[routing]`.
The header `x-force-model: opus` skips the classifier, and `x-router-passthrough: 1`
skips the router.

## Limits

- Claude Code's own cost display prices Router (auto) as if it were Opus. Use the
  router's log instead.
- Claude Code turns off Remote Control when it runs through any proxy.
- The router remembers what it learned, but forgets open conversations when it exits, so the
  first prompt after `--resume` starts fresh.
- If an answer is wrong and nobody notices, the router learns that it was right.
- What it learns stays on one machine. It is not shared across a team yet.
- API key mode has unit tests but has not been tried against the live API.
- Anthropic does not endorse or audit third-party gateways. Check its terms before
  offering this to others with subscription logins.

## Development

```bash
pip install -e ".[dev]" && pytest     # no network or API key needed
```

| File | Job |
|---|---|
| `classifier.py` | Sorts a prompt with the local models, and reads test results |
| `learner.py` | Estimates each model from past tasks and picks the best value |
| `policy.py` | Sticky routing, moving up, reviews, and the cost of switching |
| `models.py` | Model versions, prices, and which fields each model accepts |
| `proxy.py` | Forwards requests and streams replies |
| `launcher.py` | The `ccr` command |

**Next:** [a pilot on real work](docs/findings.md#what-is-next).
