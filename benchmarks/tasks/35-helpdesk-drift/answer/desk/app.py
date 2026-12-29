import time

from . import counters
from .api import Api
from .csvfiles import CsvFiles
from .db import Database
from .mail import Mail
from .people import People
from .privacy import Privacy
from .reports import Reports
from .search import Search
from .tickets import Tickets


class Desk:
    def __init__(self, path=":memory:", now=time.time):
        self.db, self.now = Database(path), now
        self.search = Search(self)
        self.people = People(self)
        self.tickets = Tickets(self)
        self.mail = Mail(self)
        self.reports = Reports(self)
        self.api = Api(self)
        self.csv = CsvFiles(self)
        self.privacy = Privacy(self)
        if self.db.rebuild_copies:
            self._rebuild_copies()

    def _rebuild_copies(self):
        """Files written before the fixes have wrong counters and a stale search index."""
        with self.db.tx():
            self.db.run("DELETE FROM counters")
            for t in self.db.all("SELECT * FROM tickets"):
                counters.moved(self, None, t)
                self.search.reindex(t["id"])
            self.db.run("PRAGMA user_version = 3")

    def close(self):
        self.db.conn.close()
