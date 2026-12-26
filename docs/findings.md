# What we learned

26 December 2026. Written the night the first design failed its test, so the next one
starts from evidence.

## In short

1. **Rating a prompt's difficulty from its wording did not work.** That router cost
   $9.11 on 18 tasks. Always using Opus cost $9.01.
2. **Haiku 5.5 is much stronger than we assumed.** It solved 17 of 18, including
   planarity testing, weighted matching and polynomial factoring.
3. **Sonnet 5.6 was the safest good value.** It solved all 18 for $2.92, about a
   third of the cost of Opus.
4. **The new router is cheap but unproven.** It cost $0.73, but stayed on Haiku the
   whole time. Moving up works in staged sessions, but we have not shown that it
   improves results.

| Setup | Solved | Cost |
|---|---:|---:|
| Always Haiku | 17 of 18 | $0.85 |
| New router (`start_cheap`) | 17 of 18 | $0.73 |
| Always Sonnet | 18 of 18 | $2.92 |
| Always Opus | 18 of 18 | $9.01 |
| Old router (`score`) | 18 of 18 | $9.11 |

The gap between $0.73 and $0.85 is chance: both used only Haiku. Every problem and
result is in [the benchmark](benchmarks.md).

## Why scoring failed

- **It asked the wrong question.** "How hard does this sound?" is not "what is the
  cheapest model that will get this right?" A one-line pagination fix scored 0.70,
  probably because it reads like debugging.
- **We checked it against our own opinion.** It matched our labels on 52 of 60
  prompts, which looked good. But we had labelled as "hard" work that Haiku can do.
- **Our first cost test hid the problem.** It showed 38% saved against always Opus.
  That was true, but always Sonnet was cheaper still, and we had not tried Haiku.
- **Haiku's price changes the maths.** Its token prices are about 20 times lower than
  Sonnet's, so trying it first costs little even when it fails.

On the same six-prompt session, with all hidden checks passing in every run:

| Setup | Average cost |
|---|---:|
| Always Opus | $0.51 |
| Old router | $0.31 |
| Always Sonnet | $0.19 |
| New router | $0.02 |

## The one failure, and why it matters

Task 17 asks for a complete CommonMark parser, from memory. Haiku got 651 of 652
examples right in one run and 646 in the other. Sonnet and Opus got all of them.

No command failed, so the new router saw no reason to move up. **It can spot loud
failures, not quiet ones.** Haiku did say so itself, though. In its final message it
wrote that it could not check the official examples and that passing its own tests was
"weak evidence". That is a signal the router ignores today.

## What this does not show

- **One run per task.** Small differences are noise.
- **Clear, self-contained tasks.** Real work has vague requests, large codebases and
  long chats. Haiku may do worse there, and we have not tested it.
- **Well-known problems.** Many have published solutions the models may have learned.
- **No reliable timings.** The laptop overheated during the runs. In the parts that
  were not affected, Haiku was often slower than Sonnet on hard tasks.
- **Whether moving up helps.** The switching works, as shown below, but no benchmark
  task triggered it.

## Does it really climb to Opus?

Yes, when pushed. We staged three real Claude Code sessions
(`python benchmarks/move_up.py`), one run each:

| Session | Models used | Cost |
|---|---|---:|
| Two complaints in a row | Haiku → Sonnet → Opus, then Haiku for the next new task | $0.22 |
| A command that fails eight times | Haiku → Sonnet → Opus | $0.26 |
| Password hashing, then a complaint | Sonnet → Opus | $0.29 |

They also showed two ways it wastes money:

- **It believes every complaint.** Ours were made up, and the code was already right.
  It still moved up.
- **It cannot tell whose fault a failure is.** The failing command was a "busy
  server", which no model can fix. It still climbed to Opus.

## Which local model should judge prompts?

We asked five local models the same question: is this small, normal or complex work?
`python benchmarks/judges.py` runs it, free and offline.

| Judge | Size, 36 new prompts | Size, 18 tasks | New task seen as new | Risky work spotted | Typical delay |
|---|---:|---:|---:|---:|---:|
| **Gemma 4 E4B** | 33 | 8 | 47 of 54 | **6 of 6** | **107 ms** |
| Qwen3.5 9B | **34** | 8 | 43 of 54 | 5 of 6 | 206 ms |
| Llama 3.1 8B (used today) | 27 | 7 | 53 of 54 | 4 of 6 | 311 ms |
| EmbeddingGemma | 25 | 7 | 53 of 54 | not tested | 22 ms |
| Qwen3.5 4B | 24 | 11 | **54 of 54** | 5 of 6 | 236 ms |

- **Gemma 4 E4B is our pick**, though the router does not use it yet.
- **No chat model called a complex task small.** EmbeddingGemma did once.
- **Every chat model rated most of our medium tasks as complex.** The labels are our
  own opinion, and those tasks do sound hard.
- **Gemma mistakes some bug reports for complaints**, such as "the button says Sumbit,
  fix it". That would start too high, not too low.

The prompts were written and labelled by us before any model saw them. It is a small
test, so a difference of one or two prompts means little.

## Ideas for the redesign

1. **Listen for doubt.** If the final answer says "could not verify" or "not tested",
   offer to have Sonnet review it.
2. **Check, do not guess.** Have Sonnet review Haiku's finished work on tasks that
   matter. On task 17 even Haiku plus a full Sonnet attempt would have cost less than
   half of Opus.
3. **Question whether we need Llama.** The router's biggest win came from its default,
   not from classification. A few rules might replace a 5 GB download.
4. **Decide what Opus is for.** Nothing here needed it. We need tasks that do.
5. **Move up only when a better model could help.** A busy server or a missing tool is
   not a reason.
6. **Test real work.** Multi-file projects, vague requests and long sessions, several
   runs each, and always include Haiku and Sonnet alone. A router has to beat those.

## Mistakes in our own testing

- Test programs started by the models kept running after their session ended. Six of
  them used a full core each and overheated the laptop. The runner now stops them, and
  runs three sessions at a time instead of six.
- Several hidden tests were unfair at first, checking things the prompt never asked
  for. Running a known-good solution and rereading each test caught them before any
  model ran.
