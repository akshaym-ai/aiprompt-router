import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1]), sys.argv[1]]
from suitelib import score  # noqa: E402

from html5tree import dump  # noqa: E402


def attempt(html, context, tree):
    return dump(html, context).rstrip("\n") == tree if context else dump(html).rstrip("\n") == tree


score(json.loads((HERE / "data.json").read_text()), attempt, need=0.9)
