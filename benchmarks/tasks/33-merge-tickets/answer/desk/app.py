import time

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

    def close(self):
        self.db.conn.close()
