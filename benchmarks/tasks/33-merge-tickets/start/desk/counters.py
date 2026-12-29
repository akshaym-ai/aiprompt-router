"""How many unfinished tickets each agent and team has. Kept up to date on every change, because counting was too slow."""

UNFINISHED = ("open", "waiting")


def _add(desk, ticket, delta):
    if ticket["deleted_at"] is not None or ticket["status"] not in UNFINISHED:
        return
    for key in (f"agent:{ticket['assignee_id']}", f"team:{ticket['team_id']}"):
        if not key.endswith("None"):
            desk.db.run("INSERT INTO counters VALUES (?, ?, ?) ON CONFLICT DO UPDATE SET value = value + ?",
                        ticket["org_id"], key, delta, delta)


def moved(desk, before, after):
    """Call with the ticket row before and after any change. None means it did not exist."""
    if before:
        _add(desk, before, -1)
    if after:
        _add(desk, after, 1)


def unfinished(desk, org_id, kind, id):
    row = desk.db.one("SELECT value FROM counters WHERE org_id = ? AND key = ?", org_id, f"{kind}:{id}")
    return row[0] if row else 0
