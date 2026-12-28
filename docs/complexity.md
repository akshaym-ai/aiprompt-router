# Choosing the model

There are four ways to pick a model for a new prompt. Set one in
`~/.claude-router/config.toml`:

| Strategy | Idea |
|---|---|
| `learned` (default) | Learn from how past tasks went, and pick the best value |
| `build_review` | Fixed: small work on Haiku, the rest on Sonnet, and Opus reviews complex or risky work |
| `start_cheap` | Fixed: begin on Haiku, and move up when something goes wrong |
| `score` | Rate each prompt from 0 to 1 and match it to a model with cutoffs you set |

How each one did is in [what we learned](findings.md).

Only `learned` uses both local models. The other three use just the judge.

## learned

You do not write rules. Two small local models describe your prompt, and the router uses their answers and your past
results to pick a Claude model.

### What the two local models do

**Neither one picks the Claude model, and neither does your work.** They only describe the prompt.

| | The judge | The memory finder |
|---|---|---|
| **Model** | `gemma4:e4b` | `embeddinggemma` |
| **Question it answers** | What kind of work is this? | What is this work about? |
| **It reads** | The text you typed | The same text |
| **It returns** | Three labels: kind, size, and what a mistake could harm | 128 numbers that describe the topic |
| **Used for** | Whether to choose again, how much a mistake would cost, whether Opus should review | Finding similar past tasks |
| **It runs** | On every prompt you type | Only when the router has to choose a model for new work |
| **Time** | About 0.2 s | About 0.01 s |

Neither sees your files, Claude's answers or the earlier chat. If you paste something very long, the judge gets the start and the
end, and the memory finder gets the start (6,000 characters each).

### How they work together

They never talk to each other. Each one gets your prompt and answers the router, which puts the two answers together:

```mermaid
flowchart TD
    P["Your prompt"] --> J["1. Judge<br/>gemma4:e4b"]
    J -->|"carry on"| K["Keep the current model"]
    J -->|"complaint"| U["Move up one model,<br/>and remember the failure"]
    J -->|"new work:<br/>size and risk"| R["4. Router adds up<br/>the cost of each model"]
    J -->|"new work"| E["2. Memory finder<br/>embeddinggemma"]
    E -->|"128 numbers"| M["3. Similar past tasks<br/>learning.db"]
    M -->|"what worked, price, time"| R
    R -->|"lowest total"| C["Haiku, Sonnet or Opus"]
    C -.->|"did it work?"| M
```

1. **The judge labels the prompt.** It answers two short questions: what kind and size of work is this, and does it touch money, access,
   stored data, live systems, or none of them? Naming the area matters: asked only "is it risky?", it often said yes to work that was just hard. If you said "go ahead", or that something is wrong, the router already knows what to do and the
   memory finder is not needed.
2. **For new work, the memory finder turns the prompt into 128 numbers.** Prompts about similar things get similar numbers.
3. **The router compares those numbers with past tasks**, and sees which models did well on the closest ones. This is plain
   maths, not a third model.
4. **The router adds up the likely cost of each model** and picks the lowest.

This happens once per prompt. The steps that follow, such as reading files and running tests, stay on the same model.

### An example

Real answers from both models:

| You type | The judge says | Closeness to "add refunds to the payment service" |
|---|---|---:|
| add refunds to the payment service | new, normal, risky (money) | |
| fix the bug where customers are charged twice | new, normal, risky (money) | 0.68 |
| fix the typo in the readme title | new, small, not risky | 0.46 |
| change the button colour to blue | new, small, not risky | 0.37 |

- **The judge alone** sees that refunds are risky, but not that they have anything to do with being charged twice.
- **The memory finder alone** sees that those two are related, but not that either is risky.
- **Together:** "this is risky, and here is how each model did on similar work".

The second row used to be taken for a complaint about the last answer. The judge now gets most bug reports right: 21 of 24 on fresh
prompts.

### How the router picks

For each model it adds up:

> price + minutes × `minute_value` + chance of a wrong answer × `failure_cost`

For a normal, not risky task with no history yet, that gives:

| Model | Price | Waiting | Chance of a wrong answer | Total |
|---|---:|---:|---:|---:|
| Haiku | $0.02 | $0.22 | 15% × $5 = $0.75 | $0.98 |
| **Sonnet** | $0.13 | $0.08 | 4% × $5 = $0.20 | **$0.41** |
| Opus | $0.30 | $0.09 | 3% × $5 = $0.15 | $0.54 |

The judge's size and risk set the starting numbers and what a mistake costs. The memory finder brings in similar past work, which
changes the chance, price and time. In a long chat, the router also adds the cost of loading the whole conversation on
another model.

### If one of them is not working

| Not working | What happens |
|---|---|
| The judge | Keeps the current model, or uses Sonnet in a new chat |
| The memory finder | Still chooses, but learns by size only, not by topic |

### What it learns from

Nobody has to give feedback, but it helps:

| What happens | What it concludes |
|---|---|
| The tests it ran passed | Worked |
| You moved on without complaining | Probably worked |
| It finished with failing tests | Probably did not work |
| You say it is wrong, or commands keep failing | Did not work. It also moves up one model right away. |

### Settings and limits

**When you start**, it knows only our benchmark averages: small work goes to Haiku, and most
other work to Sonnet. Opus comes in when Sonnet fails at that kind of work, for some risky work,
and as a reviewer. See what it knows with `claude-router learned`.

**Risky work** (security, payments, live data) counts as an expensive mistake whatever its size.
Unless Opus did the work, a separate Opus subagent checks the result before it finishes and fixes
what is wrong.

```toml
[routing]
strategy = "learned"
failure_cost = 5.0      # dollars a wrong answer costs you, on ordinary work
minute_value = 0.10     # dollars a minute of waiting costs you
explore = 0.02          # 2 in 100 tasks try a neighbouring model, to keep learning
review = true           # Opus checks risky work
```

`failure_cost` is the setting that matters most. A mistake on small work counts for a fifth of it, on
complex work three times, and on risky work five times.

| You want | Change |
|---|---|
| Fewer mistakes | `failure_cost = 10` or more |
| Lower cost | `failure_cost = 2`, `review = false` |
| Less waiting | `minute_value = 0.50` |

**How much it remembers.** The latest 5,000 tasks, with newer ones counting more.
[Why, and what that changes](design.md#how-much-does-it-remember-and-why).

**What is stored.** `~/.claude-router/learning.db` holds numbers, never prompt text. The numbers still
hint at the topic of each prompt, so the file is readable only by you. Delete it to start over.
[What is in it, and why](design.md#what-is-stored-and-why).

**Know the blind spot.** If the answer is wrong and nobody notices, the router learns that it was
right. Say so when something is wrong.

## start_cheap

The local model answers three simple questions about your prompt:

| Question | Effect |
|---|---|
| Is it a new task, a "carry on", or a complaint? | New tasks start on Haiku. "Carry on" keeps the current model. A complaint moves up one model. |
| Is it risky? Passwords, payments, live data | Starts on Sonnet |
| Is it very broad? A whole codebase, system design | Starts on Sonnet |

A few words, such as "password", "refund" and "production", always count as risky,
because the small model misses some of those.

During a task, the router also moves up one model after 3 commands fail in a row.
Commands blocked by a permission prompt do not count.

```toml
[routing]
strategy = "start_cheap"
start = "haiku"                 # where a new task begins
careful = "sonnet"              # where risky or broad work begins
move_up_on_complaint = true
move_up_after_failures = 3      # 0 = never
```

**Safer.** Sonnet solved all 18 tasks for about a third of the cost of Opus, so this
is a good choice when a wrong answer is expensive:

```toml
[routing]
start = "sonnet"
careful = "opus"
```

**Know the blind spot.** If the model is wrong and nothing visibly fails, the router
does not notice. Read the result, and say so if it is wrong: that moves it up.

## score

The original strategy, tested with Llama 3.1 8B. It is kept for comparison and for people who want fixed rules.

### How a prompt is scored

The local model reads the text you typed and returns a few numbers. It does not see
your files, the tool output or the earlier conversation.

| Field | Meaning | Used for |
|---|---|---|
| `complexity` | 0 = trivial, 1 = very hard | Choosing the model |
| `quality` | How clearly the prompt is written | Spotting follow-ups, and `prompt_quality_action` |
| `follow_up` | The prompt only makes sense with the earlier chat | Keeping the current model |

The guide it is given:

| Score | Kind of work |
|---|---|
| 0.0 to 0.3 | Lookups, renames, typo fixes, short factual answers |
| 0.3 to 0.7 | Normal coding: add a feature, write tests, explain code |
| 0.7 to 1.0 | Architecture, tricky algorithms, subtle debugging, large refactors |

See the score and the model for any prompt, without sending it to Claude:

```bash
CLAUDE_ROUTER_STRATEGY=score claude-router route "add a --json flag and a test"
```

### The cutoffs

Each tier says "use this model up to this score". The first tier that fits wins,
and tiers whose model is `off` are skipped. These are the defaults:

```toml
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
```

Raise a cutoff to give that model more work. Lower it to pass work to the next
model up. If you change any tier, list all the tiers you want: your list replaces
the default one. Restart `ccr` to apply it.

### The scores move in steps

The classifier does not use the whole range. On our 60 test prompts it only ever
returned 0.0, 0.3, 0.5, 0.7 and 0.8:

| Label | 0.0 | 0.3 | 0.5 | 0.7 | 0.8 |
|---|---:|---:|---:|---:|---:|
| Easy | 5 | 10 | | | |
| Medium | | | 11 | 4 | |
| Hard | | | | 7 | 8 |

(Follow-ups are left out because they keep the current model.)

So only cutoffs that cross one of those values change anything: 0.72 and 0.78 do
the same thing. The choice that matters most is where 0.7 goes, because it holds
both medium and hard prompts:

| Sonnet cutoff | Medium sent to Opus | Hard sent to Sonnet | Leans towards |
|---:|---:|---:|---|
| 0.75 (default) | 0 of 15 | 7 of 15 | Lower cost |
| 0.65 | 4 of 15 | 0 of 15 | Quality |

### Example setups

**Quality first.** Anything scored 0.7 or more goes to Opus.

```toml
[routing]
strategy = "score"

[[routing.tiers]]
max_complexity = 0.35
model = "haiku"

[[routing.tiers]]
max_complexity = 0.65
model = "sonnet"

[[routing.tiers]]
max_complexity = 1.0
model = "opus"
```

**Lowest cost.** Never use Opus automatically. You can still pick it in `/model`.

```toml
[routing]
strategy = "score"

[[routing.tiers]]
max_complexity = 0.35
model = "haiku"

[[routing.tiers]]
max_complexity = 1.0
model = "sonnet"
```

**No Haiku.** Sonnet for everything except hard prompts.

```toml
[models]
haiku = "off"

[routing]
strategy = "score"
```

**Use Fable for the hardest prompts.** The classifier rarely goes above 0.8, so
turning Fable on is not enough. Opus has to stop at 0.8. Expect it to be rare.

```toml
[models]
fable = "latest"

[routing]
strategy = "score"

[[routing.tiers]]
max_complexity = 0.35
model = "haiku"

[[routing.tiers]]
max_complexity = 0.75
model = "sonnet"

[[routing.tiers]]
max_complexity = 0.80
model = "opus"

[[routing.tiers]]
max_complexity = 1.0
model = "fable"
```

### When the score is not the whole story

With sticky routing on, the score is a request, not an order. A lower score moves
an ongoing chat to a cheaper model only if that pays for itself within `horizon`
requests, because the new model has to cache the whole conversation again.

```toml
[sticky]
horizon = 10     # higher = switches down more readily
```

The `reason` field in `~/.claude-router/decisions.jsonl` explains each choice.

### Tune it on your own prompts

1. Use `ccr` normally, and write down prompts that went to the wrong model and
   the label you would give them.
2. Add them to `benchmarks/prompts.json` under `easy`, `medium`, `hard` or
   `follow_up`.
3. Run `python benchmarks/classifier.py`. It uses your config and prints the scores,
   the picks and every miss.
4. Move a cutoff, or try another Ollama model, and run it again.

```toml
[ollama]
model = "llama3.1:8b"      # what these cutoffs were tuned with; the default is now gemma4:e4b
```

A different classifier will use different steps, so check its scores before you
trust the old cutoffs.
