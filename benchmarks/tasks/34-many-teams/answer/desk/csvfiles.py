"""Import and export for spreadsheets. What users_out writes, users_in can read."""

import csv
import io

from .policy import require_admin, require_staff


class CsvFiles:
    def __init__(self, desk):
        self.desk = desk

    def _write(self, rows):
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(rows)
        return out.getvalue()

    def users_out(self, actor):
        require_admin(actor)
        names = {t["id"]: t["name"] for t in self.desk.people.teams(actor)}
        return self._write([("email", "name", "role", "team"), *(
            (u["email"], u["name"], u["role"], ";".join(names[t] for t in self.desk.people.teams_of(u["id"]))) for u in self.desk.people.list(actor))])

    def users_in(self, actor, text):
        """Adds people and updates the teams of those who exist. Unknown teams are created. All or nothing."""
        require_admin(actor)
        people = self.desk.people
        with self.desk.db.tx():
            teams = {t["name"]: t["id"] for t in people.teams(actor)}
            known = {u["email"]: u for u in people.list(actor)}
            for row in csv.DictReader(io.StringIO(text)):
                names, email = [n.strip() for n in row["team"].split(";") if n.strip()], row["email"].strip().lower()
                for name in names:
                    if name not in teams:
                        teams[name] = people.add_team(actor, name)
                team_ids = sorted({teams[n] for n in names})
                if email not in known:
                    known[email] = people.get(actor, people.add(actor, email, row["name"], row["role"], team_ids=team_ids))
                elif people.teams_of(known[email]["id"]) != team_ids:
                    people.set_teams(actor, known[email]["id"], team_ids)

    def tickets_out(self, actor):
        require_staff(actor)
        rows = [("id", "subject", "status", "customer", "assignee", "team", "tags", "minutes")]
        emails = {u["id"]: u["email"] for u in self.desk.people.list(actor)}
        teams = {t["id"]: t["name"] for t in self.desk.people.teams(actor)}
        for t in self.desk.tickets.list(actor):
            minutes = self.desk.db.one("SELECT COALESCE(SUM(minutes), 0) FROM time_entries WHERE ticket_id = ?", t["id"])[0]
            rows.append((t["id"], t["subject"], t["status"], emails.get(t["customer_id"], ""), emails.get(t["assignee_id"], ""),
                         teams.get(t["team_id"], ""), ";".join(self.desk.tickets.tags(actor, t["id"])), minutes))
        return self._write(rows)
