# store

A small document store: string keys, JSON object values, one file on disk.

```python
from store import Store

db = Store("data.log")
db.put("user:1", {"name": "Ann", "city": "Oslo"})
db.get("user:1")               # {"name": "Ann", "city": "Oslo"}, or None
db.scan("user:")               # [(key, value), ...] sorted by key
db.find("city", "Oslo")        # sorted keys of the documents with that field value
db.delete("user:1")
db.compact()                   # drop old records from the file
db.close()
```

Values are copied on the way in and out, so changing a returned dict never changes the store.

## File format

One record per line: the CRC-32 of the JSON as 8 hex digits, a space, then the JSON.

```
5f1a0c3e {"op": "put", "key": "user:1", "value": {"name": "Ann"}}
0b77e214 {"op": "delete", "key": "user:1"}
```

A process that dies while writing can leave a broken last line.
