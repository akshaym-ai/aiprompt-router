"""The file on disk. See README.md for the format."""

import json
import zlib


def encode(record):
    text = json.dumps(record)
    return f"{zlib.crc32(text.encode()):08x} {text}\n"


def decode(line):
    """The record, or None if the line is damaged."""
    crc, _, text = line.rstrip("\n").partition(" ")
    try:
        if int(crc, 16) != zlib.crc32(text.encode()):
            return None
        return json.loads(text)
    except ValueError:
        return None


class Log:
    def __init__(self, path):
        self.path = path
        self._file = open(path, "a", encoding="utf-8")

    def read(self):
        with open(self.path, encoding="utf-8", errors="replace") as f:
            for line in f:
                record = decode(line)
                if record is None:
                    break
                yield record

    def append(self, record):
        self._file.write(encode(record))
        self._file.flush()

    def rewrite(self, records):
        self._file.close()
        with open(self.path, "w", encoding="utf-8") as f:
            for record in records:
                f.write(encode(record))
        self._file = open(self.path, "a", encoding="utf-8")

    def close(self):
        self._file.close()
