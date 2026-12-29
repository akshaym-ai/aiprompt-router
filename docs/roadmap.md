# Where it stands, and what is next

**In one line:** it works, it clearly saves money against always using Opus, and it is
about even with always using Sonnet.

## Where it stands

| Claim | Evidence | How sure are we? |
|---|---|---|
| Cheaper than always Opus | 58% less on 32 real tasks, 32.0 solved by both | Good, for tasks like these |
| Faster than always Opus | 72 minutes against 96 | Fair. Times were noisy |
| Better than always Sonnet | 32.0 solved for $8.60, against 31.6 for $7.82. The gap could be chance | Not shown |
| Adapts when models or work change | Simulation only, about 4% better than Sonnet on average | Weak |
| Moves up when a model struggles | Staged sessions went from Haiku to Sonnet to Opus | Good |
| Local judging is good enough | 162 labelled prompts on 16 models, then 124 fresh ones | Good, though the labels are ours |
| Opus reviews catch real problems | 4 of 5 reviews read reported a fix our tests did not cover | Weak. We did not confirm each one |

**Should you use it?**

- **You mostly use Opus, or a pricier model such as Fable or Mythos:** yes, try it. This is where it saves money. We
  measured the saving against Opus only. Fable's list price is twice as high, so there is more to save, but
  we have not compared quality.
- **You mostly use Sonnet:** do not expect savings. You pay about 10% more, and get Opus reviews on risky work.
- **You only care about the lowest price:** Haiku did very well on small and ordinary tasks.

## How it is tested

| Kind | What it covers | Cost to run |
|---|---|---|
| 188 automated tests | Choosing, learning, moving up, reviews, privacy, logins, broken files, outages, setup, and the examples in these docs | Free, seconds |
| [32 coding tasks](benchmarks.md) | Real Claude Code sessions checked by hidden tests | About $8 of usage per pass |
| [Simulation](findings.md#the-simulation) | 3,000 tasks in worlds where different models are best | Free |
| [Judge comparison](judges.md) | Size, risk, speed and memory of local models | Free, but large downloads |
| Staged sessions | Moving up and back down in one real chat | Under a dollar |

**Not tested:**

- Linux and Windows. We have only used a Mac.
- API key login against the live API. It has automated tests only.
- Long chats, vague requests and large codebases.
- Many people using it, or anyone using it for weeks.

## What to improve, in order

### 1. Prove it on real work

Everything else depends on this. Use the router on some days and plain Sonnet on others, for a few weeks, and
compare cost, time and how often the work had to be redone.

**Done when** we can say, with real numbers, who should use it and who should not.

### 2. Know when an answer was wrong

The router only learns what it can see. Ideas:

- Notice whether a change was kept, reverted or merged.
- Listen for doubt. Haiku once said its answer rested on "weak evidence", and the router ignored it.
- Tell a busy server from a model that is stuck, so it does not move up for nothing.

**Done when** fewer wrong answers are recorded as right.

### 3. Use Haiku where it is good enough

Haiku solved all 30 runs of our easy, medium and hard tasks for about a fifth of Sonnet's price, and failed half of the very hard
ones. The router gives it little of that work today. We need to:

- Run Haiku several times on those tasks, because most were run once.
- Teach the judge to tell hard from very hard, such as a whole parser written from a standard.
- Let people say how much waiting is worth. Haiku takes longer, and `minute_value` already decides that trade.

**Done when** the router solves as many tasks as plain Sonnet for clearly less money, on tasks we did not use to tune it.

### 4. Find work that needs Opus

Sonnet solved every one of our 37 tasks at least once, including five we made harder on purpose. The only place Opus did better was
[repairing real mistakes in a review](findings.md#next-can-a-cheaper-model-do-the-reviews-and-what-needs-opus), on two projects. Large codebases and long chats are still to be tried.

**Done when** several tasks fail on Sonnet and pass on Opus, more than once.

### 5. Learn faster

v0.3.0 no longer overreacts to one early complaint, but three in a row on a new install still send everything to Opus.
[Details](design.md#how-much-does-it-remember-and-why).

The simulation shows a lot of room: $1.00 per task against a perfect $0.74. Ideas: look at the project as well as
the prompt, and let people choose to share results without sharing topics.

### 6. Make it easy for everyone

- Try it on Linux and Windows.
- Run the tests automatically on every change.
- Publish it as a package, so there is nothing to clone.
- Remember open chats after a restart.
- Support other coding tools and other companies' models. Today it is Claude only.

## How to help

The most useful thing is a prompt that went to the wrong model. Remove anything private, then open an issue with the
prompt, the model it got, the model it needed, and what went wrong.
