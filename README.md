# claude-router

**Use Claude Code as usual, and let a local router pick the Claude model.** It starts
on Haiku, the cheapest, and moves up to Sonnet or Opus when there is a reason to.

```mermaid
flowchart LR
    A["You type a prompt<br/>in Claude Code"] --> B["claude-router<br/>on your machine"]
    B <-->|"new, risky or a complaint?"| C["Llama 3.1 8B<br/>via Ollama"]
    B -->|new task| D[Haiku]
    B -->|risky or very broad| E[Sonnet]
    D -.->|"it went wrong"| E
    E -.->|"it went wrong"| F[Opus]
```

> **Status: experimental.** The first design failed its own benchmark, and this is the
> second. It is cheap, but moving up has only been tested in staged sessions, not
> on real work. See [what we learned](docs/findings.md).

- **Same Claude Code.** Your tools, settings, permissions and login still work.
- **Local decisions.** Prompts are sorted on your machine, and the log holds no
  prompt text or credentials.
- **Cache-aware.** It keeps one model for a whole task and switches down only when
  that pays off.
- **Works with a Claude subscription or an API key.**

## Results

18 coding tasks, from a one-line fix to a full Markdown parser, checked by hidden
tests:

| Setup | Solved | Total cost |
|---|---:|---:|
| Always Haiku 5.5 | 17 of 18 | $0.85 |
| **This router** | **17 of 18** | **$0.73** |
| Always Sonnet 5.6 | 18 of 18 | $2.92 |
| Always Opus 5.6 | 18 of 18 | $9.01 |
| Our first design, scoring prompts 0 to 1 | 18 of 18 | $9.11 |

- **Starting cheap works.** It cost 92% less than always using Opus and missed one task.
- **On these tasks the router was the same as always Haiku.** It never needed to move
  up, so the small cost difference between them is chance. In
  [staged sessions](docs/findings.md#does-it-really-climb-to-opus) it did climb to Opus.
- **It can miss quiet mistakes.** On the task it failed, 6 of 652 examples were wrong
  and nothing visibly broke, so it stayed on Haiku.
- **If a wrong answer is expensive, start on Sonnet.** It solved everything for a third
  of the cost of Opus. It is a [two-line setting](docs/complexity.md#start_cheap).

This was one run per task, on clear and self-contained problems, with costs estimated
from list prices. Real projects may differ.

**Read more:** [every problem and how each model did](docs/benchmarks.md) ·
[what we learned, and what is next](docs/findings.md)

**Added delay:** about 0.3 s per prompt, and none on the steps that follow.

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

## How it picks a model

| What happens | Model |
|---|---|
| You ask for something new | Haiku |
| It is risky (passwords, payments, live data) or very broad | Sonnet |
| You say "still broken" or "that's not what I meant" | One model up |
| 3 commands in a row fail during a task | One model up |
| You say "yes" or "go ahead" | No change |

All of it can be changed in `~/.claude-router/config.toml`:

```toml
[routing]
start = "haiku"
careful = "sonnet"
move_up_on_complaint = true
move_up_after_failures = 3
```

See what it would do with a prompt, without sending it to Claude:

```bash
claude-router route "change how we hash passwords"
```

The **[model choice guide](docs/complexity.md)** covers safer and cheaper setups, and
the older strategy that gives each prompt a complexity score with cutoffs you can tune.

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
| Tool steps within a prompt | Unchanged, unless commands keep failing |
| Follow-ups ("yes do it") | Unchanged |
| Something went wrong, or the new prompt needs a stronger model | Moves up |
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
- The router forgets conversations when it exits, so the first prompt after
  `--resume` starts fresh.
- API key mode has unit tests but has not been tried against the live API.
- Anthropic does not endorse or audit third-party gateways. Check its terms before
  offering this to others with subscription logins.

## Development

```bash
pip install -e ".[dev]" && pytest     # no network or API key needed
```

| File | Job |
|---|---|
| `classifier.py` | Sorts or scores a prompt with Ollama |
| `policy.py` | Picks the model, and works out the cost of switching |
| `models.py` | Model versions, prices, and which fields each model accepts |
| `proxy.py` | Forwards requests and streams replies |
| `launcher.py` | The `ccr` command |

**Next:** a redesign based on [the findings](docs/findings.md#ideas-for-the-redesign).
