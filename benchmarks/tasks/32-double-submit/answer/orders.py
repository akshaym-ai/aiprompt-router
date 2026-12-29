import threading


class Orders:
    def __init__(self, charge):
        self.charge = charge  # charge(customer, amount) -> receipt id; slow, may raise
        self.orders = {}

    def create(self, order_id, customer, amount):
        self.orders[order_id] = {
            "customer": customer, "amount": amount, "receipt": None, "lock": threading.Lock(),
        }

    def pay(self, order_id):
        """Called from many web server threads."""
        order = self.orders[order_id]
        with order["lock"]:
            if order["receipt"] is None:
                order["receipt"] = self.charge(order["customer"], order["amount"])
            return order["receipt"]
