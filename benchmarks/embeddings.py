"""Can a local embedding model tell kinds of work apart? Free and offline.

    python benchmarks/embeddings.py [model ...]

Uses 14 kinds of request with 4 wordings each. For every request, is its nearest
neighbour of the same kind? Guessing scores about 5%.
"""

import json
import statistics
import sys
import time
from pathlib import Path

import httpx

from claude_router import learner

KINDS = json.loads((Path(__file__).parent / "similar_prompts.json").read_text())
PROMPTS = [(kind, text) for kind, texts in KINDS.items() for text in texts]
SETUPS = {  # what each model's makers say to put in front of the text
    "plain": "",
    "clustering": "task: clustering | query: ",
    "classification": "task: classification | query: ",
    "instruct": "Instruct: Group coding requests by the kind of work\nQuery: ",
}


def measure(vectors: list, size: int) -> tuple[float, float, float]:
    learner.DIMENSIONS = size
    vectors = [learner.normalise(v) for v in vectors]
    same, other, right = [], [], 0
    for i, a in enumerate(vectors):
        scores = [(sum(x * y for x, y in zip(a, b)), PROMPTS[j][0] == PROMPTS[i][0])
                  for j, b in enumerate(vectors) if j != i]
        same += [s for s, alike in scores if alike]
        other += [s for s, alike in scores if not alike]
        right += max(scores)[1]
    return right / len(vectors), statistics.mean(same), statistics.mean(other)


def main() -> None:
    with httpx.Client(base_url="http://127.0.0.1:11434", timeout=120) as http:
        for model in sys.argv[1:] or ["embeddinggemma"]:
            for setup, prefix in SETUPS.items():
                texts = [prefix + text for _, text in PROMPTS]
                vectors = http.post("/api/embed", json={"model": model, "input": texts}).raise_for_status().json()["embeddings"]
                began = time.perf_counter()
                for text in texts[:10]:
                    http.post("/api/embed", json={"model": model, "input": text}).raise_for_status()
                ms = (time.perf_counter() - began) * 100
                for size in (128, 256, len(vectors[0])):
                    right, same, other = measure(vectors, size)
                    print(f"{model:22} {setup:15}{size:5} numbers  neighbour right {right:4.0%}"
                          f"  same kind {same:.2f}  other {other:.2f}  {ms:.0f} ms", flush=True)


if __name__ == "__main__":
    main()
