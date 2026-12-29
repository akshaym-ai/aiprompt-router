"""Mail that comes in. Every ticket has a reply token, and people answer very old mails."""

from .policy import NotFound


class Mail:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    def receive(self, reply_token, sender, body):
        """Adds the mail to its ticket as a comment and returns the comment id."""
        ticket = self.db.one("SELECT * FROM tickets WHERE reply_token = ?", reply_token)
        while ticket and ticket["merged_into"] is not None:
            ticket = self.db.one("SELECT * FROM tickets WHERE id = ?", ticket["merged_into"])
        if ticket and ticket["deleted_at"] is not None:
            ticket = None
        user = ticket and self.db.one("SELECT * FROM users WHERE org_id = ? AND email = ? AND deleted_at IS NULL",
                                      ticket["org_id"], sender.strip().lower())
        if not user:
            raise NotFound("no such ticket")
        return self.desk.tickets.comment(user, ticket["id"], body)
