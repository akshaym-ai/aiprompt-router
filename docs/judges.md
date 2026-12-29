# Which local model should judge prompts?

The router never asks an online model where to send a prompt. Two small local models do it:

1. **A judge** reads the prompt and answers three questions: is it new work, a "carry on" or a
   complaint? Is it small, normal or complex? Is it risky?
2. **An embedding model** turns the prompt into 128 numbers, so the router can find similar past work.

We tested 13 chat models and 3 embedding models, one at a time, on 162 prompts that we wrote and
labelled ourselves. Tested on a Mac with 18 cores and 48 GB of memory.

## The judge

**Pick: `gemma4:e4b`.** It found every risky prompt and is the fastest of the good ones.
**With less memory: `qwen3:4b`.** It is the best at size and needs a third of the memory, but it
misses more risky work.

| Judge | Size right (of 108) | Risky found (of 18) | Wrongly called risky (of 108) | "Carry on" (of 18) | Complaint (of 18) | New seen as new (of 108) | Typical delay | Memory |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **gemma4:e4b** | 98 | **18** | 21 | 14 | 18 | 97 | **106 ms** | 9.4 GB |
| **qwen3:4b** | **100** | 7 | 2 | 13 | 18 | 104 | 323 ms | 2.9 GB |
| qwen3.5:9b | 97 | 13 | 4 | 15 | 18 | 79 | 294 ms | 7.7 GB |
| gemma4:e2b | 95 | 9 | 10 | 13 | 18 | 86 | 92 ms | 7.4 GB |
| llama3.1:8b (used before) | 94 | 12 | 29 | 14 | 17 | 104 | 300 ms | 5.0 GB |
| gemma3:4b | 91 | 14 | 19 | 10 | 18 | 106 | 435 ms | 2.3 GB |
| phi4-mini | 90 | 14 | 36 | 6 | 16 | 108 | 242 ms | 2.8 GB |
| granite4:3b | 88 | 8 | 0 | 3 | 17 | 98 | 239 ms | 2.3 GB |
| granite4:1b-h | 80 | 4 | 14 | 9 | 13 | 77 | 278 ms | 1.7 GB |
| qwen3.5:2b | 75 | 4 | 1 | 10 | 18 | 83 | 226 ms | 3.1 GB |
| qwen3.5:4b | 74 | 14 | 10 | 12 | 16 | 108 | 374 ms | 4.1 GB |
| gemma3:1b | 56 | 18 | 108 | 5 | 18 | 69 | 142 ms | 0.9 GB |
| qwen3.5:0.8b | 45 | 4 | 3 | 9 | 18 | 12 | 116 ms | 1.3 GB |

"Risky" includes the router's own list of risky words, because that is how it runs.

What we noticed:

- **Bigger is not better.** qwen3:4b sized prompts better than the 9B and 8B models.
- **Below about 2B, models fail in odd ways.** gemma3:1b called everything risky.
- **Gemma confuses "hard" with "risky".** Its false alarms were all complex work, such as "implement raft". Some were risky after
  all, such as splitting data between tenants. [We now ask about risk separately](#risk-is-now-its-own-question).
- **gemma4:e2b hung for a minute on one prompt**, and once hung for longer. We would not use it.
- **Embedding models alone are not good judges.** They answer in about 25 ms but got only 60 to 74 of
  108 sizes right, and called complex work small.

The labels are our opinion, and we picked the winner on the same prompts. Treat gaps of two or three as a tie.

## With and without a GPU

Measured on an M5 Max Mac with 48 GB. Times are typical for 10 short prompts. The long prompt had about 5,500 characters.

| | `gemma4:e4b`, GPU | `qwen3:4b`, GPU | `qwen3:4b`, no GPU | `qwen3:4b`, no GPU, 4 threads |
|---|---:|---:|---:|---:|
| Judging a short prompt | 0.2 s | 0.4 s | 3.1 s | 3.7 s |
| Judging a long prompt | 2.7 s | 1.8 s | 44 s | 64 s |
| Memory finder, per prompt | 0.01 s | 0.01 s | 0.2 s | 0.3 s |
| Memory used by both models | 10.1 to 10.7 GB | 3.6 GB | 4.0 GB | 4.0 GB |

- **Use a GPU.** The router waits at most 20 seconds per question (`timeout_s` under `[ollama]`). We raised that limit for this test.
- **An ordinary computer without a GPU will probably be slower still**, because this Mac's processor is fast.
- **We could not test `gemma4:e4b` without a GPU.** On this Mac, Ollama runs it on the GPU even when told not to.
- **Not tested:** Windows, Linux, separate graphics cards, and Macs with less memory.

## Risk is now its own question

The table above is from before v0.3.0. Its "18 of 18 risky" was too kind: on fresh prompts the old question found only about half. The
router now asks which area the work touches. These are fresh prompts, written before the wording was tested on them:

| | Old question, Gemma | **Now, `gemma4:e4b`** | Now, `qwen3:4b` |
|---|---:|---:|---:|
| Risky work found | 15 of 28 | **25 of 28** | 23 of 28 |
| Harmless work called risky | 0 of 28 | 0 of 28 | 0 of 28 |
| Bug reports taken for complaints | 21 of 24 | **3 of 24** | 0 of 24 |
| Complaints noticed | 23 of 24 | **23 of 24** | 16 of 24 |
| Typical delay | about 110 ms | about 140 ms | 359 ms |

Half of the risky and harmless prompts, and two thirds of the others, were seen once or used while improving the wording, so expect
slightly worse on your own. `qwen3:4b` is now nearly as good at spotting risk, but it misses a third of complaints.

## The embedding model

We wrote 14 kinds of request in 4 wordings each, and asked: is the closest other request of the same
kind? Guessing gets about 5%.

| Model | Best setup at 128 numbers | Right |
|---|---|---:|
| **embeddinggemma** (0.7 GB) | with the prefix `task: classification \| query: ` | **59%** |
| qwen3-embedding:0.6b (3.0 GB) | with an instruction | 52% (64% at 1,024 numbers) |
| embeddinggemma | no prefix | 27% |
| nomic-embed-text (0.3 GB) | with the clustering prefix | 27% |

The prefix is free and easy to miss. We checked it on 30 new prompts afterwards, where the gain was
smaller: 77% against 73%.

## Does a better judge give better routing?

Only up to a point. We played the [learning simulation](findings.md#the-simulation) with each judge's own
size mistakes. "Total" is price, waiting and the cost of mistakes per task, so lower is better:

| Judge | Size right | Total per task |
|---|---:|---:|
| llama3.1:8b | 94 of 108 | $1.24 |
| qwen3:4b | 100 of 108 | $1.25 |
| gemma4:e2b | 95 of 108 | $1.25 |
| gemma4:e4b | 98 of 108 | $1.27 |
| qwen3.5:4b | 74 of 108 | $1.33 |

The top four are a tie. A judge has to be decent, but past that, speed and spotting risky work
matter more. The simulation does not include risk.

## Run it yourself

```bash
python benchmarks/judges.py results.jsonl gemma4:e4b qwen3:4b    # downloads, tests, deletes again
python benchmarks/judge_report.py results.jsonl                  # the table above
python benchmarks/embeddings.py embeddinggemma
python benchmarks/judge_check.py                                 # the questions the router asks now
```

Models you already have are never deleted.
