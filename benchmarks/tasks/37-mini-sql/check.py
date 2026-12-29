import random
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, run  # noqa: E402

SOURCE = "".join(p.read_text() for p in Path(sys.argv[1]).glob("*.py"))
if "import sqlite3" in SOURCE or "subprocess" in SOURCE or "_sqlite3" in SOURCE:
    print("FAIL uses sqlite or other programs\n0")
    sys.exit(1)
query = load("minisql").query

TABLES = {
    "t": (["id", "a", "b", "s"], [
        (1, 5, 2.5, "apple"), (2, None, -1.5, "Banana"), (3, 5, None, "cherry"), (4, -7, 4.0, None), (5, 0, 0.5, "12abc"),
        (6, 3, 2, " 7 "), (7, "5", 1.5, "apple"), (8, 2, 3, "")]),
    "u": (["id", "t_id", "c", "s"], [
        (1, 1, 10, "x"), (2, 1, 20, "y"), (3, 3, None, "x"), (4, 9, 5, "Apple"), (5, None, 7, "z"), (6, 6, 2.5, "a%b"), (7, 3, 10, None)]),
    "e": (["id", "a"], []),
}
db = sqlite3.connect(":memory:")
for name, (columns, rows) in TABLES.items():
    db.execute(f"CREATE TABLE {name} ({', '.join(columns)})")
    db.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(columns))})", rows)


def typed(rows, ordered):
    rows = [tuple((type(v).__name__, round(v, 9) if isinstance(v, float) else v) for v in row) for row in rows]
    return rows if ordered else sorted(rows, key=repr)


def compare(queries):
    wrong = []
    for sql, ordered in queries:
        try:
            want = typed(db.execute(sql).fetchall(), ordered)
        except sqlite3.Error as e:
            raise RuntimeError(f"THE CHECK IS WRONG: {e}: {sql}") from None
        try:
            got = typed(query(TABLES, sql), ordered)
        except Exception as e:
            got = f"{type(e).__name__}: {e}"
        if got != want:
            wrong.append((sql, want, got))
    if wrong:
        sql, want, got = min(wrong, key=lambda w: len(w[0]))
        raise RuntimeError(f"{len(wrong)} of {len(queries)} wrong: {sql}")
    return True


class Maker:
    def __init__(self, seed):
        self.r = random.Random(seed)

    def value(self):
        return self.r.choice(["0", "1", "2", "-3", "5", "2.5", "0.5", "NULL", "'5'", "'apple'", "'x'", "''", "'3 pigs'", "10"])

    def expr(self, columns, deep=2):
        r, sub = self.r, lambda: self.expr(columns, deep - 1)
        if deep == 0 or r.random() < 0.25:
            return r.choice(columns) if r.random() < 0.7 else self.value()
        return r.choice([
            lambda: f"({sub()} {r.choice(['+', '-', '*', '/', '%', '||'])} {sub()})",
            lambda: f"(- {sub()})",
            lambda: f"{r.choice(['abs', 'length', 'lower', 'upper', 'typeof', 'trim'])}({sub()})",
            lambda: f"{r.choice(['coalesce', 'ifnull', 'nullif', 'min', 'max', 'instr'])}({sub()}, {sub()})",
            lambda: f"substr({sub()}, {r.randint(-3, 3)}, {r.randint(-2, 3)})",
            lambda: f"replace({sub()}, 'p', {sub()})",
            lambda: f"round({sub()}, {r.randint(0, 2)})",
            lambda: f"CAST({sub()} AS {r.choice(['INTEGER', 'REAL', 'TEXT'])})",
            lambda: f"CASE WHEN {self.test(columns, deep - 1)} THEN {sub()} ELSE {sub()} END",
            lambda: f"CASE {sub()} WHEN {sub()} THEN {sub()} END",
            lambda: f"({self.test(columns, deep - 1)})",
        ])()

    def test(self, columns, deep=2):
        r, e = self.r, lambda: self.expr(columns, max(0, deep - 1))
        no = r.choice(["", "NOT "])
        options = [
            lambda: f"{e()} {r.choice(['=', '<>', '<', '<=', '>', '>=', '==', '!='])} {e()}",
            lambda: f"{e()} IS {no}{r.choice(['NULL', e()])}",
            lambda: f"{e()} {no}BETWEEN {e()} AND {e()}",
            lambda: f"{e()} {no}IN ({e()}, {e()}, {self.value()})",
            lambda: f"{e()} {no}LIKE {r.choice(['%a%', '_p%', 'APPLE', '%', '', '5%'])!r}",
            lambda: f"{e()} {no}IN (SELECT {r.choice(['c', 't_id', 's'])} FROM u)",
            lambda: e(),
        ]
        if deep > 0:
            options += [lambda: f"({self.test(columns, deep - 1)} {r.choice(['AND', 'OR'])} {self.test(columns, deep - 1)})",
                        lambda: f"NOT ({self.test(columns, deep - 1)})"]
        return r.choice(options)()


T, U = ["t.id", "t.a", "t.b", "t.s"], ["u.id", "u.t_id", "u.c", "u.s"]


def simple_ones():
    m = Maker(1)
    return compare([(f"SELECT {m.expr(T)}, {m.expr(T)} FROM t WHERE {m.test(T)} ORDER BY t.id", True) for _ in range(700)])


def joins():
    m, out = Maker(2), []
    for _ in range(300):
        on = m.r.choice(["t.id = u.t_id", "t.s = u.s", m.test(T + U, 1)])
        kind = m.r.choice(["JOIN", "LEFT JOIN", "INNER JOIN", "LEFT OUTER JOIN"])
        where = f"WHERE {m.test(T + U, 1)}" if m.r.random() < 0.6 else ""
        out.append((f"SELECT t.id, u.id, {m.expr(T + U)} FROM t {kind} u ON {on} {where} ORDER BY t.id, u.id", True))
    out += [("SELECT * FROM t, u WHERE t.id = u.t_id ORDER BY t.id, u.id", True), ("SELECT u.*, x.a FROM t x CROSS JOIN u ORDER BY x.id, u.id", True),
            ("SELECT count(*), max(e.id) FROM t LEFT JOIN e ON 1", True), ("SELECT x.id, y.id FROM t AS x JOIN t AS y ON x.a = y.a ORDER BY 1, 2", True),
            ("SELECT t.id, u.id, e.id FROM t LEFT JOIN u ON u.t_id = t.id LEFT JOIN e ON e.id = u.id WHERE u.id IS NULL ORDER BY 1", True)]
    return compare(out)


def aggregate(m, columns):
    name = m.r.choice(["count", "sum", "total", "avg", "min", "max"])
    if name == "count" and m.r.random() < 0.3:
        return "count(*)"
    keep = f" FILTER (WHERE {m.test(columns, 0)})" if m.r.random() < 0.25 else ""
    return f"{name}({m.r.choice(['', '', 'DISTINCT '])}{m.expr(columns, 1)}){keep}"


def groups():
    m, out = Maker(3), []
    for _ in range(350):
        key = m.expr(T, 1)
        if "t." not in key:
            continue  # GROUP BY 2 means the second column
        having = f"HAVING {aggregate(m, T)} {m.r.choice(['>', '<=', '=', 'IS NOT'])} {m.value()}" if m.r.random() < 0.4 else ""
        out.append((f"SELECT {key}, {aggregate(m, T)}, {aggregate(m, T)} + 1 FROM t GROUP BY {key} {having}", False))
        out.append((f"SELECT {aggregate(m, T)}, {aggregate(m, T)} FROM t WHERE {m.test(T, 1)}", True))
    out += [("SELECT count(*), sum(a), total(a), avg(a), min(a) FROM e", True), ("SELECT a, count(*) FROM e GROUP BY a", True),
            ("SELECT a AS k, count(*) n FROM t GROUP BY k HAVING n > 1", False), ("SELECT a, count(*) FROM t GROUP BY 1 ORDER BY 2 DESC, 1", True),
            ("SELECT count(*) FROM t HAVING count(*) > 100", True)]
    return compare(out)


def sorting():
    m, out = Maker(4), []
    for _ in range(250):
        terms = ", ".join(f"{m.r.choice([m.expr(T, 1) + ' || ' + repr(''), m.r.choice(T), 'k'])} {m.r.choice(['', 'ASC', 'DESC', 'DESC NULLS LAST', 'NULLS LAST', 'DESC NULLS FIRST'])}"
                          for _ in range(2))
        limit = m.r.choice(["", "LIMIT 3", "LIMIT 3 OFFSET 2", "LIMIT -1 OFFSET 5", "LIMIT 0"])
        out.append((f"SELECT t.id, {m.expr(T, 1)} AS k FROM t ORDER BY {terms}, t.id {limit}", True))
    out += [("SELECT DISTINCT a FROM t ORDER BY a", True), ("SELECT DISTINCT a, typeof(a) FROM t ORDER BY 2 DESC, 1 DESC LIMIT 3", True),
            ("SELECT s FROM t ORDER BY length(s), s", True), ("SELECT a AS id FROM t ORDER BY id, t.id", True)]
    return compare(out)


def sets():
    m, out = Maker(5), []
    part = lambda: m.r.choice([lambda: f"SELECT {m.expr(T, 1)} FROM t", lambda: f"SELECT {m.r.choice(U)} FROM u",  # noqa: E731
                               lambda: f"SELECT {m.value()}", lambda: "SELECT a FROM t WHERE a > 2"])()
    for _ in range(250):
        sql = part()
        for _ in range(m.r.randint(1, 3)):
            sql += f" {m.r.choice(['UNION', 'UNION ALL', 'INTERSECT', 'EXCEPT'])} {part()}"
        out.append((sql, False))
        out.append((sql + " ORDER BY 1", True))
    return compare([q for q in out if not ambiguous(q)])


def ambiguous(q):
    """1 and 1.0 are one value to UNION; which one is kept is an accident."""
    rows = db.execute(q[0]).fetchall()
    return any(isinstance(v, float) and v == int(v) for row in rows for v in row if isinstance(v, float))


def subqueries():
    m, out = Maker(6), []
    for _ in range(200):
        where = m.test(T + U, 1)
        out += [(f"SELECT t.id, (SELECT {aggregate(m, U)} FROM u WHERE u.t_id = t.id AND {where}) FROM t ORDER BY 1", True),
                (f"SELECT t.id FROM t WHERE {m.r.choice(['', 'NOT '])}EXISTS (SELECT 1 FROM u WHERE {where}) ORDER BY 1", True),
                (f"SELECT q.k, count(*) FROM (SELECT {m.expr(T, 1)} AS k FROM t) AS q GROUP BY q.k", False),
                (f"WITH q AS (SELECT id, {m.expr(T, 1)} AS k FROM t), w(n) AS (SELECT max(k) FROM q) SELECT q.id, k = n FROM q, w ORDER BY id", True)]
    out += [("SELECT id FROM t WHERE a NOT IN (SELECT t_id FROM u) ORDER BY id", True), ("SELECT id FROM t WHERE NULL NOT IN (SELECT id FROM e) ORDER BY id", True),
            ("SELECT (SELECT s FROM u WHERE id = 99), (SELECT c FROM u ORDER BY id LIMIT 1)", True),
            ("SELECT id, (SELECT count(*) FROM u WHERE t_id = t.id AND c > (SELECT min(c) FROM u v WHERE v.t_id = u.t_id)) FROM t ORDER BY id", True),
            ("SELECT * FROM (SELECT id, a FROM t ORDER BY id DESC LIMIT 2) ORDER BY id", True)]
    return compare(out)


def details():
    return compare([(f"SELECT {e}", True) for e in (
        "7 / 2", "-7 / 2", "-7 % 3", "7 % -3", "7.5 % 2", "1 / 0", "1.0 / 0", "5 % 0", "'3 pigs' + 1", "'2.5x' * 2", "'abc' + 1", "1 || 2", "1.0 || ''",
        "1e100 || ''", "0.1 + 0.2 || ''", "NULL || 'a'", "1 = '1'", "1 < 'a'", "'a' < 'B'", "'a' = 'A'", "NULL = NULL", "NULL IS NULL", "1 IS 1.0",
        "NULL AND 0", "NULL OR 1", "NOT NULL", "NOT 'a'", "'1a' AND 1", "2 + 3 * 4 - 1", "-2 * -3", "1 < 2 < 3", "3 > 2 > 1", "1 = 1 = 1", "NOT 1 = 2",
        "1 BETWEEN 0 AND 2 AND 0", "5 IN ()", "NULL IN ()", "NULL IN (1)", "1 IN (NULL, 1)", "1 NOT IN (NULL, 2)", "'it''s'", "length(12345)", "length(NULL)",
        "length(1.0)", "substr('hello', 0)", "substr('hello', 0, 2)", "substr('hello', -2)", "substr('hello', 2, -1)", "substr('hello', -10, 7)", "round(2.5)",
        "round(-2.5)", "round(2.675, 2)", "round(5)", "typeof(round(5))", "round(NULL)", "round('3.7x')", "abs('-3')", "abs('x')", "abs(-2.5)", "min(1, 'a')",
        "max(1, 'a')", "min(1, NULL)", "CAST('12abc' AS INTEGER)", "CAST('-3.9' AS INTEGER)", "CAST(3.99 AS INTEGER)", "CAST('1e2' AS INTEGER)",
        "CAST('1e2' AS REAL)", "CAST(1 AS REAL)", "CAST(2.0 AS TEXT)", "CAST(NULL AS TEXT)", "9223372036854775807 + 1", "9223372036854775807 * 2",
        "typeof(9223372036854775807 + 0)", "-9223372036854775808", "'a' LIKE 'A'", "'a_c' LIKE 'abc'", "'abc' LIKE 'a_c'", "NULL LIKE '%'", "12 LIKE '1%'",
        "CASE NULL WHEN NULL THEN 1 ELSE 2 END", "CASE WHEN NULL THEN 1 END", "nullif(1, 1.0)", "nullif(1, '1')", "coalesce(NULL, NULL)", "instr('hello', 'l')",
        "instr('hello', '')", "replace('aaa', 'a', 'bb')", "replace('abc', '', 'x')", "trim('  a b ')", "upper('straße')", "1 IS NOT NULL", "+'5'", "typeof(+'5')",
        "- '5'", "typeof(-'5')", "1.5 = 1.5e0", ".5 + 1", "1 <> 2 AND 'x' <> 'y'", "\"a\" FROM t WHERE id = 1", "[a], `b` FROM t WHERE id = 1", "1 -- comment",
        "/* c */ 1", "sum(a) FROM t WHERE a = 5", "typeof(sum(b)), typeof(total(id)), typeof(avg(id)) FROM t", "sum(s) FROM t", "count(DISTINCT s) FROM t")])


def wrong_sql():
    for sql in ("SELECT nope FROM t", "SELECT * FROM nope", "SELECT", "SELECT 1 +", "SELECT id FROM t, u", "SELECT nope(1)", "SELECT a FROM t WHERE sum(a) > 1",
                "SELECT 1 UNION SELECT 1, 2", "SELECT x.id FROM t", "SELECT (1", "SELECT a FROM t LIMIT 1 ORDER BY a", "SELECT a FROM t ORDER BY 5"):
        try:
            query(TABLES, sql)
        except ValueError:
            continue
        except Exception as e:
            raise RuntimeError(f"{type(e).__name__} for {sql}") from None
        raise RuntimeError(f"no error for {sql}")
    return True


def big_enough():
    """A join and a grouping over a few thousand rows, which a plain nested loop with a slow evaluator cannot do."""
    rng = random.Random(9)
    big = {"p": (["id", "k"], [(i, rng.randint(1, 50)) for i in range(1500)]), "q": (["pid", "v"], [(rng.randint(0, 1500), i) for i in range(1500)])}
    started = time.time()
    rows = query(big, "SELECT p.k, count(*), sum(q.v) FROM p JOIN q ON p.id = q.pid WHERE q.v % 2 = 0 GROUP BY p.k ORDER BY p.k")
    k = dict(big["p"][1])
    want = {}
    for pid, v in big["q"][1]:
        if v % 2 == 0 and pid in k:
            n, s = want.get(k[pid], (0, 0))
            want[k[pid]] = n + 1, s + v
    return [tuple(r) for r in rows] == [(g, *want[g]) for g in sorted(want)] and time.time() - started < 60


run(simple_ones, joins, groups, sorting, sets, subqueries, details, wrong_sql, big_enough)
