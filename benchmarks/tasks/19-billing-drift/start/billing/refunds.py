from decimal import Decimal

from .money import round_minor
from .posting import post_refund


class Refunds:
    def __init__(self, ledger, rates):
        self.ledger, self.rates = ledger, rates
        self._units = {}  # order id -> units refunded per line
        self._paid = {}  # order id -> (net, tax) paid back
        self._done = {}  # request id -> amount

    def refund(self, invoice, request_id, units, at):
        if request_id in self._done:
            return self._done[request_id]
        before = self._units.get(invoice.order_id, [0] * len(invoice.nets))
        after = [b + units.get(i, 0) for i, b in enumerate(before)]
        if any(n < 0 for n in units.values()) or any(a > q for a, q in zip(after, invoice.quantities)):
            raise ValueError("cannot refund more units than were bought")
        paid = self._refunded(invoice, [a - b for a, b in zip(after, before)])
        old = self._paid.get(invoice.order_id, (0, 0))
        new = self._paid[invoice.order_id] = (old[0] + paid[0], old[1] + paid[1])
        amount = sum(new) - sum(old)
        post_refund(self.ledger, self.rates, invoice, f"refund:{invoice.order_id}:{amount}", at, old, new)
        self._units[invoice.order_id] = after
        self._done[request_id] = amount
        return amount

    def _refunded(self, invoice, units):
        """(net, tax) given back once this many units of each line are refunded"""
        def part(charged):
            return sum(round_minor(Decimal(c * k) / q) for c, k, q in zip(charged, units, invoice.quantities))

        return part(invoice.nets), part(invoice.taxes)
