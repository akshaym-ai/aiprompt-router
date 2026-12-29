"""JSON for the outside world. Version 1 has clients we do not control: never remove or change a field, only add."""

from .policy import staff


class Api:
    def __init__(self, desk):
        self.desk = desk

    def user_v1(self, actor, user_id):
        u = self.desk.people.get(actor, user_id)
        teams = self.desk.people.teams_of(user_id)
        return {"id": u["id"], "email": u["email"], "name": u["name"], "role": u["role"],
                "team": teams[0] if teams else None, "teams": teams}

    def ticket_v1(self, actor, ticket_id):
        tickets = self.desk.tickets
        t = tickets.get(actor, ticket_id)
        out = {k: t[k] for k in ("id", "subject", "body", "status", "created_at", "closed_at")}
        out |= {"customer": t["customer_id"], "assignee": t["assignee_id"], "team": t["team_id"],
                "tags": tickets.tags(actor, ticket_id),
                "attachments": [{"name": a["name"], "size": a["size"]} for a in tickets.attachments(actor, ticket_id)],
                "comments": [{"id": c["id"], "author": c["author_id"], "body": c["body"], "created_at": c["created_at"]}
                             | ({"internal": bool(c["internal"])} if staff(actor) else {})
                             for c in tickets.comments(actor, ticket_id)]}
        return out
