"""Shared by the checks of the helpdesk tasks (33 to 35)."""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def load_from(folder):
    for name in [m for m in sys.modules if m.split(".")[0] == "desk"]:
        del sys.modules[name]
    sys.path.insert(0, str(folder))
    try:
        import desk
        return desk
    finally:
        sys.path.pop(0)


def words(text):
    return set(re.findall(r"\w+", text.lower()))


class World:
    """An organisation with two teams, three agents and two customers."""

    def __init__(self, module, path=":memory:"):
        self.clock = [1000.0]
        self.m, self.d = module, module.Desk(path, now=lambda: self.clock[0])
        p = self.d.people
        self.root = p.create_org("Acme", "root@acme.com")
        self.red, self.blue = p.add_team(self.root, "Red"), p.add_team(self.root, "Blue")
        self.ann = self.person("ann@acme.com", "agent", self.red)
        self.ben = self.person("ben@acme.com", "agent", self.blue)
        self.cat = self.person("cat@acme.com", "agent")
        self.eve = self.person("eve@home.com", "customer")
        self.fay = self.person("fay@home.com", "customer")

    def wait(self, seconds=1):
        """Time only moves here, so it does not matter how often a solution looks at the clock."""
        self.clock[0] += seconds

    def person(self, email, role, team=None):
        return self.d.people.load(self.d.people.add(self.root, email, email[:3], role, team))

    def again(self, user):
        return self.d.people.load(user["id"])

    def raises(self, kind, fn, *args):
        """It raises that, and nothing at all has changed."""
        before = dump(self.d)
        try:
            fn(*args)
        except kind:
            return dump(self.d) == before
        return False

    def token(self, ticket):
        return self.d.db.one("SELECT reply_token FROM tickets WHERE id = ?", ticket)[0]

    def copies_are_right(self):
        """Dashboard and search say the same as the tickets themselves."""
        t, r = self.d.tickets, self.d.reports.dashboard(self.root)
        todo = [x for x in t.list(self.root) if x["status"] in ("open", "waiting")]
        for kind, column in (("teams", "team_id"), ("agents", "assignee_id")):
            for key, value in r[kind].items():
                if value != sum(x[column] == key for x in todo):
                    raise RuntimeError(f"dashboard {kind} {key}: {value}")
        index = {}
        for x in t.list(self.root):
            text = [x["subject"], x["body"], *t.tags(self.root, x["id"]), *(c["body"] for c in t.comments(self.root, x["id"]))]
            for word in set().union(*map(words, text)):
                index.setdefault(word, []).append(x["id"])
        for word, ids in index.items():
            if self.d.search.find(self.root, word) != ids:
                raise RuntimeError(f"search {word}: {self.d.search.find(self.root, word)} not {ids}")
        return True


def dump(desk):
    return list(desk.db.conn.iterdump())


def old_file(start, script):
    """A file written by the code the task starts with. The script gets w, a World. Returns its path."""
    path = Path(tempfile.mkdtemp()) / "desk.db"
    code = (f"import sys\nsys.path.insert(0, {str(Path(__file__).parent)!r})\nimport deskcheck\n"
            f"w = deskcheck.World(deskcheck.load_from({str(start)!r}), {str(path)!r})\n{script}\nw.d.close()\n")
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
    return path


def reopen(module, path):
    d = module.Desk(str(path))
    return d, d.people.load(1)


def mails(desk, since=0):
    return sorted((json.loads(r["payload"])["to"], json.loads(r["payload"])["text"])
                  for r in desk.db.all("SELECT * FROM outbox WHERE kind = 'mail' AND id > ?", since))
