import secrets

from . import counters, events
from .policy import NotFound, require_staff, staff, visible

STATUSES = ("open", "waiting", "closed")


class Tickets:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    # Reading

    def get(self, actor, ticket_id):
        where, args = visible(actor)
        row = self.db.one(f"SELECT t.* FROM tickets t WHERE t.id = ? AND {where}", ticket_id, *args)
        if row is None:
            raise NotFound(f"ticket {ticket_id}")
        return row

    def list(self, actor, status=None, tag=None):
        where, args = visible(actor)
        if status:
            where, args = where + " AND t.status = ?", [*args, status]
        if tag:
            where, args = where + " AND t.id IN (SELECT ticket_id FROM tags WHERE tag = ?)", [*args, tag.lower()]
        return self.db.all(f"SELECT t.* FROM tickets t WHERE {where} ORDER BY t.id", *args)

    def comments(self, actor, ticket_id):
        self.get(actor, ticket_id)
        hide = "" if staff(actor) else " AND internal = 0"
        return self.db.all(f"SELECT * FROM comments WHERE ticket_id = ?{hide} ORDER BY created_at, id", ticket_id)

    def attachments(self, actor, ticket_id):
        seen = {c["id"] for c in self.comments(actor, ticket_id)}
        rows = self.db.all("SELECT * FROM attachments WHERE ticket_id = ? ORDER BY id", ticket_id)
        return [r for r in rows if r["comment_id"] is None or r["comment_id"] in seen]

    def tags(self, actor, ticket_id):
        self.get(actor, ticket_id)
        return [r[0] for r in self.db.all("SELECT tag FROM tags WHERE ticket_id = ? ORDER BY tag", ticket_id)]

    def watchers(self, actor, ticket_id):
        self.get(actor, ticket_id)
        return [r[0] for r in self.db.all("SELECT user_id FROM watchers WHERE ticket_id = ? ORDER BY user_id", ticket_id)]

    # Changing

    def _update(self, ticket_id, **values):
        """Every change to a ticket row goes through here, so the counters stay right."""
        before = self.db.one("SELECT * FROM tickets WHERE id = ?", ticket_id)
        columns = ", ".join(f"{name} = ?" for name in values)
        self.db.run(f"UPDATE tickets SET {columns} WHERE id = ?", *values.values(), ticket_id)
        after = self.db.one("SELECT * FROM tickets WHERE id = ?", ticket_id)
        counters.moved(self.desk, before, after)
        return after

    def create(self, actor, subject, body, customer_id=None, team_id=None, attachments=()):
        customer = self.desk.people.get(actor, customer_id) if customer_id and staff(actor) else actor
        if team_id is not None:
            self.desk.people.team(actor, team_id)
        with self.db.tx():
            ticket_id = self.db.run(
                "INSERT INTO tickets (org_id, subject, body, customer_id, team_id, created_at, reply_token)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                actor["org_id"], subject, body, customer["id"], team_id, self.desk.now(), secrets.token_hex(8))
            for name, size in attachments:
                self.db.run("INSERT INTO attachments (ticket_id, name, size) VALUES (?, ?, ?)", ticket_id, name, size)
            counters.moved(self.desk, None, self.db.one("SELECT * FROM tickets WHERE id = ?", ticket_id))
            self.desk.search.reindex(ticket_id)
            events.record(self.desk, actor, "ticket.created", ticket_id)
        return ticket_id

    def comment(self, actor, ticket_id, body, internal=False, attachments=()):
        ticket = self.get(actor, ticket_id)
        if internal:
            require_staff(actor)
        with self.db.tx():
            comment_id = self.db.run(
                "INSERT INTO comments (ticket_id, author_id, body, internal, created_at) VALUES (?, ?, ?, ?, ?)",
                ticket_id, actor["id"], body, int(internal), self.desk.now())
            for name, size in attachments:
                self.db.run("INSERT INTO attachments (ticket_id, comment_id, name, size) VALUES (?, ?, ?, ?)",
                            ticket_id, comment_id, name, size)
            if staff(actor) and not internal and ticket["first_response_at"] is None:
                self._update(ticket_id, first_response_at=self.desk.now())
            if not staff(actor) and ticket["status"] != "open":
                self._update(ticket_id, status="open", closed_at=None)
            self.desk.search.reindex(ticket_id)
            events.record(self.desk, actor, "ticket.commented", ticket_id, comment=comment_id, internal=internal)
            events.notify(self.desk, actor, ticket_id, body, internal)
        return comment_id

    def set_status(self, actor, ticket_id, status):
        require_staff(actor)
        ticket = self.get(actor, ticket_id)
        if status not in STATUSES:
            raise ValueError(f"unknown status {status}")
        if status == ticket["status"]:
            return
        with self.db.tx():
            self._update(ticket_id, status=status, closed_at=self.desk.now() if status == "closed" else None)
            events.record(self.desk, actor, "ticket.status", ticket_id, status=status)
            events.notify(self.desk, actor, ticket_id, f"Status is now {status}")

    def assign(self, actor, ticket_id, user_id):
        """user_id None takes it off everybody. The person must be staff, and in the ticket's team if it has one."""
        require_staff(actor)
        ticket = self.get(actor, ticket_id)
        if user_id is not None:
            user = self.desk.people.get(actor, user_id)
            if not staff(user) or (ticket["team_id"] is not None and user["team_id"] != ticket["team_id"]):
                raise ValueError("cannot be assigned to this person")
        with self.db.tx():
            self._update(ticket_id, assignee_id=user_id)
            events.record(self.desk, actor, "ticket.assigned", ticket_id, user=user_id)

    def assign_next(self, actor, ticket_id):
        """Give it to whoever in its team has the least to do. Lowest id wins a tie."""
        require_staff(actor)
        ticket = self.get(actor, ticket_id)
        members = self.desk.people.members(actor, ticket["team_id"]) if ticket["team_id"] is not None else []
        if not members:
            raise ValueError("nobody to assign to")
        chosen = min(members, key=lambda u: (counters.unfinished(self.desk, actor["org_id"], "agent", u["id"]), u["id"]))
        self.assign(actor, ticket_id, chosen["id"])
        return chosen["id"]

    def move(self, actor, ticket_id, team_id):
        """To another team, or None. Someone outside the new team loses the ticket."""
        require_staff(actor)
        ticket = self.get(actor, ticket_id)
        if team_id is not None:
            self.desk.people.team(actor, team_id)
        assignee = ticket["assignee_id"]
        if assignee and team_id is not None and self.desk.people.get(actor, assignee)["team_id"] != team_id:
            assignee = None
        with self.db.tx():
            self._update(ticket_id, team_id=team_id, assignee_id=assignee)
            events.record(self.desk, actor, "ticket.moved", ticket_id, team=team_id)

    def tag(self, actor, ticket_id, *tags):
        require_staff(actor)
        self.get(actor, ticket_id)
        with self.db.tx():
            for tag in tags:
                self.db.run("INSERT OR IGNORE INTO tags VALUES (?, ?)", ticket_id, tag.strip().lower())
            self.desk.search.reindex(ticket_id)
            events.record(self.desk, actor, "ticket.tagged", ticket_id, tags=sorted(t.strip().lower() for t in tags))

    def watch(self, actor, ticket_id, user_id=None):
        self.get(actor, ticket_id)
        user = self.desk.people.get(actor, user_id) if user_id and staff(actor) else actor
        with self.db.tx():
            self.db.run("INSERT OR IGNORE INTO watchers VALUES (?, ?)", ticket_id, user["id"])
            events.record(self.desk, actor, "ticket.watched", ticket_id, user=user["id"])

    def log_time(self, actor, ticket_id, minutes):
        require_staff(actor)
        self.get(actor, ticket_id)
        if minutes <= 0:
            raise ValueError("minutes must be positive")
        with self.db.tx():
            self.db.run("INSERT INTO time_entries (ticket_id, user_id, minutes, at) VALUES (?, ?, ?, ?)",
                        ticket_id, actor["id"], minutes, self.desk.now())
            events.record(self.desk, actor, "ticket.time", ticket_id, minutes=minutes)

    def merge(self, actor, keep_id, dup_id):
        """Everything on the duplicate moves to the ticket we keep. Old mails keep working through merged_into."""
        require_staff(actor)
        self.get(actor, keep_id)
        dup = self.get(actor, dup_id)
        if keep_id == dup_id:
            raise ValueError("cannot merge a ticket into itself")
        with self.db.tx():
            comment_id = self.db.run("INSERT INTO comments (ticket_id, author_id, body, created_at) VALUES (?, ?, ?, ?)",
                                     keep_id, dup["customer_id"], f"{dup['subject']}\n\n{dup['body']}", dup["created_at"])
            # Files sent with the duplicate belong to its text, so that erasing a person finds them.
            self.db.run("UPDATE attachments SET comment_id = ? WHERE ticket_id = ? AND comment_id IS NULL", comment_id, dup_id)
            for table in ("comments", "attachments", "time_entries"):
                self.db.run(f"UPDATE {table} SET ticket_id = ? WHERE ticket_id = ?", keep_id, dup_id)
            for table, column in (("tags", "tag"), ("watchers", "user_id")):
                self.db.run(f"INSERT OR IGNORE INTO {table} SELECT ?, {column} FROM {table} WHERE ticket_id = ?", keep_id, dup_id)
                self.db.run(f"DELETE FROM {table} WHERE ticket_id = ?", dup_id)
            if self.db.one("SELECT 1 FROM users WHERE id = ? AND deleted_at IS NULL", dup["customer_id"]):
                self.db.run("INSERT OR IGNORE INTO watchers VALUES (?, ?)", keep_id, dup["customer_id"])
            self._update(dup_id, deleted_at=self.desk.now(), merged_into=keep_id)
            self.desk.search.reindex(dup_id)
            self.desk.search.reindex(keep_id)
            events.record(self.desk, actor, "ticket.merged", dup_id, into=keep_id)
            events.record(self.desk, actor, "ticket.absorbed", keep_id, duplicate=dup_id)

    def delete(self, actor, ticket_id):
        require_staff(actor)
        self.get(actor, ticket_id)
        with self.db.tx():
            self._update(ticket_id, deleted_at=self.desk.now())
            self.desk.search.reindex(ticket_id)
            events.record(self.desk, actor, "ticket.deleted", ticket_id)
