"""The public API. Other services call these."""

from .export import invoice_text
from .fx import Rates
from .importer import read_orders
from .invoices import make_invoice
from .ledger import Ledger
from .posting import post_invoice
from .refunds import Refunds
from .statements import statement


class Billing:
    def __init__(self, rates):
        self.rates = Rates(rates)
        self.ledger = Ledger()
        self._refunds = Refunds(self.ledger, self.rates)
        self._invoices = {}

    def import_orders(self, csv_text):
        """Invoice every new order in the file. Returns their ids."""
        new = []
        for order in read_orders(csv_text):
            if order.id not in self._invoices:
                self._invoices[order.id] = make_invoice(order)
                post_invoice(self.ledger, self.rates, self._invoices[order.id])
                new.append(order.id)
        return new

    def invoice(self, order_id):
        return self._invoices[order_id]

    def invoice_text(self, order_id):
        return invoice_text(self._invoices[order_id])

    def refund(self, order_id, request_id, units, at):
        """units: {line index: units to refund}. at: UTC datetime. Returns the amount paid back."""
        return self._refunds.refund(self._invoices[order_id], request_id, units, at)

    def statement(self, customer, month):
        return statement(self.ledger, customer, month)
