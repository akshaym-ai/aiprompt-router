# What we learned

Everything we tried, including what did not work. Costs are estimated from list prices. See also [the design choices](design.md) and [what is next](roadmap.md).

- [In short](#in-short)
- [Results on 32 real tasks](#results-on-32-real-tasks)
- [How the design changed](#how-the-design-changed)
- [What makes the learned router work](#what-makes-the-learned-router-work)
- [The simulation](#the-simulation)
- [Things we tried and dropped](#things-we-tried-and-dropped)
- [What this does not show](#what-this-does-not-show)
- [Mistakes in our own testing](#mistakes-in-our-own-testing)

## In short

1. **The router costs 58% less than always using Opus** and is about a quarter faster. The current version solved all 32
   tasks in both passes.
2. **Against plain Sonnet 5.6 it is about even.** It solved slightly more (32.0 against 31.6) and cost about 10% more, all of it for
   Opus reviews of risky work. The gap in tasks solved could be chance.
3. **So why route?** Because "Sonnet is enough" is true today, for these tasks. When some work needs Opus, or a
   model gets worse, a fixed choice does not notice. In simulation the router did. We have not yet seen
   that happen on real work.
4. **Haiku is far stronger than we expected, and not always the cheapest.** It solved every small and ordinary
   task for a few cents at most. On the longest ones it was slow, and once cost more than Sonnet.
5. **A small local model is a good enough judge.** No online model is needed.

## Results on 32 real tasks

From a typo fix to a full HTML parser, each checked by hidden tests. Every run is a real Claude Code session.
Tasks we ran more than once are averaged first, so they do not count more.

| Setup | Solved, on average | Total cost | Total time | Runs |
|---|---:|---:|---:|---:|
| Always Haiku | 30.2 of 32 | $2.82 | 134 min | 38 |
| Always Sonnet | 31.6 of 32 | $7.82 | 68 min | 100 |
| Always Opus | 32.0 of 32 | $20.52 | 96 min | 36 |
| Router v0.2.0 | 31.0 of 32 | $8.58 | 69 min | 64 |
| **Router v0.3.0** | 32.0 of 32 | $8.60 | 72 min | 64 |

Every task and result is in [the benchmark](benchmarks.md).

**How v0.2.0 split its 64 runs:** 45 on Sonnet alone, 10 on Haiku alone, and 9 on Sonnet with an Opus review.
It never started a task on Opus, because nothing here showed that it should.

**v0.3.0 solved all 64.** It used Sonnet alone for 50 runs, Haiku alone for 8, and Sonnet with an Opus review for 6: the same three tasks
in both passes, two about money and one about saved data. Those reviews cost about $0.97 a pass. Without them v0.3.0 would have cost
about $7.64, a little less than Sonnet.

**v0.2.0's two misses** were both on Sonnet, in the first pass: one wrong example out of 652 in the CommonMark
parser, and one polynomial solver that ran out of time. We repeated those two tasks on each model alone:

| Task | Haiku | Sonnet | Opus |
|---|---:|---:|---:|
| 11 Factor polynomials | 4 of 4 | 3 of 5 | 3 of 3 |
| 17 CommonMark parser | 1 of 4 | 4 of 4 | 3 of 3 |

Sonnet sometimes misses on its own, so this was chance as much as routing. One run per task is not enough to
judge hard work, and our first benchmark made that mistake.

**The Opus reviews** cost $3.27 of v0.2.0's $17.17. In four of the five reviews we read, Opus reported and
fixed something our hidden tests do not check, such as a warehouse function that changed stock without
taking the lock. We did not confirm each fix ourselves.

### Price and time by size of work

Averages over the recorded runs that finished in time, before the final passes. The router starts from these numbers.

| Work | Haiku | Sonnet | Opus |
|---|---:|---:|---:|
| Small | $0.005, 11 s | $0.064, 8 s | $0.145, 11 s |
| Normal | $0.018, 130 s | $0.133, 48 s | $0.296, 54 s |
| Complex | $0.099, 251 s | $0.407, 166 s | $1.185, 216 s |

Two surprises:

- **Opus is not slower.** On everyday tasks it took about as long as the others.
- **Cheap tokens can add up.** On the HTML parser Haiku took 18 minutes and $1.34. Sonnet took 7 minutes and
  $1.08.

## How the design changed

We built five versions. Each one fixed a problem we found in the one before.

| Version | In simple words | What worked | What didn't work |
|---|---|---|---|
| 1. `score` | Rate how hard the prompt sounds, then pick a model | Solved all 18 tasks | Saved no money |
| 2. `start_cheap` | Start on Haiku, move up when something breaks | Very cheap | Missed a mistake that nobody noticed |
| 3. Opus plans | Opus makes the plan, Sonnet writes the code | Solved the task | Cost more than Opus alone |
| 4. `build_review` | Sonnet writes the code, Opus checks it | Solved the task for less than Opus alone | Still a fixed rule, so it could not learn |
| 5. `learned` (now) | Look at what worked before and pick the best value | 58% cheaper than always Opus | About even with plain Sonnet |

### 1. Rate how hard the prompt sounds

**The idea:** a local model gives each prompt a score from 0 (easy) to 1 (hard). Easy work goes to Haiku, normal work to
Sonnet and hard work to Opus.

**What worked:** it solved all 18 tasks we had at the time.

**What didn't work:** it saved nothing. The 18 tasks cost $9.11 with this router, and $9.01 with Opus alone. It sent 12 of
them to Opus and none to Haiku. Haiku alone could solve 17 of the 18.

**What we learned:** "how hard does this sound?" is the wrong question. The right one is "what is the cheapest model
that will get this right?"

### 2. Start cheap, move up when something breaks

**The idea:** don't guess. Start most work on Haiku, and move to a stronger model if commands keep failing or you say it
is wrong.

**What worked:** the same 18 tasks cost only $0.73.

**What didn't work:** it solved 17 of the 18, and did not notice the one it got wrong. Haiku's CommonMark parser failed 6
of 652 examples, but nothing crashed, so the router thought all was well.

**What we learned:** some mistakes are silent. Waiting for something to break is not enough.

### 3. Let Opus plan and Sonnet build

**The idea:** use Opus only for the thinking, and let Sonnet do the typing.

**What worked:** it solved the billing task we tried it on.

**What didn't work:** it cost $1.08, while Opus doing everything cost $0.88. Opus still did most of the
work, and every change of model had to load the whole chat again.

**What we learned:** switching models in the middle of a chat is expensive.

### 4. Let Sonnet build and Opus check

**The idea:** turn it around. Sonnet does the work, then Opus checks it in a separate, short chat, so the long one is
not loaded again.

**What worked:** it solved the same billing task for $0.72, less than Opus alone.

**What didn't work:** it was still a rule we wrote by hand. If Sonnet got worse, or your work was different from ours, it
would keep making the same choice.

**What we learned:** checking is worth keeping for risky work, but the router has to learn the rest by itself.

### 5. Learn from what happened

**The idea:** remember how each task went. For a new prompt, find similar past work and pick the best model from that.

**What didn't work at first:** we told it to pick a model "close enough to the best". It slowly moved to Opus for
everything, because a stronger model nearly always looks a little better.

**How we fixed it:** we put everything in dollars: the price, the time you wait, and what a wrong answer would cost you. The
lowest total wins. Now Opus has to be worth its price.

**Why it needs history:** one result can be luck. With enough of them, the router can tell "Sonnet is bad at this kind of work" from
"Sonnet had one bad day". It uses the latest 5,000 tasks, and newer ones count more.
[How much it remembers, and why](design.md#how-much-does-it-remember-and-why).

**What works now:** on our 32 tasks it cost 58% less than always using Opus and was about a quarter faster. It really mixes
models, and moves up when one struggles.

**What still doesn't work:** it is only about even with plain Sonnet, and it learns the wrong thing when nobody notices
a mistake. [What we plan to do about it](roadmap.md#what-to-improve-in-order).

### v0.3.0: fixing the learned router

Three problems showed up after v0.2.0. None was visible in the first benchmark, because it had no complaints in it and we had
checked the judge mostly on prompts we already knew.

| Problem | v0.2.0 | v0.3.0 |
|---|---:|---:|
| Next 300 normal tasks sent to Opus after one early complaint (Sonnet was fine) | 98% | 4% |
| Bug reports taken for complaints, 24 fresh prompts | 21 | 3 |
| Risky work found, 28 fresh prompts | 15 | 25 |
| Harmless work called risky, 28 fresh prompts | 0 | 0 |

- **One complaint changed everything.** The router's starting averages counted as much as 10 tasks, so one failure outweighed them.
  Now they count as much as 60.
- **"Fix the bug where customers are charged twice" was taken for a complaint about the last answer.** The judge is now told that a
  bug in your product is new work.
- **The judge mixed up hard and risky.** It is now asked a second question: does this work touch money, access, stored data, live
  systems, or none of them? That adds under 0.1 s.

**What we tried for v0.3.0 and dropped:**

| Idea | Result |
|---|---|
| Decide about the review from the finished code, not the prompt | Found 11 of 12 risky changes, but also flagged a thumbnail cache, a guide to deploying and a Markdown parser |
| Ask "what is the worst that could happen?" | Called far too much risky, even "what's the default port for redis" |
| Let one model's results also count for the others | Cured the overreaction, but made routing worse overall |

### Next: can a cheaper model do the reviews, and what needs Opus?

Reviews are the whole price gap to Sonnet, so we tested whether Sonnet could do them. Each reviewer started fresh, got the router's own
instructions, and was not told whether anything was wrong.

| What was reviewed | Sonnet | Opus |
|---|---:|---:|
| Finished code with one mistake planted by us, repaired | 13 of 13 | 13 of 13 |
| Correct code, still correct afterwards | 3 of 3 | 3 of 3 |
| Cost of those 16 reviews | $4.02 | $7.33 |
| Two Haiku projects with real mistakes, repaired | **1 of 2** | **2 of 2** |
| Cost of those two reviews | $1.96 | $4.43 |

- **Planted mistakes were too easy to show a difference.** Real ones did: Sonnet left 6 of 652 Markdown examples wrong, where Opus
  got them all right.
- **So Opus stays the reviewer.** Two projects are little proof, but reviews are for risky work, where a miss costs most.
  `reviewer = "sonnet"` is there if you prefer the lower price. In the real router it cut three reviewed tasks from $1.94 to $1.55.

**Then we looked for work that needs Opus**, with five harder tasks: three vague requests on a helpdesk app with house rules, telling
nasty graphs apart, and an SQL engine that must match SQLite. One run each:

| | Haiku | Sonnet | Opus |
|---|---:|---:|---:|
| Solved | 4 of 5 | 5 of 5 | 5 of 5 |
| Cost | $0.75 | $3.71 | $9.06 |
| Time | 34 min | 27 min | 47 min |

We still have not found any.

**What didn't work: let Haiku build and Sonnet check.** On big tasks the check costs as much as the work. The SQL engine came to $1.98
that way, against $1.85 for Sonnet alone. The Markdown parser cost more too, and was still wrong.

**The surprise is how good Haiku is.** All our runs of Haiku and Sonnet alone, by level:

| Level | Haiku solved | Sonnet solved | Haiku, one pass | Sonnet, one pass |
|---|---:|---:|---:|---:|
| Easy, medium and hard (27 tasks) | 30 of 30 | 81 of 83 | $0.82, 62 min | $3.95, 38 min |
| Very hard (5 tasks) | 4 of 8 | 17 of 17 | $2.00, 72 min | $3.88, 29 min |
| The five new ones | 4 of 5 | 5 of 5 | $0.75, 34 min | $3.71, 27 min |

On paper, Haiku for all but the very hard tasks would solve the first 32 for about $4.70 in 91 minutes, against $7.82 in 68 for Sonnet. We
have **not** run that. Most of Haiku's tasks were run once, we picked the split after seeing the results, and the judge
cannot yet tell hard from very hard.

## What makes the learned router work

How it chooses is in the [model choice guide](complexity.md#learned). These details made the difference:

- **Count a wrong answer as a cost**, in dollars, next to price and waiting time.
- **Mistakes on small work are cheap.** Without scaling by size, typo fixes went to Sonnet.
- **Silence must count nearly as much as a complaint.** Otherwise every model we use looks worse than one we have
  never tried, and work drifts upwards.
- **Judge similarity relative to other prompts.** Two unrelated coding requests already look 54% alike to
  EmbeddingGemma, so a fixed cutoff treats everything as similar.
- **Tell the embedding model what you want.** One prefix raised how often the nearest prompt was the same kind of work
  from 27% to 59%. [Details](judges.md#the-embedding-model).
- **Count the cost of switching.** With 80,000 tokens of chat, moving from Sonnet to Opus costs about $0.45
  extra before any work is done.
- **Let old results fade.** Models and code change.

A decision takes about 0.2 s, nearly all of it the judge. The learning part takes 16 ms with 5,000 past tasks.

**It does climb.** In a staged session (`python benchmarks/move_up.py`), two complaints moved one chat from Haiku to
Sonnet to Opus, and the next small question went back to Haiku. All of it was remembered.

## The simulation

Real runs are too slow and expensive to show learning over months, so we also built simulated worlds: 24 kinds of
work, 3,000 tasks, and a hidden success rate for each model. The router sees only what it would see in real life:
half of all mistakes go unnoticed, some complaints are wrong, and the judge makes mistakes.

Settings were chosen on one set of worlds. These results are from 24 others. "Total" is price, plus $0.10
per minute, plus $5 for a wrong answer on ordinary work (less for small work, more for complex). Lower is better.

| World | Haiku | Sonnet | Opus | Fixed rule | **Learned** | Perfect |
|---|---:|---:|---:|---:|---:|---:|
| Haiku is strong | $0.81 | $0.56 | $0.97 | $0.55 | **$0.58** | $0.53 |
| Sonnet is enough | $2.03 | $0.72 | $1.14 | $0.73 | **$0.82** | $0.70 |
| Some work needs Opus | $2.94 | $1.41 | $1.21 | $1.45 | **$1.28** | $0.85 |
| Sonnet gets worse halfway | $3.00 | $1.46 | $1.21 | $1.51 | **$1.31** | $0.87 |
| **Average** | $2.20 | $1.04 | $1.13 | $1.06 | **$1.00** | $0.74 |

- **The router was never the best in any one world, and had the best average.** You do not know which world you are
  in, and that is what it is for. The lead over Sonnet is only about 4%.
- **It moved to where the work was.** It used Opus for 6% of tasks in the first world and 29% in the last.
- **There is a lot of room left.** "Perfect" knows every hidden rate, so nobody can reach it, but the gap
  is large. The limit is how much a prompt's wording tells you, not the maths.

**Caution:** an earlier, easier simulation made the router look better. Its prompts were too easy to tell apart.
We made them as alike as real ones, and much of the lead went away.

## Things we tried and dropped

| Idea | Result |
|---|---|
| A small model trained on all past tasks at once, instead of looking up similar ones | 0.94 against 0.95: within noise, and more complex |
| Opus checks 10 to 25% of finished work at random, to catch quiet mistakes | Cost more than it saved |
| Counting "the reviewer changed something" as a failure | Not built. Reviewers nearly always find something, so it would teach that every model fails |
| Clearer wording of "risky" for the judge | No clear gain |
| Exploring more often (5%) | Worse |
| Planning on Opus before building | More expensive than Opus alone |

## What this does not show

- **Few runs.** Most tasks ran once or twice per setup. Differences of one task or about a dollar are noise.
- **The second pass had an advantage.** The router had already seen those exact 32 prompts. Its choices
  barely changed, though, so we do not credit learning for the better score.
- **No real task needed Opus.** Until we find some, the case for routing to Opus rests on the simulation.
- **Clear, self-contained tasks.** Real work has vague requests, large codebases and long chats.
- **Well-known problems.** Many have public solutions the models may have seen.
- **Times are rough.** Tasks 1 to 18 on single models ran on a laptop that overheated.
- **The simulation is our own invention.** Its success rates are guesses, apart from the first world, which is
  roughly based on our results.

## Mistakes in our own testing

- **Three of our newest hidden tests were unfair, always to Sonnet or Haiku.** One read the mailbox before a mail sent in the background had
  arrived, one expected an erased person's words to stay in stored mails, and one insisted on a title the request did not
  clearly ask for. We read every failure, loosened those tests for all models and checked the saved code again. The first
  verdicts are kept in the result files as `first_check`.
- Test programs started by the models kept running after their session ended and overheated the laptop. The runner
  now stops them.
- Several hidden tests were unfair at first, checking things the prompt never asked for. Running a known-good
  solution against each test caught them.
- We drew conclusions from single runs, and from a simulation that was too easy.
- In our first fixed-review runs the reviewer was Sonnet, not Opus, because the builder reworded our note. The
  router now recognises the reviewer by timing too.
- An independent code review found eight real bugs in the finished router. The worst: a locked memory file could
  fail your prompt, complaining about complex work could move you to a *weaker* model, and an outage counted as a
  success. All are fixed and tested. The benchmark runs above are from before those fixes.
