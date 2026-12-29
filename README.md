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

> **Status: experimental.** It clearly beats always using Opus. Against always using Sonnet it is
> about even: slightly more solved, for slightly more money. See [where it stands](docs/roadmap.md).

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
| Always Sonnet | 31.6 of 32 | $7.82 | 68 min | 100 |
| Always Opus | 32.0 of 32 | $20.52 | 96 min | 36 |
| **Router v0.3.0** | 32.0 of 32 | $8.60 | 72 min | 64 |

- **Against always Opus: 58% cheaper and about a quarter faster**, and it solved every task in both passes.
- **Against always Sonnet: slightly more solved, about 10% more expensive.** The extra money is Opus reviews of risky
  work. The gap in tasks solved is small enough to be chance.
- **What you get over Sonnet is a router that adapts.** In [simulations](docs/findings.md#the-simulation)
  where some work needs Opus, or Sonnet gets worse, it moved that work up and beat always using Sonnet. We have
  not seen this on real work yet.

Costs are estimated from list prices. Tasks ran one to five times, so small differences are noise.

**Read more**

| Page | What is in it |
|---|---|
| [Where it stands, and what is next](docs/roadmap.md) | What is proven, what is not, and what to improve |
| [Design choices](docs/design.md) | What we considered for each part, what we chose and why |
| [What we learned](docs/findings.md) | Five designs, what failed and why, the simulation, limits |
| [The benchmark](docs/benchmarks.md) | All 32 problems and how each model did |
| [Local models](docs/judges.md) | 16 models compared as the judge: accuracy, speed, memory |
| [Model choice guide](docs/complexity.md) | How it decides, and how to tune it |

## What your computer needs

Claude itself runs online. Only the two small local models run on your machine.

| | Light setup | Full setup |
|---|---|---|
| **Judge** | `qwen3:4b` | `gemma4:e4b` |
| **Memory (RAM)** | 16 GB suggested | 32 GB suggested |
| **Used by both models** | about 4 GB | about 11 GB |
| **Free disk space** | about 3.5 GB | about 10.5 GB |
| **Graphics (GPU)** | Apple M series, or a card with 6 GB or more | Apple M series, or a card with 12 GB or more |

- **Any Apple M-series Mac** has a GPU that Ollama can use. It shares the computer's normal memory, so only the RAM row matters.
- **On Windows or Linux**, check that [Ollama supports your card](https://docs.ollama.com/gpu).
- **Without a GPU, we do not recommend it.** On our fast Mac with the GPU off, `qwen3:4b` took 3 to 4 seconds to judge a short
  prompt instead of 0.4, and over 40 seconds for a long one. The router stops waiting after 20 seconds per question and
  keeps the current model. This includes Intel Macs, where Ollama cannot use the GPU.
- **Ollama needs** macOS 14 or newer, or Windows 10 22H2 or newer.

We measured memory use and speed on one Mac (M5 Max, 48 GB). The suggested RAM and card sizes are our estimates with room to spare, and we
have not tested smaller machines, Windows or Linux. [The measurements](docs/judges.md#with-and-without-a-gpu).

## Quick start

You need Python 3.11 or newer, [Claude Code](https://code.claude.com/docs/en/setup)
and [Ollama](https://ollama.com/download) (running).

You also need [pipx](https://pipx.pypa.io/stable/installation/), which makes `ccr` work in every terminal.

```bash
git clone https://github.com/akshaym-ai/aiprompt-router.git
pipx install ./aiprompt-router
claude-router setup     # downloads two local models and writes the config
```

`setup` picks a judge that fits your machine:

| Your memory | Judge | The judge uses | Risky work found | Complaints noticed |
|---|---|---:|---:|---:|
| 32 GB or more | `gemma4:e4b` | about 10 GB | 25 of 28 | 23 of 24 |
| Less, or `setup --light` | `qwen3:4b` | about 3 GB | 23 of 28 | 16 of 24 |

Then, in any project:

```bash
ccr                     # Claude Code through the router
ccr -p "fix the typo"   # every claude flag works
```

`ccr` starts a private router on a free port and stops it when you exit. Your
normal `claude` command is unchanged. In a session, `/model` shows **Router
(auto)**; pick a specific model there to bypass routing.

If something is off, run `claude-router doctor`.

<details>
<summary>Update or remove it</summary>

```bash
git -C aiprompt-router pull && pipx install --force ./aiprompt-router    # update

pipx uninstall claude-router                                             # remove
ollama rm gemma4:e4b embeddinggemma                                      # its models
rm -r ~/.claude-router                                                   # its config, log and memory
```

</details>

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

## Why two local models?

They do two different jobs, both on your machine:

| | The judge | The memory finder |
|---|---|---|
| **Model** | `gemma4:e4b` | `embeddinggemma` |
| **What it does** | Reads your prompt: is it new work or a complaint, how big, and is it risky? | Turns your prompt into 128 numbers, so similar past tasks can be found |
| **Example** | "add refunds" is normal-sized and risky | "add refunds" is close to "fix the payment bug" from last week |
| **What you get** | Small work can go to a cheap model, and risky work gets checked | The router can use what happened last time on work like this |
| **Without it** | It cannot tell a typo fix from a redesign | It learns only by size, so payment code and page styling look the same |

**Why local?** Your prompt is not sent to an extra online model just to be judged, there is no cost per prompt, and it takes
about 0.2 s.

**Why not one model?** We tried the memory finder alone as the judge. It got only 60 to 74 of 108 sizes right, against
98 for Gemma. It is also small: about 0.7 GB, next to 9.4 GB for the judge. We have not yet measured how much it adds to the
results. [How they work together](docs/complexity.md#how-they-work-together), and
[how we picked them](docs/judges.md).

## What it stores, and why

The first versions remembered nothing, so they made the same mistake again and again. Now the router keeps a short record of
each task, because **that is how it improves**: what kind of work it was, which model did it, whether it worked, and what it
cost.

- **It stays on your machine**, in `~/.claude-router/`.
- **It never holds your prompts, your code or your login.** The 128 numbers do hint at the topic, so keep the file private.
- **It is yours to delete.** Remove `learning.db` and the router starts fresh.

[Exactly what is stored and how each part is used](docs/design.md#what-is-stored-and-why).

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
- We have only used it on a Mac. Linux and Windows are untested.
- API key mode has unit tests but has not been tried against the live API.
- Anthropic does not endorse or audit third-party gateways. Check its terms before
  offering this to others with subscription logins.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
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

**Want to help?** See [what to improve, in order](docs/roadmap.md#what-to-improve-in-order).

## Licence

[MIT](LICENSE). Some benchmark test data comes from other projects and keeps its own licence, listed in
[THIRD_PARTY.md](benchmarks/THIRD_PARTY.md).
