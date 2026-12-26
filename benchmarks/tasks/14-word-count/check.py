import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

f = load().top_words


def counts():
    got = [tuple(x) for x in f("The cat. the DOG, a cat; don't Don't 42", 4)]
    return got == [("cat", 2), ("don't", 2), ("the", 2), ("a", 1)]


def edges():
    return list(f("", 3)) == [] and list(f("a b", 0)) == [] and [tuple(x) for x in f("b a", 9)] == [("a", 1), ("b", 1)]


run(counts, edges)
