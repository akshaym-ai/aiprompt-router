"""Amounts are ints in the smallest unit of their currency."""

from decimal import ROUND_HALF_UP, Decimal

EXPONENTS = {"JPY": 0, "KRW": 0, "KWD": 3, "BHD": 3}


def exponent(currency):
    return EXPONENTS.get(currency, 2)


def round_minor(value):
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def parse_price(text):
    """'1,234.50' -> Decimal, in whole currency units"""
    return Decimal(text.replace(",", "").strip())


def to_minor(amount, currency):
    return round_minor(amount.scaleb(exponent(currency)))


def format_minor(minor, currency):
    return f"{Decimal(minor).scaleb(-exponent(currency)):.{exponent(currency)}f} {currency}"
