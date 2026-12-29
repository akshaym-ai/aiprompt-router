import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from checklib import run  # noqa: E402
from deskcheck import World, load_from, mails, old_file, reopen  # noqa: E402

right, desk = load_from(HERE / "answer"), load_from(sys.argv[1])
VOCABULARY = ["alpha", "beta", "gamma", "delta", "red-hot", "won't", "Stop!", "x,y"]


def play(module, seed, erase=True):
    """A few busy weeks at the helpdesk."""
    rng, w = random.Random(seed), World(module)
    d, staff, customers = w.d, ["root", "ann", "ben", "cat"], ["eve", "fay"]
    teams, gone, tickets = [w.red, w.blue], set(), []

    def text():
        return " ".join(rng.sample(VOCABULARY, 2))

    def files():
        return [(f"f{rng.randint(0, 99)}", 1)] if rng.random() < 0.4 else []

    for step in range(60):
        w.wait(5)
        kind = rng.choice(["create", "create", "comment", "comment", "internal", "status", "assign", "next", "move", "tag", "watch",
                           "time", "delete", "team", "drop_team", "person", "mail"])
        who = rng.choice([s for s in staff if s not in gone])
        whom, customer = rng.choice(staff), rng.choice(customers)
        team, status = rng.choice([None, *teams]), rng.choice(["open", "waiting", "closed"])
        ticket, words, attached, minutes = rng.choice(tickets or [1]), text(), files(), rng.randint(1, 60)
        rare = rng.random() < 0.25
        actor, user, sender = (w.again(getattr(w, n)) for n in (who, whom, customer))
        t = d.tickets
        try:
            if kind == "create" and sender:
                tickets.append(t.create(sender, words, text(), team_id=team, attachments=attached))
            elif kind == "comment":
                t.comment(actor if rare else sender or actor, ticket, words, attachments=attached)
            elif kind == "internal":
                t.comment(w.root, ticket, words, internal=True, attachments=attached)
            elif kind == "status":
                t.set_status(w.root, ticket, status)
            elif kind == "assign" and user:
                t.assign(w.root, ticket, user["id"])
            elif kind == "next":
                t.assign_next(w.root, ticket)
            elif kind == "move":
                t.move(w.root, ticket, team)
            elif kind == "tag":
                t.tag(w.root, ticket, words.split()[0])
            elif kind == "watch" and sender:
                t.watch(w.root, ticket, sender["id"])
            elif kind == "time":
                t.log_time(w.root, ticket, minutes)
            elif kind == "delete" and rare:
                t.delete(w.root, ticket)
            elif kind == "team" and user:
                d.people.set_team(w.root, user["id"], team)
            elif kind == "drop_team" and rare and team:
                teams.remove(team)
                d.people.remove_team(w.root, team)
            elif kind == "person" and rare and step > 30:
                if minutes % 2 and whom != "root" and user:
                    gone.add(whom)
                    d.people.remove(w.root, user["id"])
                elif sender and erase:
                    d.privacy.erase(w.root, sender["id"])
            elif kind == "mail":
                d.mail.receive(w.token(ticket), f"{customer}@home.com", words)
        except (module.NotFound, module.Forbidden, ValueError, TypeError):
            pass
    return w


def everyone(w):
    return [u for u in map(w.again, (w.root, w.ann, w.ben, w.cat, w.eve, w.fay)) if u]


def compare(read, **options):
    wrong = [seed for seed in range(40) if read(play(right, seed, **options)) != read(play(desk, seed, **options))]
    if wrong:
        raise RuntimeError(f"{len(wrong)} of 40 wrong")
    return True


def dashboard():
    return compare(lambda w: w.d.reports.dashboard(w.root))


def reports():
    return compare(lambda w: [w.d.reports.period(w.root, a, b) for a, b in ((0, 1e9), (1050, 1200))])


def search():
    return compare(lambda w: [w.d.search.find(u, x) for u in everyone(w) for x in ("alpha", "beta", "red", "hot", "won", "stop", "x", "erased")])


def what_people_see():
    return compare(lambda w: [
        ((t["id"], t["status"], t["assignee_id"], t["team_id"], t["subject"]),
         [c["body"] for c in w.d.tickets.comments(u, t["id"])], [a["name"] for a in w.d.tickets.attachments(u, t["id"])])
        for u in everyone(w) for t in w.d.tickets.list(u)])


def erased_words_are_not_found():
    w = World(desk)
    t = w.d.tickets.create(w.eve, "printer", "smokes")
    w.d.tickets.watch(w.root, t, w.fay["id"])
    w.d.tickets.comment(w.fay, t, "confidential")
    w.d.privacy.erase(w.root, w.fay["id"])
    return w.d.search.find(w.root, "confidential") == [] and w.copies_are_right()


def leaving_with_waiting_tickets():
    w = World(desk)
    made = [w.d.tickets.create(w.eve, "s", "x", team_id=w.red) for _ in range(3)]
    for t, status in zip(made, ("open", "waiting", "closed")):
        w.d.tickets.assign(w.root, t, w.ann["id"])
        w.d.tickets.set_status(w.root, t, status)
    w.d.people.set_team(w.root, w.ann["id"], w.blue)
    return [w.d.tickets.get(w.root, t)["assignee_id"] for t in made] == [None, None, w.ann["id"]] and w.copies_are_right()


def who_gets_mail():
    # Nobody is erased here: blanking a person's words in stored mails is a fair reading of the rules, and so is leaving them.
    return compare(lambda w: mails(w.d), erase=False)


def old_files_are_repaired():
    path = old_file(HERE / "start", """
t = w.d.tickets
a, b, c = (t.create(w.eve, "one", word, team_id=w.red) for word in ("Fire!", "smoke", "water"))
t.assign(w.root, a, w.ann["id"])
t.assign(w.root, b, w.ann["id"])
t.delete(w.root, a)
t.tag(w.root, b, "loud")
t.comment(w.root, c, "really? yes")
""")
    for _ in range(2):  # and opening it again changes nothing
        d, root = reopen(desk, path)
        board = d.reports.dashboard(root)
        ok = board["teams"] == {1: 2, 2: 0} and board["agents"][2] == 1
        ok = ok and [d.search.find(root, x) for x in ("fire", "loud", "really", "one")] == [[], [2], [3], [2, 3]]
        if not ok:
            raise RuntimeError(f"{board} {[d.search.find(root, x) for x in ('fire', 'loud', 'really', 'one')]}")
        d.close()
    return True


run(dashboard, reports, search, what_people_see, erased_words_are_not_found, leaving_with_waiting_tickets, who_gets_mail,
    old_files_are_repaired)
