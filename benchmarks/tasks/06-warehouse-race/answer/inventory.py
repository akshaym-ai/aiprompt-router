import threading
import time


class Warehouse:
    def __init__(self, name):
        self.name = name
        self.items = {}
        self.lock = threading.Lock()

    def add(self, item, qty, price):
        with self.lock:
            old = self.items.get(item, {"qty": 0})["qty"]
            self.items[item] = {"qty": old + qty, "price": price}

    def reserve(self, item, qty):
        """Take qty units if available. Returns True on success."""
        with self.lock:
            if self.items[item]["qty"] < qty:
                return False
            time.sleep(0.0005)  # audit log write
            self.items[item]["qty"] -= qty
            return True

    def calc(self):
        return sum(i["qty"] * i["price"] for i in self.items.values())


def transfer(src, dst, item, qty):
    """Move qty units of item from src to dst. Returns True on success."""
    if src is dst:
        with src.lock:
            return src.items[item]["qty"] >= qty
    # Everyone takes the two locks in the same order, so nobody waits in a circle.
    first, second = sorted((src, dst), key=id)
    with first.lock:
        time.sleep(0.0005)
        with second.lock:
            if src.items[item]["qty"] < qty:
                return False
            src.items[item]["qty"] -= qty
            dst.items[item]["qty"] += qty
            return True


def report(warehouses):
    return {w.name: w.calc() for w in warehouses}
