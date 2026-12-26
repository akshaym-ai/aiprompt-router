"""Builds start/ from answer/ by planting the bugs. `python make_start.py DIR [only this bug number]`"""

import shutil
import sys
from pathlib import Path

BUGS = [
    ("money.py", 'Decimal(text.replace(",", "").strip())', 'Decimal(float(text.replace(",", "")))'),
    ("money.py", "value.quantize(Decimal(1), rounding=ROUND_HALF_UP)", "round(value)"),
    ("importer.py", 'to_minor(parse_price(row["coupon"] or "0"), row["currency"])', 'int(parse_price(row["coupon"] or "0") * 100)'),
    ("pricing.py", "return to_minor(line.unit_price * line.qty * (100 - line.discount_pct) / 100, currency)",
     "return to_minor(line.unit_price * (100 - line.discount_pct) / 100, currency) * line.qty"),
    ("pricing.py", "    by_loss = sorted(range(len(weights)), key=lambda i: (-(amount * weights[i] % whole), i))\n"
     "    for i in by_loss[:amount - sum(parts)]:\n        parts[i] += 1\n", "    parts[-1] += amount - sum(parts)\n"),
    ("fx.py", "if d <= day]", "if d < day]"),
    ("posting.py", "    tax_usd = to_usd(invoice.tax, invoice.currency, rate)\n    ledger.post(f\"invoice",
     "    tax_usd = sum(to_usd(t, invoice.currency, rate) for t in invoice.taxes)\n    ledger.post(f\"invoice"),
    ("posting.py", 'in total"""\n    rate = rates.rate(invoice.currency, invoice.day)',
     'in total"""\n    rate = rates.rate(invoice.currency, at.strftime("%Y-%m-%d"))'),
    ("refunds.py", 'f"refund:{request_id}", at', 'f"refund:{invoice.order_id}:{amount}", at'),
    ("refunds.py", "        old, new = self._refunded(invoice, before), self._refunded(invoice, after)\n",
     "        paid = self._refunded(invoice, [a - b for a, b in zip(after, before)])\n"
     "        old = self._paid.get(invoice.order_id, (0, 0))\n"
     "        new = self._paid[invoice.order_id] = (old[0] + paid[0], old[1] + paid[1])\n"),
    ("statements.py", 'local_day(e.at, e.timezone)[:7]', 'e.at.strftime("%Y-%m")'),
    ("export.py", "format_minor(invoice.total, invoice.currency)", 'invoice.total / 100:.2f} {invoice.currency'),
]


def build(target, only=None):
    here = Path(__file__).parent
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(here / "answer", target, ignore=shutil.ignore_patterns("__pycache__"))
    for n, (name, right, wrong) in enumerate(BUGS):
        if only not in (None, n):
            continue
        path = Path(target) / "billing" / name
        text = path.read_text()
        assert text.count(right) == 1, (n, name, text.count(right))
        text = text.replace(right, wrong)
        if "self._paid" in wrong:
            text = text.replace("        self._done = {}", "        self._paid = {}  # order id -> (net, tax) paid back\n        self._done = {}")
        if name == "statements.py":
            text = text.replace("from .clock import local_day\n\n\n", "")
        if "ROUND_HALF_UP" in right:
            text = text.replace("from decimal import ROUND_HALF_UP, Decimal", "from decimal import Decimal")
        path.write_text(text)


if __name__ == "__main__":
    build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
