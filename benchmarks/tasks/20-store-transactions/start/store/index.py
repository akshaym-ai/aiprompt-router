"""Finds documents by field value."""

import json


class Index:
    def __init__(self):
        self._keys = {}

    def add(self, key, value):
        for field, content in value.items():
            self._keys.setdefault((field, json.dumps(content, sort_keys=True)), set()).add(key)

    def remove(self, key, value):
        for field, content in value.items():
            self._keys[(field, json.dumps(content, sort_keys=True))].discard(key)

    def find(self, field, content):
        return sorted(self._keys.get((field, json.dumps(content, sort_keys=True)), ()))
