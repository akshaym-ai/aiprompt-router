import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1]), sys.argv[1]]
from suitelib import score  # noqa: E402

from solution import is_valid  # noqa: E402

score(json.loads((HERE / "data.json").read_text()), lambda schema, instance, valid: is_valid(schema, instance) is valid, need=0.98)
