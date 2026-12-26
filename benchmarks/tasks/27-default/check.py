import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

f = load("paging").page_size
run(lambda: [f(), f(500), f(0), f(150)] == [50, 200, 1, 150])
