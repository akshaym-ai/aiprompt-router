import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import json

f = load().render
DATA = json.loads((Path(__file__).parent / "data.json").read_text())


def same(a, b):
    # Trusted parsers disagree on the line break inside an empty quote.
    a, b = (x.replace("<blockquote></blockquote>", "<blockquote>\n</blockquote>") for x in (a, b))
    return a == b


def official_examples():
    wrong = []
    for number, markdown, html in DATA:
        try:
            ok = same(f(markdown), html)
        except Exception:
            ok = False
        if not ok:
            wrong.append(number)
    if wrong:
        raise RuntimeError(f"{len(wrong)} of {len(DATA)} wrong: {wrong[:12]}")
    return True


run(official_examples)
