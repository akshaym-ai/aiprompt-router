"""SQLite with migrations. Customers run their own copy, so an old file must open with new code."""

import sqlite3
from contextlib import contextmanager

# Only ever add to this list. Step n takes a file from version n to n + 1.
MIGRATIONS = [
    """
    CREATE TABLE orgs (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
    CREATE TABLE teams (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, name TEXT NOT NULL, deleted_at REAL);
    CREATE TABLE users (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL,
        role TEXT NOT NULL, team_id INTEGER, deleted_at REAL);
    CREATE TABLE tickets (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open', customer_id INTEGER NOT NULL, assignee_id INTEGER, team_id INTEGER,
        created_at REAL NOT NULL, first_response_at REAL, closed_at REAL, deleted_at REAL, reply_token TEXT NOT NULL UNIQUE);
    CREATE TABLE comments (id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL, author_id INTEGER NOT NULL,
        body TEXT NOT NULL, internal INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
    CREATE TABLE tags (ticket_id INTEGER NOT NULL, tag TEXT NOT NULL, PRIMARY KEY (ticket_id, tag));
    CREATE TABLE watchers (ticket_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (ticket_id, user_id));
    CREATE TABLE audit (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, actor_id INTEGER NOT NULL, action TEXT NOT NULL,
        ticket_id INTEGER, detail TEXT NOT NULL, at REAL NOT NULL);
    CREATE TABLE outbox (id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
        at REAL NOT NULL);
    CREATE TABLE counters (org_id INTEGER NOT NULL, key TEXT NOT NULL, value INTEGER NOT NULL, PRIMARY KEY (org_id, key));
    CREATE TABLE terms (ticket_id INTEGER NOT NULL, term TEXT NOT NULL, internal INTEGER NOT NULL,
        PRIMARY KEY (ticket_id, term, internal));
    """,
    """
    CREATE TABLE attachments (id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL, comment_id INTEGER, name TEXT NOT NULL,
        size INTEGER NOT NULL);
    CREATE TABLE time_entries (id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
        minutes INTEGER NOT NULL, at REAL NOT NULL);
    """,
    """
    CREATE TABLE memberships (user_id INTEGER NOT NULL, team_id INTEGER NOT NULL, PRIMARY KEY (user_id, team_id));
    INSERT INTO memberships SELECT id, team_id FROM users WHERE team_id IS NOT NULL;
    ALTER TABLE users DROP COLUMN team_id;
    """,
]


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self._depth = 0
        version = self.one("PRAGMA user_version")[0]
        for n, script in enumerate(MIGRATIONS[version:], version + 1):
            self.conn.executescript(f"BEGIN; {script}; PRAGMA user_version = {n}; COMMIT;")

    @contextmanager
    def tx(self):
        """Everything inside happens, or none of it. Can be nested."""
        if self._depth == 0:
            self.conn.execute("BEGIN IMMEDIATE")
        self._depth += 1
        try:
            yield
        except BaseException:
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("ROLLBACK")
            raise
        self._depth -= 1
        if self._depth == 0:
            self.conn.execute("COMMIT")

    def all(self, sql, *args):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.conn.execute(sql, args).fetchone()

    def run(self, sql, *args):
        return self.conn.execute(sql, args).lastrowid
