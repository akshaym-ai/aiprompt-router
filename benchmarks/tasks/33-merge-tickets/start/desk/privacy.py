from . import events
from .policy import require_admin


class Privacy:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    def erase(self, actor, user_id):
        """The right to be forgotten: their words and their name go, the numbers stay."""
        require_admin(actor)
        self.desk.people.get(actor, user_id)
        with self.db.tx():
            written = self.db.all("SELECT DISTINCT ticket_id FROM comments WHERE author_id = ?"
                                  " UNION SELECT id FROM tickets WHERE customer_id = ?", user_id, user_id)
            self.db.run("DELETE FROM attachments WHERE comment_id IN (SELECT id FROM comments WHERE author_id = ?)"
                        " OR (comment_id IS NULL AND ticket_id IN (SELECT id FROM tickets WHERE customer_id = ?))", user_id, user_id)
            self.db.run("UPDATE comments SET body = '[erased]' WHERE author_id = ?", user_id)
            self.db.run("UPDATE tickets SET subject = '[erased]', body = '[erased]' WHERE customer_id = ?", user_id)
            for row in written:
                self.desk.search.reindex(row[0])
            self.desk.people.remove(actor, user_id)
            self.db.run("UPDATE users SET email = ?, name = '[erased]' WHERE id = ?", f"erased-{user_id}", user_id)
            events.record(self.desk, actor, "user.erased", user=user_id)
