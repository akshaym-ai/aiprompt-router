import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1]), sys.argv[1]]
from suitelib import score  # noqa: E402

from solution import find  # noqa: E402


def attempt(path, document, results):
    try:
        got = find(path, document)
    except ValueError:
        return results is None
    # Where object order is free, the suite lists every allowed answer.
    return results is not None and json.dumps(got) in [json.dumps(r) for r in results]


score(json.loads((HERE / "data.json").read_text()), attempt, need=0.98)
