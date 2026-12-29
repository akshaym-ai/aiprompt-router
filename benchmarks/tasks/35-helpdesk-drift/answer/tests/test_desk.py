import unittest

from desk import Desk, NotFound


class DeskTest(unittest.TestCase):
    def setUp(self):
        self.desk = Desk(now=lambda: 1000.0)
        self.admin = self.desk.people.create_org("Acme", "root@acme.com")
        self.team = self.desk.people.add_team(self.admin, "Billing")
        self.agent = self.desk.people.load(self.desk.people.add(self.admin, "ann@acme.com", "Ann", "agent", self.team))
        self.customer = self.desk.people.load(self.desk.people.add(self.admin, "bob@home.com", "Bob"))

    def test_create_comment_and_search(self):
        t = self.desk.tickets.create(self.customer, "Broken invoice", "It says zero")
        self.desk.tickets.comment(self.agent, t, "looks like fraud", internal=True)
        self.assertEqual(self.desk.search.find(self.agent, "fraud"), [t])
        self.assertEqual(self.desk.search.find(self.customer, "fraud"), [])
        self.assertEqual(self.desk.tickets.comments(self.customer, t), [])

    def test_dashboard(self):
        t = self.desk.tickets.create(self.customer, "a", "b", team_id=self.team)
        self.assertEqual(self.desk.tickets.assign_next(self.agent, t), self.agent["id"])
        self.assertEqual(self.desk.reports.dashboard(self.admin)["agents"][self.agent["id"]], 1)
        self.desk.tickets.set_status(self.agent, t, "closed")
        self.assertEqual(self.desk.reports.dashboard(self.admin)["teams"][self.team], 0)

    def test_other_org(self):
        t = self.desk.tickets.create(self.customer, "a", "b")
        other = self.desk.people.create_org("Evil", "x@evil.com")
        with self.assertRaises(NotFound):
            self.desk.tickets.get(other, t)

    def test_csv(self):
        text = self.desk.csv.users_out(self.admin)
        self.assertIn("ann@acme.com,Ann,agent,Billing", text)
        self.desk.csv.users_in(self.admin, text)
        self.assertEqual(self.desk.csv.users_out(self.admin), text)


if __name__ == "__main__":
    unittest.main()
