from . import events
from .policy import NotFound, require_admin

ROLES = ("customer", "agent", "admin")


class People:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    def create_org(self, name, admin_email):
        """Returns the first admin, as a user row."""
        with self.db.tx():
            org_id = self.db.run("INSERT INTO orgs (name) VALUES (?)", name)
            user_id = self.db.run("INSERT INTO users (org_id, email, name, role) VALUES (?, ?, ?, 'admin')",
                                  org_id, admin_email.lower(), admin_email)
        return self.load(user_id)

    def load(self, user_id):
        """The fresh row for somebody, to use as `actor`."""
        return self.db.one("SELECT * FROM users WHERE id = ? AND deleted_at IS NULL", user_id)

    def get(self, actor, user_id):
        row = self.db.one("SELECT * FROM users WHERE id = ? AND org_id = ? AND deleted_at IS NULL", user_id, actor["org_id"])
        if row is None:
            raise NotFound(f"user {user_id}")
        return row

    def list(self, actor):
        return self.db.all("SELECT * FROM users WHERE org_id = ? AND deleted_at IS NULL ORDER BY id", actor["org_id"])

    def team(self, actor, team_id):
        row = self.db.one("SELECT * FROM teams WHERE id = ? AND org_id = ? AND deleted_at IS NULL", team_id, actor["org_id"])
        if row is None:
            raise NotFound(f"team {team_id}")
        return row

    def teams(self, actor):
        return self.db.all("SELECT * FROM teams WHERE org_id = ? AND deleted_at IS NULL ORDER BY id", actor["org_id"])

    def members(self, actor, team_id):
        self.team(actor, team_id)
        return self.db.all("SELECT * FROM users WHERE team_id = ? AND role != 'customer' AND deleted_at IS NULL ORDER BY id",
                           team_id)

    def add_team(self, actor, name):
        require_admin(actor)
        with self.db.tx():
            team_id = self.db.run("INSERT INTO teams (org_id, name) VALUES (?, ?)", actor["org_id"], name)
            events.record(self.desk, actor, "team.created", team=team_id)
        return team_id

    def add(self, actor, email, name, role="customer", team_id=None):
        require_admin(actor)
        email = email.strip().lower()
        if role not in ROLES:
            raise ValueError(f"unknown role {role}")
        if self.db.one("SELECT 1 FROM users WHERE org_id = ? AND email = ? AND deleted_at IS NULL", actor["org_id"], email):
            raise ValueError(f"{email} already exists")
        if team_id is not None:
            self.team(actor, team_id)
        with self.db.tx():
            user_id = self.db.run("INSERT INTO users (org_id, email, name, role, team_id) VALUES (?, ?, ?, ?, ?)",
                                  actor["org_id"], email, name, role, team_id)
            events.record(self.desk, actor, "user.created", user=user_id)
        return user_id

    def set_team(self, actor, user_id, team_id):
        """Unfinished tickets of a team the person has left go back to that team, assigned to nobody."""
        require_admin(actor)
        self.get(actor, user_id)
        if team_id is not None:
            self.team(actor, team_id)
        with self.db.tx():
            self.db.run("UPDATE users SET team_id = ? WHERE id = ?", team_id, user_id)
            self._release(actor, "assignee_id = ? AND team_id IS NOT NULL AND team_id IS NOT ?", user_id, team_id)
            events.record(self.desk, actor, "user.team", user=user_id, team=team_id)

    def remove(self, actor, user_id):
        require_admin(actor)
        self.get(actor, user_id)
        with self.db.tx():
            self._release(actor, "assignee_id = ?", user_id)
            self.db.run("UPDATE users SET deleted_at = ? WHERE id = ?", self.desk.now(), user_id)
            self.db.run("DELETE FROM watchers WHERE user_id = ?", user_id)
            events.record(self.desk, actor, "user.removed", user=user_id)

    def remove_team(self, actor, team_id):
        """Its tickets stay with whoever has them, in no team."""
        require_admin(actor)
        self.team(actor, team_id)
        with self.db.tx():
            for t in self.db.all("SELECT id FROM tickets WHERE team_id = ? AND deleted_at IS NULL", team_id):
                self.desk.tickets._update(t["id"], team_id=None)
                events.record(self.desk, actor, "ticket.moved", t["id"], team=None)
            self.db.run("UPDATE users SET team_id = NULL WHERE team_id = ?", team_id)
            self.db.run("UPDATE teams SET deleted_at = ? WHERE id = ?", self.desk.now(), team_id)
            events.record(self.desk, actor, "team.removed", team=team_id)

    def _release(self, actor, where, *args):
        for t in self.db.all(f"SELECT id FROM tickets WHERE status = 'open' AND deleted_at IS NULL AND {where}", *args):
            self.db.run("UPDATE tickets SET assignee_id = NULL WHERE id = ?", t["id"])
            events.record(self.desk, actor, "ticket.assigned", t["id"], user=None)
