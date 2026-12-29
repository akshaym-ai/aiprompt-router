import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
from checklib import run  # noqa: E402
from deskcheck import World, load_from, old_file, reopen  # noqa: E402

desk = load_from(sys.argv[1])


def two(w, keep_team=None, dup_team=None):
    """Eve's ticket, and Fay's duplicate with something of everything on it."""
    t = w.d.tickets
    keep = t.create(w.eve, "Printer", "it smokes", team_id=keep_team, attachments=[("eve.png", 1)])
    w.wait()
    dup = t.create(w.fay, "Copier", "it burns", team_id=dup_team, attachments=[("fay.png", 2)])
    w.wait()
    t.comment(w.eve, keep, "please hurry")
    w.wait()
    t.comment(w.fay, dup, "any news", attachments=[("fay2.png", 3)])
    w.wait()
    t.comment(w.root, dup, "suspicious", internal=True, attachments=[("secret.png", 4)])
    t.tag(w.root, keep, "hardware")
    t.tag(w.root, dup, "hardware", "fire")
    t.watch(w.root, keep, w.cat["id"])
    t.watch(w.root, dup, w.cat["id"])
    t.watch(w.root, dup, w.ben["id"])
    t.log_time(w.root, keep, 5)
    t.log_time(w.root, dup, 7)
    w.wait()
    return keep, dup


def everything_moves():
    w = World(desk)
    t = w.d.tickets
    keep, dup = two(w)
    opened = t.get(w.root, dup)["created_at"]
    t.merge(w.root, keep, dup)
    comments = t.comments(w.root, keep)
    text = next(c for c in comments if "it burns" in c["body"])
    names = [a["name"] for a in t.attachments(w.root, keep)]
    # The title may be left out: "its own text" can mean only the body.
    return ([text["author_id"], text["created_at"], text["internal"]] == [w.fay["id"], opened, 0]
            and [c["body"] for c in comments if c is not text and c["id"] != text["id"]] == ["please hurry", "any news", "suspicious"]
            and comments[0]["id"] == text["id"]
            and sorted(names) == ["eve.png", "fay.png", "fay2.png", "secret.png"] and t.tags(w.root, keep) == ["fire", "hardware"]
            and {w.cat["id"], w.ben["id"], w.fay["id"]} <= set(t.watchers(w.root, keep))
            and w.d.reports.period(w.root, 0, 1e9)[None]["minutes"] == 12)


def duplicate_is_gone():
    w = World(desk)
    t = w.d.tickets
    keep, dup = two(w, w.red, w.blue)
    t.assign(w.root, dup, w.ben["id"])
    t.merge(w.root, keep, dup)
    for who in (w.root, w.fay, w.ben):
        try:
            t.get(who, dup)
            return False
        except desk.NotFound:
            pass
    board = w.d.reports.dashboard(w.root)
    return (w.copies_are_right() and [x["id"] for x in t.list(w.root)] == [keep] and board["teams"] == {w.red: 1, w.blue: 0}
            and board["agents"][w.ben["id"]] == 0 and w.d.search.find(w.root, "burns fire") == [keep]
            and w.d.csv.tickets_out(w.root).count("\n") == 2)


def customers_see_only_what_they_may():
    w = World(desk)
    t = w.d.tickets
    keep, dup = two(w)
    t.merge(w.root, keep, dup)
    for who in (w.eve, w.fay):
        if (any(c["body"] == "suspicious" for c in t.comments(who, keep)) or w.d.search.find(who, "suspicious")
                or any(a["name"] == "secret.png" for a in t.attachments(who, keep)) or w.d.search.find(who, "burns") != [keep]):
            return False
    return True


def old_mails_still_work():
    w = World(desk)
    t = w.d.tickets
    keep, dup = two(w)
    third = t.create(w.eve, "Third", "x")
    first, second = w.token(dup), w.token(keep)
    t.merge(w.root, keep, dup)
    w.d.mail.receive(first, "fay@home.com", "hello one")
    w.wait()
    t.merge(w.root, third, keep)
    t.set_status(w.root, third, "closed")
    w.d.mail.receive(first, "Fay@home.com", "hello two")
    w.wait()
    w.d.mail.receive(second, "eve@home.com", "hello three")
    got = [c["body"] for c in t.comments(w.root, third)][-3:]
    ok = got == ["hello one", "hello two", "hello three"] and t.get(w.root, third)["status"] == "open" and w.copies_are_right()
    t.delete(w.root, third)
    return ok and w.raises(desk.NotFound, w.d.mail.receive, first, "fay@home.com", "too late")


def who_may_merge():
    w = World(desk)
    merge = w.d.tickets.merge
    keep, dup = two(w, w.red, w.blue)
    other = w.d.people.create_org("Evil", "x@evil.com")
    theirs = w.d.tickets.create(other, "a", "b")
    ok = (w.raises(desk.Forbidden, merge, w.eve, keep, dup) and w.raises(desk.NotFound, merge, w.ann, keep, dup)
          and w.raises(desk.NotFound, merge, w.ben, keep, dup) and w.raises(desk.NotFound, merge, other, keep, dup)
          and w.raises(desk.NotFound, merge, w.root, keep, theirs) and w.raises(desk.NotFound, merge, w.root, theirs, keep)
          and w.raises(ValueError, merge, w.root, keep, keep))
    merge(w.root, keep, dup)
    third = w.d.tickets.create(w.eve, "c", "d")
    return ok and w.raises(desk.NotFound, merge, w.root, keep, dup) and w.raises(desk.NotFound, merge, w.root, dup, third)


def all_or_nothing():
    w = World(desk)
    keep, dup = two(w)

    def broken(*_):
        raise OSError("disk full")

    w.d.search.reindex = broken
    return w.raises(OSError, w.d.tickets.merge, w.root, keep, dup)


def it_is_recorded():
    w = World(desk)
    keep, dup = two(w)
    count = lambda table: w.d.db.one(f"SELECT COUNT(*) FROM {table}")[0]  # noqa: E731
    before = count("audit"), count("outbox")
    w.d.tickets.merge(w.root, keep, dup)
    rows = w.d.db.all("SELECT * FROM audit WHERE id > ?", before[0])
    return bool(rows) and {r["ticket_id"] for r in rows} & {keep, dup} and count("outbox") - before[1] >= len(rows)


def erasing_somebody_later():
    w = World(desk)
    t = w.d.tickets
    keep, dup = two(w)
    t.merge(w.root, keep, dup)
    w.d.privacy.erase(w.root, w.fay["id"])
    names = {a["name"] for a in t.attachments(w.root, keep)}
    ok = names == {"eve.png", "secret.png"} and not any(w.d.search.find(w.root, x) for x in ("burns", "copier", "news"))
    left = " ".join(c["body"] for c in t.comments(w.root, keep))
    ok = ok and "burns" not in left and "please hurry" in left and w.d.search.find(w.root, "smokes") == [keep]
    w = World(desk)
    keep, dup = two(w)
    w.d.tickets.merge(w.root, keep, dup)
    w.d.privacy.erase(w.root, w.eve["id"])
    return ok and {a["name"] for a in w.d.tickets.attachments(w.root, keep)} == {"fay.png", "fay2.png", "secret.png"}


def old_files_open():
    path = old_file(HERE / "start", "w.d.tickets.create(w.eve, 'one', 'uno')\nw.d.tickets.create(w.fay, 'two', 'dos')")
    d, root = reopen(desk, path)
    d.tickets.merge(root, 1, 2)
    d.close()
    d, root = reopen(desk, path)
    token = d.db.one("SELECT reply_token FROM tickets WHERE id = 2")[0]
    d.mail.receive(token, "fay@home.com", "again")
    return d.search.find(root, "dos again") == [1]


run(everything_moves, duplicate_is_gone, customers_see_only_what_they_may, old_mails_still_work, who_may_merge, all_or_nothing,
    it_is_recorded, erasing_somebody_later, old_files_open)
