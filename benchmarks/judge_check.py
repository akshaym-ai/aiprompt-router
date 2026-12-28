"""How well the router's own judge finds risky work and tells bug reports from complaints. Free; needs only Ollama.

    python benchmarks/judge_check.py        # CLAUDE_ROUTER_CLASSIFIER=qwen3:4b tests another model

Unlike judges.py, this asks exactly what the router asks. judge_prompts_3 and 4 were used while improving the wording.
judge_prompts_5.json was written before the last change to it, and used only to check it.
"""

import asyncio
import json
from pathlib import Path

import httpx

from claude_router.classifier import classify
from claude_router.config import Config


async def main() -> None:
    cfg, times = Config.load(), []
    print(cfg.ollama_model)
    async with httpx.AsyncClient() as http:
        for name in ("judge_prompts_3", "judge_prompts_4", "judge_prompts_5"):
            print(name)
            for label, texts in json.loads((Path(__file__).parent / f"{name}.json").read_text()).items():
                found = [await classify(t, cfg, http) for t in texts]
                times += [r.latency_ms for r in found]
                print(f"  {label:16}{len(found):3} prompts: {sum(r.risky for r in found):3} risky,"
                      f" {sum(r.kind == 'complaint' for r in found):3} complaints, {sum(not r.ok for r in found)} failed")
    print(f"typical {sorted(times)[len(times) // 2]} ms")


asyncio.run(main())
