# claude-router

**Use Claude Code as usual, and let a small local model pick the right Claude
model for each prompt.** Haiku for quick things, Sonnet for normal work, Opus for
hard problems, and Fable if you want it.

```mermaid
flowchart LR
    A["You type a prompt<br/>in Claude Code"] --> B["claude-router<br/>on your machine"]
    B <-->|"how hard is this?"| C["Llama 3.1 8B<br/>via Ollama"]
    B -->|easy| D[Haiku]
    B -->|normal| E[Sonnet]
    B -->|hard| F[Opus]
```

- **Same Claude Code.** Your tools, settings, permissions and login still work.
- **Local scoring.** Prompts are scored on your machine, and the log holds no
  prompt text or credentials.
- **Cache-aware.** It keeps one model for a whole task and switches down only when
  that pays off.
- **Works with a Claude subscription or an API key.**

## Results

A six-prompt coding session on a small Python project: a question, a rename, a new
feature with tests, a race condition plus a deadlock, a follow-up, and another
question. Each setup ran twice, and hidden tests checked the final code.

| Setup | Hidden checks passed | Cost per session | Time | Input from cache |
|---|---:|---:|---:|---:|
| Always Opus 5.6 | 8 of 8 | $0.51 | 88 s | 93% |
| **Router** | **8 of 8** | **$0.31** | **58 s** | **87%** |
| Always Sonnet 5.6 | 8 of 8 | $0.19 | 46 s | 94% |

**The router cost 38% less than always using Opus, and 68% more than always using
Sonnet.** On this task Sonnet alone was the best deal, because it also solved the
hard prompt. The router is worth using if you would otherwise run Opus all day, or
if your hard prompts are ones Sonnet gets wrong. This test is too easy to show the
second case.

Where the router's money went: moving to Opus for the one hard prompt meant caching
the whole conversation again, about $0.15 for that single request.

**Picking the model.** On 60 labelled prompts:

| Label | Haiku | Sonnet | Opus | Kept current model | Correct |
|---|---:|---:|---:|---:|---:|
| Easy | **15** | | | | 15 of 15 |
| Medium | | **15** | | | 15 of 15 |
| Hard | | 7 | **8** | | 8 of 15 |
| Follow-up ("go ahead") | 1 | | | **14** | 14 of 15 |

That is 52 of 60. The weak spot is hard prompts that look normal, and one cutoff
trades that off: see [tuning complexity](docs/complexity.md).

**Added delay.** About 0.6 s per prompt (median 566 ms, 95th percentile 1 s), and
none on the tool steps that follow.

<details>
<summary>How this was measured, and its limits</summary>

- Run on 26 December 2026 on an Apple M5 Max with 48 GB of memory, at `medium`
  effort. Table values are averages of two runs. Raw results are in
  [`benchmarks/results`](benchmarks/results).
- Costs are estimates from list prices and token counts, not a bill.
- Two runs of one small session show the direction, not a precise saving. Costs
  were $0.30 and $0.33 for the router, $0.55 and $0.46 for Opus, and $0.17 and
  $0.21 for Sonnet.
- The first router and Sonnet runs found about 10,000 tokens already cached, which
  made the first Sonnet run roughly $0.04 cheaper. It barely affects the router.
- We wrote the prompts and labels ourselves, before running the test.

```bash
pip install -e .
python benchmarks/classifier.py     # free, local, about a minute
python benchmarks/session.py 2      # uses about $2 of Claude usage
```

</details>

## Quick start

You need Python 3.11 or newer, [Claude Code](https://code.claude.com/docs/en/setup)
and [Ollama](https://ollama.com/download) (running).

```bash
git clone https://github.com/akshaym-ai/aiprompt-router.git
cd aiprompt-router
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
claude-router setup     # downloads llama3.1:8b (about 5 GB) and writes the config
```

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

## How complexity decides the model

The classifier gives each prompt a score from 0 to 1, and cutoffs turn it into a
model:

| Score | Model | Typical prompts |
|---|---|---|
| Up to 0.35 | Haiku | "rename this variable", "what does git stash do" |
| Up to 0.75 | Sonnet | "add pagination to the users endpoint" |
| Up to 0.90 | Opus | "find why this lock-free queue corrupts memory on ARM but not x86" |
| Above 0.90 | Fable if enabled, otherwise Opus | |

The cutoffs are yours to change in `~/.claude-router/config.toml`. For example, to
send more borderline prompts to Opus:

```toml
[[routing.tiers]]
max_complexity = 0.35
model = "haiku"

[[routing.tiers]]
max_complexity = 0.65    # was 0.75
model = "sonnet"

[[routing.tiers]]
max_complexity = 1.0
model = "opus"
```

Try a prompt without sending it to Claude:

```bash
claude-router route "add a --json flag and a test"
```

The **[complexity guide](docs/complexity.md)** covers how scoring works, ready-made
setups (quality first, lowest cost, using Fable) and tuning on your own prompts.

## Sticky routing, and why it is on

One prompt is not one request. "Fix the login bug" becomes many: read a file, edit
it, run the tests. Sticky routing picks a model once per prompt and keeps it for all
of those steps. Without it:

- **It can cost more.** Claude caches your conversation separately for each model.
  With 100k tokens of context, staying on Opus 5.6 costs about $0.02 to re-read,
  while moving to Sonnet 5.6 costs about $0.40 to write its cache.
- **It loses reasoning.** Haiku and Sonnet cannot read Opus's earlier thinking.
- **It is slower.** Every step waits for the classifier.

| Situation | Model |
|---|---|
| Tool steps within a prompt | Unchanged |
| Follow-ups ("yes do it", "still broken") | Unchanged |
| New prompt that needs a stronger model | Moves up |
| New prompt that a cheaper model could do | Moves down if it pays for itself within `horizon` requests, or after a compaction |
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
`CLAUDE_ROUTER_ROUTE`, `CLAUDE_ROUTER_STICKY`, `CLAUDE_ROUTER_AUTH`,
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
- The router forgets conversations when it exits, so the first prompt after
  `--resume` is scored fresh.
- API key mode has unit tests but has not been tried against the live API.
- Anthropic does not endorse or audit third-party gateways. Check its terms before
  offering this to others with subscription logins.

## Development

```bash
pip install -e ".[dev]" && pytest     # no network or API key needed
```

| File | Job |
|---|---|
| `classifier.py` | Scores a prompt with Ollama |
| `policy.py` | Sticky routing and the cost of switching |
| `models.py` | Model versions, prices, and which fields each model accepts |
| `proxy.py` | Forwards requests and streams replies |
| `launcher.py` | The `ccr` command |

**Next:** harder tasks where Sonnet fails, Opus at low effort as a baseline, better
scoring of hard prompts, then other harnesses.
