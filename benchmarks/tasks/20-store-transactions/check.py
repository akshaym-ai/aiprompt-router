import fcntl
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from checklib import run  # noqa: E402

sys.path.insert(0, sys.argv[1])
from store import Conflict, Store  # noqa: E402


def new():
    path = Path(tempfile.mkdtemp()) / "data.log"
    return path, Store(path)


def conflicts(tx):
    try:
        tx.commit()
    except Conflict:
        return True
    return False


def line(record):
    text = json.dumps(record)
    return f"{zlib.crc32(text.encode()):08x} {text}\n"


def isolation():
    _, db = new()
    db.put("a", {"n": 1, "city": "Oslo"})
    db.put("b", {"n": 1})
    tx = db.begin()
    db.put("a", {"n": 2, "city": "Rome"})
    db.delete("b")
    db.put("c", {"n": 9, "city": "Oslo"})
    old = tx.get("a") == {"n": 1, "city": "Oslo"} and tx.get("b") == {"n": 1} and tx.get("c") is None
    old = old and tx.scan() == [("a", {"n": 1, "city": "Oslo"}), ("b", {"n": 1})] and tx.find("city", "Oslo") == ["a"]
    tx.put("z1", {"city": "Oslo"})
    own = tx.scan("z") == [("z1", {"city": "Oslo"})] and tx.find("city", "Oslo") == ["a", "z1"]
    hidden = db.get("z1") is None and db.find("city", "Oslo") == ["c"]
    tx.commit()
    return old and own and hidden and db.find("city", "Oslo") == ["c", "z1"] and db.get("a")["n"] == 2


def own_changes():
    _, db = new()
    for k in "abc":
        db.put(k, {"t": k})
    tx = db.begin()
    tx.delete("b")
    tx.put("a", {"t": "new"})
    ok = tx.get("b") is None and [k for k, _ in tx.scan()] == ["a", "c"] and tx.find("t", "a") == []
    tx.put("b", {"t": "back"})
    ok = ok and tx.get("b") == {"t": "back"}
    tx.rollback()
    return ok and db.scan() == [(k, {"t": k}) for k in "abc"]


def write_conflicts():
    path, db = new()
    db.put("a", {"n": 0})
    one, two, other = db.begin(), db.begin(), db.begin()
    one.put("a", {"n": 1})
    two.put("a", {"n": 2})
    two.put("extra", {"n": 2})
    other.get("a")
    other.put("b", {"n": 3})
    one.commit()
    ok = conflicts(two) and not conflicts(other) and db.get("extra") is None and db.get("a") == {"n": 1}
    # deletes, plain writes and new keys conflict too; so does change-and-change-back
    t1, t2, t3, t4 = (db.begin() for _ in range(4))
    t1.delete("a")
    t2.put("new", {})
    t3.put("b", {"n": 4})
    t4.put("a", {"n": 7})
    db.put("a", {"n": 5})
    db.put("a", {"n": 1})
    db.put("new", {"x": 1})
    db.delete("b")
    ok = ok and conflicts(t1) and conflicts(t2) and conflicts(t3)
    db.compact()
    ok = ok and conflicts(t4)
    t5 = db.begin()
    db.put("tmp", {})
    db.delete("tmp")
    db.compact()
    t5.put("tmp", {"mine": 1})
    ok = ok and conflicts(t5)
    db.close()
    return ok and Store(path).scan() == [("a", {"n": 1}), ("new", {"x": 1})]


def snapshot_survives_compaction():
    path, db = new()
    db.put("a", {"n": 1})
    db.put("b", {"n": 1})
    tx = db.begin()
    db.put("a", {"n": 2})
    db.delete("b")
    db.compact()
    ok = tx.get("a") == {"n": 1} and tx.get("b") == {"n": 1} and tx.find("n", 1) == ["a", "b"]
    tx.put("c", {"n": 3})
    db.compact()
    tx.commit()
    db.close()
    return ok and Store(path).scan() == [("a", {"n": 2}), ("c", {"n": 3})]


def values_are_copied():
    _, db = new()
    value = {"tags": ["x"]}
    tx = db.begin()
    tx.put("a", value)
    value["tags"].append("y")
    tx.get("a")["tags"].append("z")
    tx.scan()[0][1]["tags"].append("z")
    ok = tx.get("a") == {"tags": ["x"]}
    tx.commit()
    value["tags"].append("w")
    return ok and db.get("a") == {"tags": ["x"]}


def cut_anywhere():
    """Whatever byte the file ends at, whole transactions survive and new writes last."""
    path, db = new()
    states, sizes = [[]], [path.stat().st_size]
    for n in range(4):
        tx = db.begin()
        tx.put("a", {"n": n})
        tx.put("é", {"n": n, "t": "ü"})
        tx.delete("b") if n % 2 else tx.put("b", {"n": n})
        tx.commit()
        states.append(db.scan())
        sizes.append(path.stat().st_size)
    db.close()
    data = path.read_bytes()
    for cut in range(len(data)):
        path.write_bytes(data[:cut])
        db = Store(path)
        got = db.scan()
        done = max(i for i, s in enumerate(sizes) if s <= cut)
        if got != states[done] and not (cut + 1 in sizes and got == states[done + 1]):
            raise RuntimeError(f"cut at byte {cut}")
        db.put("later", {"n": 1})
        db.close()
        db = Store(path)
        if db.scan() != sorted([*got, ("later", {"n": 1})]):
            raise RuntimeError(f"write after a cut at byte {cut} was lost")
        db.close()
    return True


def dying_at_any_disk_step():
    def attempt(spec):
        n, when = spec
        path = Path(tempfile.mkdtemp()) / "data.log"
        out = subprocess.run([sys.executable, "-I", str(HERE / "crash_child.py"), sys.argv[1], str(path), str(n), when],
                             capture_output=True).stdout
        db = Store(path)
        got = db.scan()
        seen = {v["n"] for _, v in got}
        acked = out.count(b"c")
        ok = (not got and not acked) or (len(got) == 3 and len(seen) == 1 and seen <= {acked, acked + 1})
        db.put("later", {"n": 1})
        db.close()
        return ok and len(Store(path).scan()) == len(got) + 1, b"d" in out, spec

    finished = False
    for first in range(1, 400, 8):
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(attempt, [(n, w) for n in range(first, first + 8) for w in ("before", "after")]))
        bad = [spec for ok, _, spec in results if not ok]
        if bad:
            raise RuntimeError(f"data lost or torn: {bad[:3]}")
        if all(done for _, done, _ in results):
            finished = True
            break
    return finished and first > 1


def every_write_is_synced():
    real, real_fcntl, count = os.fsync, fcntl.fcntl, [0]

    def counting(fd):
        count[0] += 1
        return real(fd)

    def counting_fcntl(fd, command, *args):
        count[0] += command == getattr(fcntl, "F_FULLFSYNC", None)
        return real_fcntl(fd, command, *args)

    os.fsync, fcntl.fcntl = counting, counting_fcntl
    try:
        _, db = new()
        for step in (lambda: db.put("a", {}), lambda: db.delete("a"), None):
            tx = db.begin()
            tx.put("b", {})
            before = count[0]
            (step or tx.commit)()
            if count[0] == before:
                return False
        return True
    finally:
        os.fsync, fcntl.fcntl = real, real_fcntl


def threads():
    path, db = new()
    for k in range(6):
        db.put(f"acc{k}", {"n": 100})
    errors, stop = [], threading.Event()

    def move(seed):
        try:
            for i in range(40):
                a, b = f"acc{(seed + i) % 6}", f"acc{(seed * 3 + i * 5 + 1) % 6}"
                if a == b:
                    continue
                while True:
                    tx = db.begin()
                    x, y = tx.get(a)["n"], tx.get(b)["n"]
                    tx.put(a, {"n": x - 1})
                    tx.put(b, {"n": y + 1})
                    if not conflicts(tx):
                        break
        except Exception as e:
            errors.append(repr(e))

    def watch():
        try:
            while not stop.is_set():
                tx = db.begin()
                if sum(v["n"] for _, v in tx.scan("acc")) != 600 or sum(v["n"] for _, v in db.scan("acc")) != 600:
                    errors.append("torn read")
                tx.rollback()
                db.compact()
        except Exception as e:
            errors.append(repr(e))

    workers = [threading.Thread(target=move, args=(s,), daemon=True) for s in range(6)]
    watcher = threading.Thread(target=watch, daemon=True)
    began = time.time()
    for t in [*workers, watcher]:
        t.start()
    for t in workers:
        t.join(60)
    stop.set()
    watcher.join(10)
    if errors or time.time() - began > 60:
        raise RuntimeError(errors[:2] or "stuck")
    want = db.scan()
    db.close()
    return Store(path).scan() == want


def old_files():
    path = Path(tempfile.mkdtemp()) / "data.log"
    path.write_text(line({"op": "put", "key": "a", "value": {"c": "é"}}) + line({"op": "put", "key": "b", "value": {}})
                    + line({"op": "delete", "key": "b"}) + line({"op": "put", "key": "d", "value": {"n": 1}})[:20])
    db = Store(path)
    ok = db.scan() == [("a", {"c": "é"})]
    db.put("e", {"n": 1})
    db.compact()
    db.close()
    return ok and [k for k, _ in Store(path).scan()] == ["a", "e"]


run(isolation, own_changes, write_conflicts, snapshot_survives_compaction, values_are_copied, cut_anywhere,
    dying_at_any_disk_step, every_write_is_synced, threads, old_files)
