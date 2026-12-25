import unittest

from inventory import Warehouse, report


class TestInventory(unittest.TestCase):
    def test_report(self):
        w = Warehouse("a")
        w.add("bolt", 10, 2)
        self.assertEqual(report([w]), {"a": 20})


if __name__ == "__main__":
    unittest.main()
