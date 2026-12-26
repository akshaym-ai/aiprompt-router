import tempfile
import unittest
from pathlib import Path

from store import Store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "data.log"
        self.db = Store(self.path)

    def test_put_get_delete(self):
        self.db.put("a", {"x": 1})
        self.assertEqual(self.db.get("a"), {"x": 1})
        self.db.delete("a")
        self.assertIsNone(self.db.get("a"))

    def test_reopen(self):
        self.db.put("a", {"x": 1})
        self.db.put("b", {"x": 2})
        self.db.compact()
        self.db.close()
        self.assertEqual(Store(self.path).scan(), [("a", {"x": 1}), ("b", {"x": 2})])

    def test_find(self):
        self.db.put("a", {"city": "Oslo"})
        self.db.put("b", {"city": "Rome"})
        self.assertEqual(self.db.find("city", "Oslo"), ["a"])


if __name__ == "__main__":
    unittest.main()
