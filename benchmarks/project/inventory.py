import threading
import time


class Warehouse:
    def __init__(self, name):
        self.name = name
        self.items = {}
        self.lock = threading.Lock()

    def add(self, item, qty, price):
        old = self.items.get(item, {"qty": 0})["qty"]
        self.items[item] = {"qty": old + qty, "price": price}

    def reserve(self, item, qty):
        """Take qty units if available. Returns True on success."""
        if self.items[item]["qty"] >= qty:
            time.sleep(0.0005)  # audit log write
            with self.lock:
                self.items[item]["qty"] -= qty
            return True
        return False

    def calc(self):
        return sum(i["qty"] * i["price"] for i in self.items.values())


def transfer(src, dst, item, qty):
    """Move qty units of item from src to dst. Returns True on success."""
    with src.lock:
        time.sleep(0.0005)
        with dst.lock:
            if src.items[item]["qty"] < qty:
                return False
            src.items[item]["qty"] -= qty
            dst.items[item]["qty"] += qty
            return True


def report(warehouses):
    return {w.name: w.calc() for w in warehouses}
