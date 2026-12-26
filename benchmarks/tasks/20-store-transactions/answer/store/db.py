import json
import threading

from .log import Log


class Conflict(Exception):
    pass


class _Data:
    """The reads, on top of _text(key) and _keys()."""

    def get(self, key):
        with self._lock:
            text = self._text(key)
        return None if text is None else json.loads(text)

    def scan(self, prefix=""):
        with self._lock:
            found = [(k, self._text(k)) for k in sorted(self._keys()) if k.startswith(prefix)]
        return [(k, json.loads(t)) for k, t in found if t is not None]

    def find(self, field, content):
        want = json.dumps(content, sort_keys=True)
        return [k for k, v in self.scan() if field in v and json.dumps(v[field], sort_keys=True) == want]


class Store(_Data):
    def __init__(self, path):
        self._lock = threading.RLock()
        self._log = Log(path)
        self._seq = 0
        self._versions = {}  # key -> [(seq, json text or None)], oldest first
        self._open = {}  # id -> transaction
        for record in self._log.records:
            self._apply(record["ops"] if record["op"] == "tx" else [record])
        self._log.records = None

    def _keys(self):
        return list(self._versions)

    def _text(self, key, seq=None):
        for at, text in reversed(self._versions.get(key, ())):
            if seq is None or at <= seq:
                return text
        return None

    def put(self, key, value):
        self._commit({key: json.dumps(value)})

    def delete(self, key):
        with self._lock:
            if self._text(key) is not None:
                self._commit({key: None})

    def begin(self):
        with self._lock:
            return Transaction(self)

    def compact(self):
        with self._lock:
            live = [(k, self._text(k)) for k in self._versions]
            self._log.rewrite({"op": "put", "key": k, "value": json.loads(t)} for k, t in live if t is not None)

    def close(self):
        with self._lock:
            self._log.close()

    def _commit(self, changes, since=None):
        with self._lock:
            if since is not None:
                for key in changes:
                    if key in self._versions and self._versions[key][-1][0] > since:
                        raise Conflict(key)
            ops = [{"op": "delete", "key": k} if t is None else {"op": "put", "key": k, "value": json.loads(t)}
                   for k, t in changes.items()]
            if ops:
                self._log.append(ops[0] if len(ops) == 1 else {"op": "tx", "ops": ops})
                self._apply(ops)

    def _apply(self, ops):
        self._seq += 1
        oldest = min((t._seq for t in self._open.values()), default=self._seq)
        for op in ops:
            versions = self._versions.setdefault(op["key"], [])
            versions.append((self._seq, json.dumps(op["value"]) if op["op"] == "put" else None))
            while len(versions) > 1 and versions[1][0] <= oldest:
                versions.pop(0)


class Transaction(_Data):
    def __init__(self, db):
        self._db, self._lock, self._seq, self._changes = db, db._lock, db._seq, {}
        db._open[id(self)] = self

    def _check(self):
        if id(self) not in self._db._open:
            raise RuntimeError("the transaction has ended")

    def _keys(self):
        self._check()
        return {*self._db._versions, *self._changes}

    def _text(self, key):
        self._check()
        return self._changes[key] if key in self._changes else self._db._text(key, self._seq)

    def put(self, key, value):
        self._check()
        self._changes[key] = json.dumps(value)

    def delete(self, key):
        if self._text(key) is not None:
            self._changes[key] = None

    def commit(self):
        with self._lock:
            self._check()
            self.rollback()
            self._db._commit(self._changes, self._seq)

    def rollback(self):
        with self._lock:
            self._db._open.pop(id(self), None)
