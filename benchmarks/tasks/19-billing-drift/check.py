import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from checklib import run  # noqa: E402

HEADER = "order_id,customer,timezone,currency,placed_at,coupon,sku,qty,unit_price,discount_pct,tax_rate\n"
DECIMALS = {"JPY": 0, "KWD": 3}


def load_from(folder):
    for name in [m for m in sys.modules if m.split(".")[0] == "billing"]:
        del sys.modules[name]
    sys.path.insert(0, str(folder))
    try:
        from billing import Billing
        return Billing
    finally:
        sys.path.pop(0)


Answer, Solution = load_from(HERE / "answer"), load_from(sys.argv[1])


def make_case(rng):
    start = datetime(2026, 1, 25)
    rates = {(c, (start + timedelta(days=d)).strftime("%Y-%m-%d")): str(round(base * rng.uniform(0.8, 1.2), 6))
             for c, base in (("EUR", 1.1), ("JPY", 0.0067), ("KWD", 3.25)) for d in [0, *rng.sample(range(1, 70), 25)]}
    rows, refunds = [], []
    for n in range(25):
        currency = rng.choice(["USD", "EUR", "EUR", "JPY", "KWD"])
        places = DECIMALS.get(currency, 2)
        at = start + timedelta(days=rng.randint(2, 55), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        zone = rng.choice(["UTC", "Asia/Singapore", "America/Los_Angeles", "Europe/Paris"])
        coupon = rng.choice(["", "", f"{rng.uniform(1, 9) * (100 if places == 0 else 1):.{places}f}"])
        quantities = []
        for _ in range(rng.randint(1, 5)):
            digits = places + rng.choice([0, 0, 1, 2])
            price = f"{rng.uniform(0.1, 40) * (100 if places == 0 else 1):.{digits}f}"
            quantities.append(rng.randint(1, 9))
            rows.append(f"O{n},c{n % 4},{zone},{currency},{at.isoformat()},{coupon},s,{quantities[-1]},{price},"
                        f"{rng.choice(['0', '0', '12.5', '15', '33'])},{rng.choice(['0', '5', '7.25', '20'])}\n")
        left = list(quantities)
        for k in range(rng.randint(0, 4)):
            units = {i: rng.randint(0, q) if k < 3 else q for i, q in enumerate(left)}
            if rng.random() < 0.3:
                units = {0: min(1, left[0])}
            left = [q - units.get(i, 0) for i, q in enumerate(left)]
            refunds.append((f"O{n}", f"r{n}-{k}", units, at + timedelta(days=rng.randint(1, 12), hours=k)))
            if rng.random() < 0.2:
                refunds.append(refunds[-1])
    return rates, HEADER + "".join(rows), refunds


CASES = [make_case(random.Random(seed)) for seed in range(40)]


def play(app_class):
    for rates, text, refunds in CASES:
        app = app_class(rates)
        app.import_orders(text)
        yield app, [app.refund(*r) for r in refunds]


def compare(read):
    wrong = sum(read(*a) != read(*b) for a, b in zip(play(Answer), play(Solution)))
    if wrong:
        raise RuntimeError(f"{wrong} of {len(CASES)} wrong")
    return True


def invoices_and_text():
    return compare(lambda app, _: [
        (i.nets, i.taxes, i.total, i.day, app.invoice_text(i.order_id)) for i in (app.invoice(f"O{n}") for n in range(25))])


def refund_amounts():
    return compare(lambda _, amounts: amounts)


def ledger_balances():
    return compare(lambda app, _: [app.ledger.balance(a, c, who) for a in ("receivable", "revenue", "tax")
                                   for c in ("USD", "EUR", "JPY", "KWD") for who in (None, "c0", "c1", "c2", "c3")])


def ledger_in_usd():
    return compare(lambda app, _: [app.ledger.balance_usd(a, who) for a in ("receivable", "revenue", "tax")
                                   for who in (None, "c0", "c1", "c2", "c3")])


def statements():
    return compare(lambda app, _: [app.statement(f"c{n}", f"2026-0{m}") for n in range(4) for m in (1, 2, 3, 4)])


def exact_half():
    app = Solution({})
    app.import_orders(HEADER + "H,c,UTC,USD,2026-03-05T10:00:00,,s,1,1.005,0,0\nJ,c,UTC,USD,2026-03-05T10:00:00,,s,1,0.125,0,0\n")
    return app.invoice("H").total == 101 and app.invoice("J").total == 13


run(invoices_and_text, refund_amounts, ledger_balances, ledger_in_usd, statements, exact_half)
