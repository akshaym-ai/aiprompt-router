from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class Line:
    sku: str
    qty: int
    unit_price: Decimal
    discount_pct: Decimal
    tax_rate: Decimal


@dataclass
class Order:
    id: str
    customer: str
    timezone: str
    currency: str
    placed_at: datetime  # UTC
    coupon: int = 0
    lines: list[Line] = field(default_factory=list)


@dataclass
class Invoice:
    order_id: str
    customer: str
    timezone: str
    currency: str
    day: str
    placed_at: datetime
    quantities: list[int]
    nets: list[int]
    taxes: list[int]

    @property
    def net(self):
        return sum(self.nets)

    @property
    def tax(self):
        return sum(self.taxes)

    @property
    def total(self):
        return self.net + self.tax


@dataclass
class Entry:
    event_id: str
    at: datetime  # UTC
    timezone: str
    customer: str
    account: str
    currency: str
    amount: int
    usd: int
