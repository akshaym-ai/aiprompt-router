def shout(s):
    return s.upper() + "!"


def repeat(s, n=2):
    return s * n


def initials(name):
    return "".join(p[0] for p in name.split())
