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
        return self.db.all("SELECT * FROM users WHERE id IN (SELECT user_id FROM memberships WHERE team_id = ?)"
                           " AND role != 'customer' AND deleted_at IS NULL ORDER BY id", team_id)

    def teams_of(self, user_id):
        return [r[0] for r in self.db.all("SELECT team_id FROM memberships WHERE user_id = ? ORDER BY team_id", user_id)]

    def add_team(self, actor, name):
        require_admin(actor)
        with self.db.tx():
            team_id = self.db.run("INSERT INTO teams (org_id, name) VALUES (?, ?)", actor["org_id"], name)
            events.record(self.desk, actor, "team.created", team=team_id)
        return team_id

    def add(self, actor, email, name, role="customer", team_id=None, team_ids=()):
        require_admin(actor)
        email = email.strip().lower()
        if role not in ROLES:
            raise ValueError(f"unknown role {role}")
        if self.db.one("SELECT 1 FROM users WHERE org_id = ? AND email = ? AND deleted_at IS NULL", actor["org_id"], email):
            raise ValueError(f"{email} already exists")
        team_ids = {*team_ids, *([] if team_id is None else [team_id])}
        for t in team_ids:
            self.team(actor, t)
        with self.db.tx():
            user_id = self.db.run("INSERT INTO users (org_id, email, name, role) VALUES (?, ?, ?, ?)",
                                  actor["org_id"], email, name, role)
            for t in team_ids:
                self.db.run("INSERT INTO memberships VALUES (?, ?)", user_id, t)
            events.record(self.desk, actor, "user.created", user=user_id)
        return user_id

    def set_team(self, actor, user_id, team_id):
        """Only this team, or none."""
        self.set_teams(actor, user_id, [] if team_id is None else [team_id])

    def set_teams(self, actor, user_id, team_ids):
        """Unfinished tickets of a team the person has left go back to that team, assigned to nobody."""
        require_admin(actor)
        self.get(actor, user_id)
        team_ids = sorted(set(team_ids))
        for t in team_ids:
            self.team(actor, t)
        with self.db.tx():
            self.db.run("DELETE FROM memberships WHERE user_id = ?", user_id)
            for t in team_ids:
                self.db.run("INSERT INTO memberships VALUES (?, ?)", user_id, t)
            self._release(actor, "assignee_id = ? AND team_id IS NOT NULL AND team_id NOT IN"
                                 " (SELECT team_id FROM memberships WHERE user_id = ?)", user_id, user_id)
            events.record(self.desk, actor, "user.team", user=user_id, team=team_ids[0] if team_ids else None, teams=team_ids)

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
            self.db.run("DELETE FROM memberships WHERE team_id = ?", team_id)
            self.db.run("UPDATE teams SET deleted_at = ? WHERE id = ?", self.desk.now(), team_id)
            events.record(self.desk, actor, "team.removed", team=team_id)

    def _release(self, actor, where, *args):
        for t in self.db.all(f"SELECT id FROM tickets WHERE status != 'closed' AND deleted_at IS NULL AND {where}", *args):
            self.desk.tickets._update(t["id"], assignee_id=None)
            events.record(self.desk, actor, "ticket.assigned", t["id"], user=None)
