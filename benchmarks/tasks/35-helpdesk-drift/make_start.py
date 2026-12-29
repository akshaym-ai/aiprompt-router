"""Builds start/ from answer/ by planting the bugs. `python make_start.py DIR [only this bug number]`"""

import shutil
import sys
from pathlib import Path

REPAIR = [  # the answer also mends old files; the start does not know about that
    ("app.py", """        if self.db.rebuild_copies:
            self._rebuild_copies()

    def _rebuild_copies(self):
        \"\"\"Files written before the fixes have wrong counters and a stale search index.\"\"\"
        with self.db.tx():
            self.db.run("DELETE FROM counters")
            for t in self.db.all("SELECT * FROM tickets"):
                counters.moved(self, None, t)
                self.search.reindex(t["id"])
            self.db.run("PRAGMA user_version = 3")
""", ""),
    ("app.py", "from . import counters\n", ""),
    ("db.py", "        self.rebuild_copies = version < 3  # version 3 is version 2 with counters and search made right, see app.py\n", ""),
]
BUGS = [
    ("counters.py", 'if ticket["deleted_at"] is not None or ticket["status"] not in UNFINISHED:', 'if ticket["status"] not in UNFINISHED:'),
    ("people.py", """            self.desk.tickets._update(t["id"], assignee_id=None)
""", """            self.db.run("UPDATE tickets SET assignee_id = NULL WHERE id = ?", t["id"])
"""),
    ("people.py", "WHERE status != 'closed' AND deleted_at", "WHERE status = 'open' AND deleted_at"),
    ("tickets.py", """        rows = self.db.all("SELECT * FROM attachments WHERE ticket_id = ? ORDER BY id", ticket_id)
        return [r for r in rows if r["comment_id"] is None or r["comment_id"] in seen]
""", """        return self.db.all("SELECT * FROM attachments WHERE ticket_id = ? ORDER BY id", ticket_id)
"""),
    ("tickets.py", "        seen = {c[\"id\"] for c in self.comments(actor, ticket_id)}\n", "        self.get(actor, ticket_id)\n"),
    ("tickets.py", """            for tag in tags:
                self.db.run("INSERT OR IGNORE INTO tags VALUES (?, ?)", ticket_id, tag.strip().lower())
            self.desk.search.reindex(ticket_id)
""", """            self.desk.search.reindex(ticket_id)
            for tag in tags:
                self.db.run("INSERT OR IGNORE INTO tags VALUES (?, ?)", ticket_id, tag.strip().lower())
"""),
    ("privacy.py", """            written = self.db.all("SELECT DISTINCT ticket_id FROM comments WHERE author_id = ?"
                                  " UNION SELECT id FROM tickets WHERE customer_id = ?", user_id, user_id)
""", """            written = self.db.all("SELECT id FROM tickets WHERE customer_id = ?", user_id)
"""),
    ("events.py", """        if internal and user["role"] == "customer":""", """        if internal and user["id"] == customer:"""),
    ("events.py", "    people = desk.db.all(\n", """    customer = desk.db.one("SELECT customer_id FROM tickets WHERE id = ?", ticket_id)[0]
    people = desk.db.all(
"""),
    ("reports.py", "WHERE {live}\"\n                        \" AND e.at", "WHERE t.org_id = ?\"\n                        \" AND e.at"),
    ("search.py", "            (hidden if row[\"internal\"] else open_words).update(words(row[\"body\"]))",
     "            (hidden if row[\"internal\"] else open_words).update(row[\"body\"].lower().split())"),
]


def build(target, only=None):
    here = Path(__file__).parent
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(here / "answer", target, ignore=shutil.ignore_patterns("__pycache__"))
    pairs = {3: (3, 4), 4: (3, 4), 7: (7, 8), 8: (7, 8)}  # two halves of one bug
    chosen = range(len(BUGS)) if only is None else pairs.get(only, (only,))
    for name, right, wrong in [*(REPAIR if only is None else []), *(BUGS[n] for n in chosen)]:
        path = Path(target) / "desk" / name
        text = path.read_text()
        assert text.count(right) == 1, (name, right, text.count(right))
        path.write_text(text.replace(right, wrong))


if __name__ == "__main__":
    build(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
