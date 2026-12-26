"""Compare local models as the judge that sorts prompts. Free; needs only Ollama.

    python benchmarks/judges.py results.jsonl llama3.1:8b qwen3.5:4b embeddinggemma

Test prompts: judge_prompts.json (labelled before any model saw them) and the 18
benchmark tasks. Embedding models learn from prompts.json, never from the test.
"""

import json
import math
import statistics
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
URL = "http://127.0.0.1:11434"
SIZES = ["small", "normal", "complex"]
KINDS = ["new", "continue", "complaint"]
HARD = {"08", "09", "10", "11", "12", "17", "18"}
EASY = {"01", "02", "03", "13", "14"}
SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "size": {"type": "string", "enum": SIZES},
        "risky": {"type": "boolean"},
    },
    "required": ["kind", "size", "risky"],
}
PROMPT = """Sort a message sent to a coding assistant. Reply with JSON only.

kind:
- "new": names a task or asks a question of its own
- "continue": agrees, answers, or says carry on, with no task of its own
- "complaint": says the last attempt is wrong, broken or not wanted

size of the work:
- "small": a question, or a quick edit in one place
- "normal": one ordinary feature, script, test file or clear bug
- "complex": a difficult algorithm, a full parser or solver, a bug with an unknown cause, or changes across many files or services

risky: true if a mistake could cause serious harm that is hard to undo (security, login, payments, live data).

If you are unsure between two sizes, pick the larger one.

Message:
{text}"""


def tests() -> list[tuple[str, str, str]]:
    """(set, label, text)"""
    rows = [("fresh", label, t) for label, texts in json.loads((HERE / "judge_prompts.json").read_text()).items()
            for t in texts]
    for folder in sorted((HERE / "tasks").iterdir()):
        n = folder.name[:2]
        label = "small" if n in EASY else "complex" if n in HARD else "normal"
        rows.append(("tasks", label, (folder / "prompt.txt").read_text().strip()))
    return rows


def chat_judge(http: httpx.Client, model: str):
    def judge(text: str) -> dict:
        r = http.post("/api/chat", json={
            "model": model, "stream": False, "think": False, "format": SCHEMA, "keep_alive": "5m",
            "options": {"temperature": 0, "seed": 1, "num_ctx": 4096},
            "messages": [{"role": "user", "content": PROMPT.format(text=text)}],
        })
        r.raise_for_status()
        try:
            return json.loads(r.json()["message"]["content"])
        except json.JSONDecodeError:
            return {"kind": "invalid", "size": "invalid", "risky": None}
    return judge


def embedding_judge(http: httpx.Client, model: str):
    def embed(texts: list[str]) -> list[list[float]]:
        r = http.post("/api/embed", json={"model": model, "input": texts})
        r.raise_for_status()
        return [[x / math.sqrt(sum(y * y for y in v)) for x in v] for v in r.json()["embeddings"]]

    names = {"easy": "small", "medium": "normal", "hard": "complex", "follow_up": "follow_up"}
    examples = [(names[k], t) for k, texts in json.loads((HERE / "prompts.json").read_text()).items() for t in texts]
    known = list(zip([k for k, _ in examples], embed([t for _, t in examples])))

    def judge(text: str) -> dict:
        v = embed([text])[0]
        near = sorted(((sum(a * b for a, b in zip(v, w)), k) for k, w in known), reverse=True)[:7]
        votes: dict[str, float] = {}
        for score, k in near:
            votes[k] = votes.get(k, 0) + math.exp(10 * score)
        best = max(votes, key=votes.get)
        # The examples do not tell "continue" from "complaint", or mark risk.
        return {"kind": "follow_up" if best == "follow_up" else "new", "size": best, "risky": None}
    return judge


def main() -> None:
    out, models = Path(sys.argv[1]), sys.argv[2:]
    with httpx.Client(base_url=URL, timeout=180) as http, out.open("a") as f:
        for model in models:
            judge = (embedding_judge if "embed" in model else chat_judge)(http, model)
            judge("warm up")
            rows = []
            for group, label, text in tests():
                began = time.perf_counter()
                answer = judge(text)
                rows.append({"model": model, "set": group, "label": label, "text": text, **answer,
                             "ms": round((time.perf_counter() - began) * 1000)})
                f.write(json.dumps(rows[-1]) + "\n")
            f.flush()
            http.post("/api/generate", json={"model": model, "keep_alive": 0})
            report(model, rows)


def report(model: str, rows: list[dict]) -> None:
    print(f"\n== {model}")
    for group in ("fresh", "tasks"):
        sized = [r for r in rows if r["set"] == group and r["label"] in SIZES]
        right = sum(r["size"] == r["label"] for r in sized)
        cells = "  ".join(
            f"{s} {sum(r['size'] == s for r in sized if r['label'] == s)}/{sum(r['label'] == s for r in sized)}"
            for s in SIZES)
        low = sum(r["label"] == "complex" and r["size"] == "small" for r in sized)
        print(f"  size, {group}: {right}/{len(sized)}  ({cells})  complex called small: {low}")
    for kind in ("continue", "complaint"):
        got = [r for r in rows if r["label"] == kind]
        print(f"  {kind}: {sum(r['kind'] in (kind, 'follow_up') for r in got)}/{len(got)}")
    plain = [r for r in rows if r["label"] in SIZES]
    print(f"  new task called new: {sum(r['kind'] == 'new' for r in plain)}/{len(plain)}")
    risky = [r for r in rows if r["label"] == "risky"]
    print(f"  risky: {sum(r['risky'] is True for r in risky)}/{len(risky)}")
    times = [r["ms"] for r in rows]
    print(f"  median {statistics.median(times):.0f} ms, slowest {max(times)} ms")


if __name__ == "__main__":
    main()
