from . import counters
from .policy import require_staff


class Reports:
    def __init__(self, desk):
        self.desk, self.db = desk, desk.db

    def dashboard(self, actor):
        """Unfinished tickets per team and per staff member, by id."""
        require_staff(actor)
        count, org = counters.unfinished, actor["org_id"]
        return {
            "teams": {t["id"]: count(self.desk, org, "team", t["id"]) for t in self.desk.people.teams(actor)},
            "agents": {u["id"]: count(self.desk, org, "agent", u["id"])
                       for u in self.desk.people.list(actor) if u["role"] != "customer"},
        }

    def period(self, actor, start, end):
        """Per team id (None for no team), for start <= time < end. Deleted tickets do not count."""
        require_staff(actor)
        blank = {"opened": 0, "closed": 0, "response_s": None, "minutes": 0}
        out = {None: dict(blank), **{t["id"]: dict(blank) for t in self.desk.people.teams(actor)}}
        live = "t.org_id = ? AND t.deleted_at IS NULL"
        for name, sql in (
            ("opened", f"SELECT team_id, COUNT(*) FROM tickets t WHERE {live} AND created_at >= ? AND created_at < ? GROUP BY 1"),
            ("closed", f"SELECT team_id, COUNT(*) FROM tickets t WHERE {live} AND closed_at >= ? AND closed_at < ? GROUP BY 1"),
            ("response_s", f"SELECT team_id, AVG(first_response_at - created_at) FROM tickets t WHERE {live}"
                           " AND first_response_at >= ? AND first_response_at < ? GROUP BY 1"),
            ("minutes", f"SELECT team_id, SUM(minutes) FROM time_entries e JOIN tickets t ON t.id = e.ticket_id WHERE t.org_id = ?"
                        " AND e.at >= ? AND e.at < ? GROUP BY 1"),
        ):
            for team_id, value in self.db.all(sql, actor["org_id"], start, end):
                out[team_id][name] = value
        return out
