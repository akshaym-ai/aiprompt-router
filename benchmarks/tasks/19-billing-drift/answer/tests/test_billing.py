import unittest
from datetime import datetime

from billing import Billing

HEADER = "order_id,customer,timezone,currency,placed_at,coupon,sku,qty,unit_price,discount_pct,tax_rate\n"


class BillingTest(unittest.TestCase):
    def setUp(self):
        self.app = Billing({("EUR", "2026-03-01"): "1.10"})

    def test_invoice(self):
        self.app.import_orders(HEADER + "A1,ann,UTC,USD,2026-03-05T10:00:00,,pen,2,5.00,0,10\n")
        self.assertEqual(self.app.invoice("A1").total, 1100)
        self.assertIn("total: 11.00 USD", self.app.invoice_text("A1"))

    def test_full_refund(self):
        self.app.import_orders(HEADER + "A2,ann,UTC,EUR,2026-03-05T10:00:00,2.00,cup,1,12.00,0,20\n")
        self.assertEqual(self.app.refund("A2", "r1", {0: 1}, datetime(2026, 3, 9)), 1200)
        self.assertEqual(self.app.ledger.balance("receivable", "EUR"), 0)

    def test_statement(self):
        self.app.import_orders(HEADER + "A3,bob,UTC,USD,2026-03-05T10:00:00,,hat,1,20.00,50,0\n")
        self.assertEqual(self.app.statement("bob", "2026-03")["USD"]["charged"], 1000)


if __name__ == "__main__":
    unittest.main()
