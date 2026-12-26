import json
import os
import zlib


def encode(record):
    text = json.dumps(record)
    return f"{zlib.crc32(text.encode()):08x} {text}\n".encode()


def decode(line):
    crc, _, text = line[:-1].partition(b" ")
    try:
        if not line.endswith(b"\n") or int(crc, 16) != zlib.crc32(text):
            return None
        return json.loads(text)
    except ValueError:
        return None


def sync_folder(path):
    fd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Log:
    def __init__(self, path):
        self.path = os.fspath(path)
        self.records, good = [], 0
        if os.path.exists(self.path):
            with open(self.path, "rb") as f:
                for line in f:
                    # An old file may lack only its final newline.
                    record = decode(line if line.endswith(b"\n") else line + b"\n")
                    if record is None or not line.endswith(b"\n"):
                        break
                    self.records.append(record)
                    good += len(line)
        self._file = open(self.path, "ab")
        self._file.truncate(good)
        os.fsync(self._file.fileno())
        sync_folder(self.path)
        self._size, self._broken = good, False

    def append(self, record):
        if self._broken:
            raise OSError("the log failed earlier; reopen the store")
        data = encode(record)
        try:
            self._file.write(data)
            self._file.flush()
            os.fsync(self._file.fileno())
        except BaseException:
            self._broken = True
            raise
        self._size += len(data)

    def rewrite(self, records):
        temp = self.path + ".compact"
        with open(temp, "wb") as f:
            for record in records:
                f.write(encode(record))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, self.path)
        sync_folder(self.path)
        self._file.close()
        self._file = open(self.path, "ab")

    def close(self):
        self._file.close()
