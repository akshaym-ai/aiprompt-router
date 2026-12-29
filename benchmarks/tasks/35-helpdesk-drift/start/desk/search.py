import re

from .policy import staff, visible


def words(text):
    return set(re.findall(r"\w+", text.lower()))


class Search:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    def reindex(self, ticket_id):
        """Call after any change to a ticket's words."""
        t = self.db.one("SELECT * FROM tickets WHERE id = ?", ticket_id)
        self.db.run("DELETE FROM terms WHERE ticket_id = ?", ticket_id)
        if t["deleted_at"] is not None:
            return
        open_words = words(t["subject"]) | words(t["body"])
        for row in self.db.all("SELECT tag FROM tags WHERE ticket_id = ?", ticket_id):
            open_words |= words(row["tag"])
        hidden = set()
        for row in self.db.all("SELECT * FROM comments WHERE ticket_id = ?", ticket_id):
            (hidden if row["internal"] else open_words).update(row["body"].lower().split())
        for found, internal in ((open_words, 0), (hidden, 1)):
            for word in found:
                self.db.run("INSERT INTO terms VALUES (?, ?, ?)", ticket_id, word, internal)

    def find(self, actor, text):
        """Ids of the tickets you may see that have every word. Customers do not match on internal comments."""
        where, args = visible(actor)
        hide = "" if staff(actor) else " AND internal = 0"
        for word in sorted(words(text)):
            where += f" AND t.id IN (SELECT ticket_id FROM terms WHERE term = ?{hide})"
            args = [*args, word]
        return [r[0] for r in self.db.all(f"SELECT t.id FROM tickets t WHERE {where} ORDER BY t.id", *args)]
