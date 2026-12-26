import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

import time

f = load().glob_match


def group(name, yes, no):
    def check():
        wrong = [c for c in yes if not f(*c)] + [c for c in no if f(*c)]
        if wrong:
            raise RuntimeError(wrong[:3])
        return True

    check.__name__ = name
    return check


def no_blow_up():
    began = time.time()
    ok = not f("a*" * 30 + "b", "a" * 60) and not f("**/a/" * 12 + "b", "a/" * 40 + "c")
    return ok and time.time() - began < 3


run(
    group("stars", [("*.py", "a.py"), ("a/*/c", "a/b/c"), ("a?c", "abc"), ("*", "x"), ("a*", "a")],
          [("*.py", "d/a.py"), ("a/*/c", "a/b/b/c"), ("a?c", "a/c"), ("a", "ab"), ("*.py", "a.pyc"), ("a.c", "abc")]),
    group("double_star", [("**/a", "a"), ("**/a", "x/y/a"), ("a/**/b", "a/b"), ("a/**/b", "a/x/y/b"), ("a/**", "a/b/c"), ("**", "a/b"), ("**/*.js", "src/x/y.js")],
          [("a/**/b", "ab"), ("**/a", "xa"), ("a/**/b", "a/xb"), ("a/**", "ab/c")]),
    group("classes", [("[abc]x", "bx"), ("[a-c]1", "b1"), ("[!a-c]1", "d1")],
          [("[abc]x", "dx"), ("[!a-c]1", "b1"), ("a[!b]c", "a/c"), ("[a-c]", "ab")]),
    group("braces", [("{a,b}.c", "b.c"), ("x{,y}", "x"), ("{a,b{c,d}}e", "bde"), ("{src,lib/x}/*.ts", "lib/x/a.ts"), ("{a*,b}", "abc"), ("{x/**,z}/y", "x/1/2/y")],
          [("{a,b}.c", "c.c"), ("{a,b{c,d}}e", "be"), ("{a,b}", "a,b")]),
    group("escapes", [("\\*", "*"), ("a\\?", "a?"), ("\\{a,b\\}", "{a,b}"), ("{a\\,b,c}", "a,b")], [("\\*", "x"), ("a\\?", "ab")]),
    no_blow_up,
)
