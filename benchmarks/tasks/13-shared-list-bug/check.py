import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

m = load("notes")


def new_notes_are_separate():
    a, b = m.Note("a"), m.Note("b")
    a.add_tag("x")
    return a.tags == ["x"] and b.tags == []


def copies_are_separate():
    a = m.Note("a", ["x"])
    b = m.copy_note(a, "b")
    b.add_tag("y")
    return a.tags == ["x"] and b.tags == ["x", "y"] and b.title == "b"


run(new_notes_are_separate, copies_are_separate)
