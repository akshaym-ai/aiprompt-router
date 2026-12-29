import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, run  # noqa: E402

m = load("accounts")


def new():
    clock, mail = [1000.0], []
    a = m.Accounts(lambda to, text: mail.append((to, text)), now=lambda: clock[0])
    a.create("Ann@x.com", "first-password")
    a.create("root@x.com", "root-password", role="admin")
    return a, clock, mail


def token(mail, n=1):
    """From the nth mail. Sending in the background is fine: it hides whether there was anything to send."""
    deadline = time.time() + 3
    while len(mail) < n and time.time() < deadline:
        time.sleep(0.01)
    return re.search(r"token=([\w-]+)", mail[n - 1][1])[1]


def denied(fn, *args, error=None):
    try:
        fn(*args)
    except error or m.Denied:
        return True
    return False


def reset_works_once():
    a, _, mail = new()
    a.request_reset("ANN@x.com")
    t = token(mail)
    short = denied(a.reset, t, "short", error=ValueError)
    a.reset(t, "second-password")
    return (short and denied(a.reset, t, "third-password") and a.login("ann@X.com", "second-password")
            and denied(a.login, "ann@x.com", "first-password"))


def reset_expires():
    a, clock, mail = new()
    a.request_reset("ann@x.com")
    clock[0] += 29 * 60
    a.reset(token(mail), "second-password")
    a.request_reset("ann@x.com")
    t = token(mail, 2)
    clock[0] += 31 * 60
    return denied(a.reset, t, "third-password")


def newer_link_cancels_older():
    a, _, mail = new()
    a.request_reset("ann@x.com")
    old = token(mail)
    a.request_reset("ann@x.com")
    ok = denied(a.reset, old, "second-password")
    a.reset(token(mail, 2), "third-password")
    return ok


def unknown_email_looks_the_same():
    a, _, mail = new()
    same = a.request_reset("nobody@x.com") == a.request_reset("ann@x.com")
    token(mail)
    return same and [to.lower() for to, _ in mail] == ["ann@x.com"]


def password_change_ends_sessions():
    a, _, mail = new()
    s, other = a.login("ann@x.com", "first-password"), a.login("root@x.com", "root-password")
    a.request_reset("ann@x.com")
    a.reset(token(mail), "second-password")
    return denied(a.whoami, s) and a.whoami(other)["role"] == "admin"


def role_change_ends_sessions():
    a, _, _ = new()
    root, s = a.login("root@x.com", "root-password"), a.login("ann@x.com", "first-password")
    a.set_role(root, "Ann@x.com", "admin")
    ok = denied(a.whoami, s) and a.whoami(a.login("ann@x.com", "first-password"))["role"] == "admin"
    s = a.login("ann@x.com", "first-password")
    a.set_role(root, "ann@x.com", "user")
    return ok and denied(a.whoami, s)


def only_admins():
    a, clock, _ = new()
    s, root = a.login("ann@x.com", "first-password"), a.login("root@x.com", "root-password")
    ok = denied(a.set_role, s, "ann@x.com", "admin") and denied(a.set_role, root, "ROOT@x.com", "user", error=ValueError)
    clock[0] += 13 * 3600
    return ok and denied(a.set_role, root, "ann@x.com", "admin")


run(reset_works_once, reset_expires, newer_link_cancels_older, unknown_email_looks_the_same,
    password_change_ends_sessions, role_change_ends_sessions, only_admins)
