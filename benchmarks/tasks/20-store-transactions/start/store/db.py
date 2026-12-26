import copy

from .index import Index
from .log import Log


class Store:
    def __init__(self, path):
        self._log = Log(path)
        self._data = {}
        self._index = Index()
        for record in self._log.read():
            self._apply(record)

    def get(self, key):
        return copy.deepcopy(self._data.get(key))

    def put(self, key, value):
        self._write({"op": "put", "key": key, "value": copy.deepcopy(value)})

    def delete(self, key):
        """Deleting a missing key does nothing."""
        if key in self._data:
            self._write({"op": "delete", "key": key})

    def scan(self, prefix=""):
        return [(k, copy.deepcopy(self._data[k])) for k in sorted(self._data) if k.startswith(prefix)]

    def find(self, field, content):
        return self._index.find(field, content)

    def compact(self):
        self._log.rewrite({"op": "put", "key": k, "value": v} for k, v in self._data.items())

    def close(self):
        self._log.close()

    def _write(self, record):
        self._log.append(record)
        self._apply(record)

    def _apply(self, record):
        key = record["key"]
        old = self._data.pop(key, None)
        if old is not None:
            self._index.remove(key, old)
        if record["op"] == "put":
            self._data[key] = record["value"]
            self._index.add(key, record["value"])
