import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

m = load("paginate")


def partial_last_page():
    return m.page([1, 2, 3, 4, 5], 3, 2) == [5] and m.page_count(5, 2) == 3


def even_and_empty():
    return m.page_count(4, 2) == 2 and m.page([1, 2, 3, 4], 3, 2) == [] and m.page_count(0, 5) == 0 and m.page([], 1, 5) == []


run(partial_last_page, even_and_empty)
