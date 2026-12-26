"""Orders arrive as CSV, one row per line. Order fields repeat on every row."""

import csv
import io
from datetime import datetime
from decimal import Decimal

from .models import Line, Order
from .money import parse_price, to_minor


def read_orders(text):
    orders = {}
    for row in csv.DictReader(io.StringIO(text)):
        order = orders.get(row["order_id"])
        if order is None:
            order = orders[row["order_id"]] = Order(
                id=row["order_id"],
                customer=row["customer"],
                timezone=row["timezone"],
                currency=row["currency"],
                placed_at=datetime.fromisoformat(row["placed_at"]),
                coupon=to_minor(parse_price(row["coupon"] or "0"), row["currency"]),
            )
        order.lines.append(Line(
            sku=row["sku"],
            qty=int(row["qty"]),
            unit_price=parse_price(row["unit_price"]),
            discount_pct=Decimal(row["discount_pct"] or "0"),
            tax_rate=Decimal(row["tax_rate"] or "0"),
        ))
    return list(orders.values())
