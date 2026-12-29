"""Who may see and do what. Rules are in docs/rules.md."""


class Forbidden(Exception):
    pass


class NotFound(Exception):
    """Also raised for things that exist but that you may not see."""


def staff(actor):
    return actor["role"] in ("agent", "admin")


def require_staff(actor):
    if not staff(actor):
        raise Forbidden("staff only")


def require_admin(actor):
    if actor["role"] != "admin":
        raise Forbidden("admins only")


def visible(actor):
    """SQL condition and values for the tickets (as `t`) this person may see."""
    sql, args = "t.org_id = ? AND t.deleted_at IS NULL", [actor["org_id"]]
    if actor["role"] == "agent":
        sql += (" AND (t.team_id IS NULL OR t.assignee_id = ?"
                " OR t.team_id IN (SELECT team_id FROM memberships WHERE user_id = ?))")
        args += [actor["id"], actor["id"]]
    elif actor["role"] == "customer":
        sql += " AND (t.customer_id = ? OR t.id IN (SELECT ticket_id FROM watchers WHERE user_id = ?))"
        args += [actor["id"], actor["id"]]
    return sql, args
