import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from checklib import run  # noqa: E402
from deskcheck import World, load_from, old_file, reopen  # noqa: E402

desk = load_from(sys.argv[1])


def both(w):
    """Ann is in Red and Blue."""
    w.d.people.set_teams(w.root, w.ann["id"], [w.blue, w.red])
    return w.again(w.ann)


def setting_teams():
    w = World(desk)
    p = w.d.people
    ok = p.teams_of(w.ann["id"]) == [w.red] and p.teams_of(w.cat["id"]) == []
    both(w)
    ok = ok and p.teams_of(w.ann["id"]) == [w.red, w.blue]
    p.set_teams(w.root, w.ann["id"], [w.blue, w.blue])
    ok = ok and p.teams_of(w.ann["id"]) == [w.blue]
    both(w)
    p.set_team(w.root, w.ann["id"], w.red)
    ok = ok and p.teams_of(w.ann["id"]) == [w.red]
    p.set_team(w.root, w.ann["id"], None)
    return ok and p.teams_of(w.ann["id"]) == [] and p.teams_of(w.ben["id"]) == [w.blue]


def seeing_tickets():
    w = World(desk)
    t = w.d.tickets
    green = w.d.people.add_team(w.root, "Green")
    ids = [t.create(w.eve, "word", "x", team_id=team) for team in (w.red, w.blue, green, None)]
    ann = both(w)
    seen = [ids[0], ids[1], ids[3]]
    ok = [x["id"] for x in t.list(ann)] == seen and w.d.search.find(ann, "word") == seen and t.get(ann, ids[1])["id"] == ids[1]
    ok = ok and [x["id"] for x in t.list(w.ben)] == [ids[1], ids[3]] and w.raises(desk.NotFound, t.get, ann, ids[2])
    w.d.people.set_teams(w.root, w.ann["id"], [green])
    return ok and [x["id"] for x in t.list(w.again(w.ann))] == [ids[2], ids[3]]


def assigning():
    w = World(desk)
    t, p = w.d.tickets, w.d.people
    both(w)
    red, blue = t.create(w.eve, "r", "x", team_id=w.red), t.create(w.eve, "b", "x", team_id=w.blue)
    ok = [u["id"] for u in p.members(w.root, w.red)] == [w.ann["id"]]
    ok = ok and [u["id"] for u in p.members(w.root, w.blue)] == [w.ann["id"], w.ben["id"]]
    t.assign(w.root, red, w.ann["id"])
    ok = ok and t.assign_next(w.root, blue) == w.ben["id"] and w.raises(ValueError, t.assign, w.root, red, w.ben["id"])
    t.assign(w.root, blue, w.ann["id"])
    t.move(w.root, blue, w.red)  # she is in both, so she keeps it
    ok = ok and t.get(w.root, blue)["assignee_id"] == w.ann["id"]
    green = p.add_team(w.root, "Green")
    t.move(w.root, blue, green)
    return ok and t.get(w.root, blue)["assignee_id"] is None and w.copies_are_right()


def leaving_a_team():
    w = World(desk)
    t = w.d.tickets
    both(w)
    made = []
    for team, status in ((w.red, "open"), (w.blue, "waiting"), (w.blue, "closed"), (None, "open")):
        made.append(t.create(w.eve, "s", "x", team_id=team))
        t.assign(w.root, made[-1], w.ann["id"])
        t.set_status(w.root, made[-1], status)
    last = w.d.db.one("SELECT MAX(id) FROM audit")[0]
    w.d.people.set_teams(w.root, w.ann["id"], [w.red])
    a = w.ann["id"]
    ok = [t.get(w.root, x)["assignee_id"] for x in made] == [a, None, a, a] and w.copies_are_right()
    rows = w.d.db.all("SELECT * FROM audit WHERE id > ? AND ticket_id IS NOT NULL", last)
    ok = ok and {r["ticket_id"] for r in rows} == {made[1]}
    w.d.people.set_team(w.root, a, None)
    return ok and t.get(w.root, made[0])["assignee_id"] is None and t.get(w.root, made[3])["assignee_id"] == a and w.copies_are_right()


def removing_a_team():
    w = World(desk)
    both(w)
    x = w.d.tickets.create(w.eve, "s", "x", team_id=w.red)
    w.d.tickets.assign(w.root, x, w.ann["id"])
    w.d.people.remove_team(w.root, w.red)
    return (w.d.people.teams_of(w.ann["id"]) == [w.blue] and w.d.api.user_v1(w.root, w.ann["id"])["team"] == w.blue
            and w.d.tickets.get(w.root, x)["assignee_id"] == w.ann["id"] and "ann,agent,Blue\n" in w.d.csv.users_out(w.root)
            and w.copies_are_right())


def nothing_from_other_organisations():
    w = World(desk)
    other = w.d.people.create_org("Evil", "x@evil.com")
    theirs = w.d.people.add_team(other, "Evil team")
    s = w.d.people.set_teams
    return (w.raises(desk.NotFound, s, w.root, w.ann["id"], [w.blue, theirs]) and w.raises(desk.NotFound, s, other, w.ann["id"], [])
            and w.raises(desk.NotFound, s, w.root, w.ann["id"], [w.blue, 999]) and w.raises(desk.Forbidden, s, w.ann, w.ann["id"], [w.blue]))


def api_v1():
    w = World(desk)
    both(w)
    show = lambda u: w.d.api.user_v1(w.root, u["id"])  # noqa: E731
    return (show(w.ann) == {"id": w.ann["id"], "email": "ann@acme.com", "name": "ann", "role": "agent", "team": w.red,
                            "teams": [w.red, w.blue]} and show(w.cat)["team"] is None and show(w.cat)["teams"] == [])


def csv_files():
    w = World(desk)
    p, a = w.d.people, w.ann["id"]
    both(w)
    x = w.d.tickets.create(w.eve, "s", "x", team_id=w.blue)
    w.d.tickets.assign(w.root, x, a)
    text = w.d.csv.users_out(w.root)
    line = next(row for row in text.splitlines() if row.startswith("ann@"))
    ok = sorted(line.split(",")[3].split(";")) == ["Blue", "Red"]
    last = w.d.db.one("SELECT MAX(id) FROM audit")[0]
    w.d.csv.users_in(w.root, text)
    ok = ok and w.d.csv.users_out(w.root) == text and w.d.db.one("SELECT MAX(id) FROM audit")[0] == last
    w.d.csv.users_in(w.root, "email,name,role,team\nAnn@acme.com,ann,agent,Red; New\ngus@acme.com,Gus,agent,Blue;New;Red\n")
    names = {t["name"]: t["id"] for t in p.teams(w.root)}
    gus = next(u for u in p.list(w.root) if u["email"] == "gus@acme.com")
    ok = ok and p.teams_of(a) == [w.red, names["New"]] and p.teams_of(gus["id"]) == [w.red, w.blue, names["New"]]
    return ok and w.d.tickets.get(w.root, x)["assignee_id"] is None and w.copies_are_right()


def old_files_open():
    path = old_file(HERE / "start", "x = w.d.tickets.create(w.eve, 'one', 'uno', team_id=w.red)\nw.d.tickets.assign(w.root, x, w.ann['id'])")
    d, root = reopen(desk, path)
    ann, ben, cat = (next(u["id"] for u in d.people.list(root) if u["name"] == n) for n in ("ann", "ben", "cat"))
    ok = [d.people.teams_of(u) for u in (ann, ben, cat)] == [[1], [2], []]
    d.people.set_teams(root, ann, [1, 2])
    d.close()
    d, root = reopen(desk, path)
    return ok and d.people.teams_of(ann) == [1, 2] and [t["id"] for t in d.tickets.list(d.people.load(ann))] == [1]


run(setting_teams, seeing_tickets, assigning, leaving_a_team, removing_a_team, nothing_from_other_organisations, api_v1, csv_files,
    old_files_open)
