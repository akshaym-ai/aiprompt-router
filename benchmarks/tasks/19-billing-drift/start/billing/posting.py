"""Turns invoices and refunds into ledger postings."""

from .fx import to_usd


def post_invoice(ledger, rates, invoice):
    rate = rates.rate(invoice.currency, invoice.day)
    total_usd = to_usd(invoice.total, invoice.currency, rate)
    tax_usd = sum(to_usd(t, invoice.currency, rate) for t in invoice.taxes)
    ledger.post(f"invoice:{invoice.order_id}", invoice.placed_at, invoice.timezone, invoice.customer, invoice.currency, [
        ("receivable", invoice.total, total_usd),
        ("revenue", -invoice.net, tax_usd - total_usd),
        ("tax", -invoice.tax, -tax_usd),
    ])


def post_refund(ledger, rates, invoice, event_id, at, before, after):
    """before and after are (net, tax) refunded on this invoice in total"""
    rate = rates.rate(invoice.currency, at.strftime("%Y-%m-%d"))

    def usd(net, tax):
        return to_usd(net + tax, invoice.currency, rate), to_usd(tax, invoice.currency, rate)

    total_usd, tax_usd = (a - b for a, b in zip(usd(*after), usd(*before)))
    net, tax = after[0] - before[0], after[1] - before[1]
    ledger.post(event_id, at, invoice.timezone, invoice.customer, invoice.currency, [
        ("receivable", -(net + tax), -total_usd),
        ("revenue", net, total_usd - tax_usd),
        ("tax", tax, tax_usd),
    ])
