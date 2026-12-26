from .models import Entry


class Ledger:
    def __init__(self):
        self.entries = []
        self._seen = set()

    def post(self, event_id, at, timezone, customer, currency, rows):
        """rows: [(account, amount, usd)]. Posting the same event again does nothing."""
        if event_id in self._seen:
            return False
        if sum(r[1] for r in rows) or sum(r[2] for r in rows):
            raise ValueError(f"unbalanced posting {event_id}")
        self._seen.add(event_id)
        for account, amount, usd in rows:
            self.entries.append(Entry(event_id, at, timezone, customer, account, currency, amount, usd))
        return True

    def balance(self, account, currency, customer=None):
        return sum(e.amount for e in self._find(account, customer) if e.currency == currency)

    def balance_usd(self, account, customer=None):
        return sum(e.usd for e in self._find(account, customer))

    def _find(self, account, customer):
        return [e for e in self.entries if e.account == account and customer in (None, e.customer)]
