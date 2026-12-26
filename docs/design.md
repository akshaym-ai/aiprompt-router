# Design choices

What we considered for each part of the router, what we chose and why. The numbers come from
[what we learned](findings.md), [the benchmark](benchmarks.md) and [local models](judges.md).

| Question | We chose |
|---|---|
| [Where does the router sit?](#where-does-the-router-sit) | A small proxy on your machine, started by `ccr` |
| [How often does it choose?](#how-often-does-it-choose) | Once per prompt |
| [Who judges the prompt?](#who-judges-the-prompt) | Two small local models |
| [What does the judge answer?](#what-does-the-judge-answer) | New, "carry on" or complaint? What size? Risky? |
| [How is the model chosen?](#how-is-the-model-chosen) | Lowest expected total cost, learned from past work |
| [How does it know what worked?](#how-does-it-know-what-worked) | Test results, failing commands and complaints |
| [When is Opus used?](#when-is-opus-used) | When it is the best value, when others get stuck, and to review risky work |
| [How much does it remember, and why?](#how-much-does-it-remember-and-why) | The latest 5,000 tasks, with newer ones counting more |
| [What is stored, and why?](#what-is-stored-and-why) | Numbers only, on your machine |
| [What if something breaks?](#what-if-something-breaks) | Your prompt still goes through |

## Where does the router sit?

| Option | For | Against |
|---|---|---|
| **A local proxy (chosen)** | Claude Code stays as it is, with all its features and your existing login | Claude Code turns off Remote Control behind a proxy |
| Our own coding tool | Full control | We would have to rebuild and maintain everything Claude Code does |
| A shared server | One place to manage a team | Needs accounts, hosting and trust. Too much for a first version |

`ccr` starts a private proxy and stops it when you exit. Your normal `claude` command is not touched, so
going back is as easy as not typing `ccr`.

## How often does it choose?

| Option | For | Against |
|---|---|---|
| **Once per prompt (chosen)** | Keeps the cached conversation and the model's own reasoning | An early wrong pick lasts until something shows it |
| Every request | Could use a cheap model for easy steps | Each switch loads the whole chat again, and every step waits for the judge |
| Once per session | Simplest | A session mixes tiny and huge tasks |

There is one exception: after 3 failing commands in a row, it moves up in the middle of a task.
More in the [README](../README.md#sticky-routing-and-why-it-is-on).

## Who judges the prompt?

| Option | For | Against |
|---|---|---|
| **A local chat model plus a local embedding model (chosen)** | Private, free per prompt, about 0.1 s | Uses 3 to 10 GB of memory |
| An online model such as Haiku | No local memory needed | Every prompt depends on one more online call |
| Embeddings alone | About 25 ms | Got only 60 to 74 of 108 sizes right |
| A word list alone | Instant | Cannot tell a small job from a big one. We use one only as a backstop for risky words |

We compared 13 chat models and 3 embedding models. `gemma4:e4b` won because it found all 18 risky
prompts and is fast.

## What does the judge answer?

**First try: a score from 0 to 1.** It cost as much as always using Opus ($9.11 against $9.01 on 18
tasks). "How hard does this sound?" is a different question from "which model can do it?"

**Now: three plain questions.** Is it new work, a "carry on" or a complaint? Is it small, normal or
complex? Is it risky? Small models answer these reliably, and the judge never picks the model itself.

## How is the model chosen?

| Option | What happened |
|---|---|
| Fixed cutoffs on a score | As expensive as always Opus |
| Always start on Haiku, move up on trouble | $0.73 on 18 tasks, but missed one and never noticed |
| Fixed rule: Sonnet builds, Opus reviews | Worked, but cannot change when models or your work change |
| Learned: cheapest model "close enough to the best" | Drifted to Opus and overspent |
| Learned: one model trained on all past tasks | No better than looking up similar tasks, and more complex |
| **Learned: lowest expected total cost (chosen)** | Best average in simulation. 58% cheaper than Opus on real tasks |

The total is price, plus waiting time, plus the chance of a wrong answer times what it costs you. Everything is
in dollars, so there is one trade-off to explain and two numbers to tune. Before it has any
history, it starts from our benchmark averages.

**The price of this choice:** learning needs a history, and one person's grows slowly. The simulation ran
for 3,000 tasks.

## How does it know what worked?

| Signal | Used? | Why |
|---|---|---|
| Tests pass or fail | Yes | The clearest sign we can see |
| Commands keep failing | Yes | The model is probably stuck |
| You say it is wrong | Yes | Strong, though sometimes it is a new bug report |
| You move on without complaining | Yes | Weak on its own. Ignoring it made every model we use look bad |
| You rate each answer | No | Extra work for you, and we expect people to stop doing it |
| Opus checks random finished work | No | In simulation it cost more than it saved |
| The reviewer changed something | No | Reviewers nearly always change something |
| The change was kept, reverted or merged | Not yet | Promising. See [the roadmap](roadmap.md) |

**This is the weakest part of the design.** A wrong answer that nobody notices is counted as right.

## When is Opus used?

| Option | What happened |
|---|---|
| Opus plans, Sonnet builds | $1.08, against $0.88 for Opus doing it all on one task. Dropped |
| **Sonnet builds, a fresh Opus subagent reviews (chosen, for risky work)** | $0.72 on the same task. Starts with a small context, so it is cheaper than switching the whole chat |
| **Move up when a model gets stuck (chosen)** | Haiku to Sonnet to Opus, one step at a time, and it remembers |
| **Start on Opus when it is the best value (chosen)** | Happens for some risky work, or once Sonnet has failed at similar work |

## How much does it remember, and why?

**It uses your latest 5,000 tasks.** One task is one new request, with all the steps it took. "Yes, go ahead" is not
counted as a new one.

**Newer tasks count more.** After 1,000 newer tasks, an old one counts half. After 5,000, it hardly counts. At 20 tasks a day,
1,000 tasks is about 50 working days. Models improve and your code changes, so old results should not decide forever.

**It takes little space:** about 4 MB for 5,000 tasks. It is kept when you close `ccr`. Tasks older than the latest
5,000 are no longer used, but they stay in the file until you delete it.

**Why it is useful.** Without history, every prompt would be a fresh guess. With it, the router can:

- **Learn from its mistakes.** If Sonnet failed at your payment code, similar work can go to Opus next time.
- **Save money.** If Haiku keeps getting something right, there is no reason to pay for more.
- **Fit your work.** Our averages are only the starting point. Your own results take over.
- **Stay calm.** With enough history, one bad answer changes similar work and leaves the rest alone.

We checked that last point. Sonnet did a number of normal tasks well, then failed one. Where did the next task go?

| Good tasks before the failure | Similar work moved to Opus | Unrelated work moved to Opus |
|---:|---:|---:|
| 0 | 100% | 100% |
| 10 | 86% | 47% |
| 50 | 50% | 1% |
| 200 | 36% | 0% |

**The weak spot is the start.** With no history, one complaint sends all normal work to Opus. It also stays there: in our test,
98% of the next 300 tasks used Opus, even though Sonnet would have got them right. The router rarely retries the cheaper
model, so it does not find out. [Fixing this is on the roadmap](roadmap.md#5-learn-faster). Until then, if it gets stuck
on Opus, delete `~/.claude-router/learning.db` to start over.

## What is stored, and why?

**Why we started storing data.** The first four versions kept only a log and never learned from it. If Sonnet failed at
something on Monday, they would send the same work to Sonnet on Tuesday. To improve, the router has to
remember what happened, so version 5 keeps a record of each task.

**The memory**, `~/.claude-router/learning.db`, is what it learns from:

| What it keeps | How that helps |
|---|---|
| 128 numbers describing the topic | Finds similar past work |
| Size, and whether it was risky | Compares like with like |
| Which model did it | Knows who gets the credit or the blame |
| Whether it worked, how sure we are, and the sign we saw (such as "tests passed") | Estimates each model's chance of getting it right |
| Cost and time | Estimates what each model will cost you next time |
| When it happened | Lets old results fade |
| What it expected, and whether it was an experiment | For checking its guesses later. Not used to choose |

**The log**, `~/.claude-router/decisions.jsonl`, is for you. It has one line per request with the model, the reason, tokens, cost
and delay. The router does not learn from it.

**What is never stored:** your prompts, Claude's answers, your code, or your login. Nothing is sent to us or anyone else. The
128 numbers still hint at the topic, so `learning.db` is readable only by your user account.

Sharing across a team would help it learn faster. We left it out until there is a good answer for privacy.

## What if something breaks?

The router should never be the reason you cannot work:

- **The local model is down:** it keeps the current model, or uses Sonnet in a new chat.
- **The memory file is locked or damaged:** it carries on without it.
- **Anthropic has an outage:** you see the real error, and nothing is learned from it.
- **You pick a model yourself in `/model`:** the router stays out of the way.
