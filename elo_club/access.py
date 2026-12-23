from __future__ import annotations

from functools import wraps

from flask import flash, g, redirect, url_for

from .db import get_db
from .presentation import tr


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash(tr("Please sign in to continue."), "warning")
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def group_membership_or_404(slug: str):
    db = get_db()
    group = db.execute(
        """
        SELECT g.*, m.role AS membership_role
        FROM groups_workspace g
        JOIN memberships m ON m.group_id = g.id
        WHERE g.slug = ? AND m.user_id = ? AND m.is_active = 1
        """,
        (slug, g.user["id"]),
    ).fetchone()
    if group is None:
        raise PermissionError
    return group


def group_admin_required(group) -> None:
    if group["membership_role"] not in {"owner", "admin"}:
        raise PermissionError


def site_admin_required(view):
    """Site admins run the installation: they see every account, exports and imports."""

    @wraps(view)
    @login_required
    def wrapped_view(**kwargs):
        if not g.user["is_site_admin"]:
            raise PermissionError
        return view(**kwargs)

    return wrapped_view


def owner_group_or_none(group_id: int):
    return get_db().execute(
        """
        SELECT g.*
        FROM groups_workspace g
        JOIN memberships m ON m.group_id = g.id
        WHERE g.id = ? AND m.user_id = ? AND m.role = 'owner' AND m.is_active = 1
        """,
        (group_id, g.user["id"]),
    ).fetchone()
