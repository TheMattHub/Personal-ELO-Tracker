from __future__ import annotations

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from ..access import login_required
from ..db import get_db
from ..invites import add_member, find_invited_group
from ..presentation import tr
from ..routing import Routes
from ..security import start_session
from ..services.demo import (
    MAX_MEMBERS,
    DemoFull,
    create_guest,
    delete_expired,
    end_demo,
    is_demo_club,
    member_count,
    start_demo,
)

routes = Routes()


def demo_or_404() -> None:
    if not current_app.config["DEMO"]:
        abort(404)


def sign_guest_in(db, user_id: int) -> None:
    session.pop("pending_invite", None)
    start_session(db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


@routes.post("/demo")
def demo_start():
    """One click: a guest account and a sample club of their own. Nobody types an email."""
    demo_or_404()
    if g.user is not None:
        return redirect(url_for("index"))
    db = get_db()
    try:
        user_id = start_demo(db)
    except DemoFull as error:
        flash(str(error), "warning")
        return redirect(url_for("index"))
    db.commit()
    sign_guest_in(db, user_id)
    return redirect(url_for("index"))


@routes.post("/demo/join/<slug>/<invite_code>")
def demo_join(slug: str, invite_code: str):
    """A friend of a visitor, with nothing but a name."""
    demo_or_404()
    db = get_db()
    group = find_invited_group(db, slug, invite_code)
    if g.user is not None or not is_demo_club(group):
        return redirect(url_for("invite_link", slug=slug, invite_code=invite_code))
    if member_count(db, group["id"]) >= MAX_MEMBERS:
        flash(tr("This demo club is full."), "danger")
        return redirect(url_for("invite_link", slug=slug, invite_code=invite_code))
    user_id = create_guest(db, request.form.get("name", ""))
    add_member(db, group["id"], user_id)
    db.commit()
    sign_guest_in(db, user_id)
    flash(tr("You joined the club."), "success")
    return redirect(url_for("group_dashboard", slug=slug))


@routes.post("/demo/end")
@login_required
def demo_end():
    demo_or_404()
    if not g.user["is_guest"]:
        abort(404)
    db = get_db()
    end_demo(db, g.user["id"])
    db.commit()
    language = session.get("language")
    session.clear()
    if language:
        session["language"] = language
    flash(tr("Demo over. Thanks for playing!"), "success")
    return redirect(url_for("index"))


@routes.post("/demo/tidy")
def demo_tidy():
    """Called every night by cloudflare/front. Safe for anyone to call: it only deletes what is due."""
    demo_or_404()
    db = get_db()
    deleted = delete_expired(db)
    db.commit()
    return {"deleted": deleted}
