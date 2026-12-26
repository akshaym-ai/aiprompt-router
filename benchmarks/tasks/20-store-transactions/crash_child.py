"""Moves money between accounts and dies at the Nth disk operation."""

import builtins
import io
import os
import sys

folder, path, die_at, after = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] == "after"
count = 0


def dying(real):
    def call(*args, **kwargs):
        global count
        count += 1
        if count == die_at and not after:
            os._exit(9)
        result = real(*args, **kwargs)
        if count == die_at:
            os._exit(9)
        return result
    return call


for name in ("fsync", "replace", "rename", "remove", "unlink", "truncate", "ftruncate"):
    setattr(os, name, dying(getattr(os, name)))
sys.path.insert(0, folder)
from store import Store  # noqa: E402

builtins.open = io.open = dying(open)

db = Store(path)
os.write(1, b"o")
for n in range(1, 9):
    tx = db.begin()
    for k in ("a", "b", "c"):
        tx.put(k, {"n": n, "pad": "x" * 50})
    tx.commit()
    os.write(1, b"c")
    if n % 3 == 0:
        db.compact()
os.write(1, b"d")
