from decimal import Decimal

from .money import exponent, round_minor


class Rates:
    """Daily rates to USD: {("EUR", "2026-03-01"): "1.0831"}"""

    def __init__(self, table):
        self._by_currency = {}
        for (currency, day), rate in table.items():
            self._by_currency.setdefault(currency, []).append((day, Decimal(rate)))
        for days in self._by_currency.values():
            days.sort()

    def rate(self, currency, day):
        if currency == "USD":
            return Decimal(1)
        known = [rate for d, rate in self._by_currency.get(currency, []) if d <= day]
        if not known:
            raise LookupError(f"no {currency} rate on or before {day}")
        return known[-1]


def to_usd(minor, currency, rate):
    """Smallest units of a currency -> US cents"""
    return round_minor(Decimal(minor).scaleb(2 - exponent(currency)) * rate)
