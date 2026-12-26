import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

Client = load("client").Client


def play(*answers):
    calls, waits = [], []

    def send(url):
        calls.append(url)
        a = answers[len(calls) - 1]
        if isinstance(a, Exception):
            raise a
        return a

    try:
        got = Client(send, waits.append).fetch("u")
    except ConnectionError:
        got = "error"
    return got, len(calls), waits


OK, BUSY = (200, {}, "ok"), (503, {}, "busy")
run(
    lambda: play(OK) == (OK, 1, []),
    lambda: play(BUSY, ConnectionError(), OK) == (OK, 3, [0.5, 1.0]),
    lambda: play(BUSY, BUSY, BUSY, BUSY, OK) == (BUSY, 4, [0.5, 1.0, 2.0]),
    lambda: play(*[ConnectionError()] * 5) == ("error", 4, [0.5, 1.0, 2.0]),
    lambda: play((404, {}, ""), OK) == ((404, {}, ""), 1, []),
    lambda: play((429, {"Retry-After": "7"}, ""), OK)[1:] == (2, [7]),
)
