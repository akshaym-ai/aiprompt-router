from .clock import local_day


def statement(ledger, customer, month):
    """{currency: {"charged", "refunded", "balance"}} for one month like '2026-03'"""
    out = {}
    for e in ledger.entries:
        if e.customer != customer or e.account != "receivable":
            continue
        if local_day(e.at, e.timezone)[:7] != month:
            continue
        row = out.setdefault(e.currency, {"charged": 0, "refunded": 0, "balance": 0})
        if e.event_id.startswith("invoice:"):
            row["charged"] += e.amount
        else:
            row["refunded"] -= e.amount
        row["balance"] += e.amount
    return out
