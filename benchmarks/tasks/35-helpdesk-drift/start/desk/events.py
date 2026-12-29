"""Every change leaves an audit row for us and an outbox row for the customer's webhooks."""

import json


def record(desk, actor, action, ticket_id=None, **detail):
    now, text = desk.now(), json.dumps(detail, sort_keys=True)
    desk.db.run("INSERT INTO audit (org_id, actor_id, action, ticket_id, detail, at) VALUES (?, ?, ?, ?, ?, ?)",
                actor["org_id"], actor["id"], action, ticket_id, text, now)
    payload = json.dumps({"action": action, "ticket": ticket_id, **detail}, sort_keys=True)
    desk.db.run("INSERT INTO outbox (org_id, kind, payload, at) VALUES (?, 'webhook', ?, ?)", actor["org_id"], payload, now)


def notify(desk, actor, ticket_id, text, internal=False):
    """Mail everyone following the ticket, except whoever did it. Customers never hear about internal things."""
    customer = desk.db.one("SELECT customer_id FROM tickets WHERE id = ?", ticket_id)[0]
    people = desk.db.all(
        "SELECT u.* FROM users u WHERE u.deleted_at IS NULL AND u.id != ? AND u.id IN (SELECT user_id FROM watchers WHERE"
        " ticket_id = ? UNION SELECT customer_id FROM tickets WHERE id = ? UNION SELECT assignee_id FROM tickets WHERE id = ?)"
        " ORDER BY u.id", actor["id"], ticket_id, ticket_id, ticket_id)
    for user in people:
        if internal and user["id"] == customer:
            continue
        payload = json.dumps({"to": user["email"], "ticket": ticket_id, "text": text}, sort_keys=True)
        desk.db.run("INSERT INTO outbox (org_id, kind, payload, at) VALUES (?, 'mail', ?, ?)", actor["org_id"], payload, desk.now())
