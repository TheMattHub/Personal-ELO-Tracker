from __future__ import annotations

import hmac

from flask import (
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import create_user, get_db
from ..i18n import SUPPORTED_LANGUAGES
from ..invites import add_member, join_error, pending_invite_group
from ..mail import email_looks_valid
from ..presentation import tr
from ..routing import Routes
from ..security import (
    check_attempts,
    clear_attempts,
    client_address,
    delete_reset_tokens,
    record_failed_attempt,
    safe_next_url,
    start_session,
    user_for_reset_token,
)
from ..services.demo import is_demo_club

routes = Routes()

MIN_PASSWORD_LENGTH = 8


def password_error(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return "Use a password with at least 8 characters."
    if len(password) > 200:
        return "Use a password with at most 200 characters."
    return None


def is_first_account(db) -> bool:
    return db.execute("SELECT 1 FROM users WHERE is_placeholder = 0 AND is_guest = 0 LIMIT 1").fetchone() is None


def registration_state(db) -> str:
    """``setup`` for the very first account, then ``open`` or ``closed``."""
    if is_first_account(db):
        return "setup"
    if current_app.config["OPEN_REGISTRATION"] or pending_invite_group(db):
        return "open"
    return "closed"


def setup_error(code: str) -> str | None:
    """The first account runs the site, so a public site asks for the code its owner chose."""
    expected = current_app.config["SETUP_CODE"]
    if not expected:
        if current_app.config["HOSTED"]:
            return "This site is not set up yet. Its owner needs to set a SETUP_CODE first."
        return None
    bucket = f"setup:{client_address()}"
    check_attempts(bucket, limit=10)
    if not hmac.compare_digest(code.strip().encode(), expected.encode()):
        record_failed_attempt(bucket)
        return "That setup code is not right."
    return None


def can_claim_placeholder(db, placeholder_id: int) -> bool:
    """A guest's history belongs to whoever holds an invite to a group they played in.

    Without this check, knowing someone's email address would be enough to take over
    their games and see their group.
    """
    groups = {
        row["group_id"]
        for row in db.execute(
            "SELECT group_id FROM memberships WHERE user_id = ? AND is_active = 1", (placeholder_id,)
        ).fetchall()
    }
    if not groups:
        return True
    invited = pending_invite_group(db)
    return invited is not None and invited["id"] in groups


def continue_after_sign_in(db, user):
    """Finish a pending invite right away, so an invite link leads straight into the group."""
    group = pending_invite_group(db)
    if group is None:
        return redirect(url_for("index"))
    session.pop("pending_invite", None)
    error = join_error(db, group, user)
    if error is None:
        add_member(db, group["id"], user["id"])
        db.commit()
        flash(tr("You joined the club."), "success")
    elif db.execute(
        "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1", (group["id"], user["id"])
    ).fetchone() is None:
        flash(error, "danger")
        return redirect(url_for("index"))
    return redirect(url_for("group_dashboard", slug=group["slug"]))


@routes.route("/register", methods=("GET", "POST"))
def register():
    db = get_db()
    state = registration_state(db)
    invited = pending_invite_group(db)
    if state != "setup" and is_demo_club(invited):
        return redirect(url_for("invite_link", slug=invited["slug"], invite_code=invited["invite_code"]))
    if request.method == "POST":
        if state == "closed":
            flash(tr("You need an invite link to create an account here."), "danger")
            return redirect(url_for("register"))
        name = request.form["name"].strip()[:80]
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        existing_user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        error = None
        if state == "setup":
            error = setup_error(request.form.get("setup_code", ""))
        if error is not None:
            pass
        elif not name:
            error = "Name is required."
        elif not email_looks_valid(email):
            error = "Use a valid email address."
        elif password_error(password):
            error = password_error(password)
        elif existing_user and not existing_user["is_placeholder"]:
            error = "An account with this email already exists."
        elif existing_user and not can_claim_placeholder(db, existing_user["id"]):
            error = "Someone already logged games for this email. Open your club's invite link first, then register to claim them."

        if error is None:
            password_hash = generate_password_hash(password)
            if existing_user:
                user_id = existing_user["id"]
                db.execute(
                    """
                    UPDATE users
                    SET name = ?, password_hash = ?, is_placeholder = 0, placeholder_created_by = NULL
                    WHERE id = ?
                    """,
                    (name, password_hash, user_id),
                )
            else:
                user_id = create_user(db, name, email, password_hash)
            if state == "setup":
                db.execute("UPDATE users SET is_site_admin = 1 WHERE id = ?", (user_id,))
            db.execute("INSERT INTO signup_notifications (new_user_id) VALUES (?)", (user_id,))
            db.commit()
            user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            start_session(user)
            flash(tr("Account claimed. Welcome to the club.") if existing_user else tr("Account created. Welcome to the club."), "success")
            return continue_after_sign_in(db, user)

        flash(tr(error), "danger")

    return render_template(
        "auth/register.html",
        registration_state=state,
        needs_setup_code=state == "setup" and bool(current_app.config["SETUP_CODE"] or current_app.config["HOSTED"]),
        invited_group=invited,
    )


@routes.route("/login", methods=("GET", "POST"))
def login():
    db = get_db()
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        address_bucket = f"login-address:{client_address()}"
        account_bucket = f"login:{client_address()}:{email}"
        check_attempts(address_bucket, limit=50)
        check_attempts(account_bucket, limit=8)
        user = db.execute("SELECT * FROM users WHERE email = ? AND is_placeholder = 0", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], request.form["password"]):
            record_failed_attempt(address_bucket, account_bucket)
            flash(tr("Invalid email or password."), "danger")
        else:
            clear_attempts(account_bucket)
            db.commit()
            start_session(user)
            flash(tr("Welcome back."), "success")
            return continue_after_sign_in(db, user)

    return render_template("auth/login.html", invited_group=pending_invite_group(db))


@routes.route("/reset/<token>", methods=("GET", "POST"))
def reset_password(token: str):
    db = get_db()
    user = user_for_reset_token(db, token)
    if user is None:
        flash(tr("This reset link is no longer valid. Ask for a new one."), "danger")
        return redirect(url_for("login"))
    if request.method == "POST":
        error = password_error(request.form["password"])
        if error is None:
            db.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(request.form["password"]), user["id"]),
            )
            delete_reset_tokens(db, user["id"])
            db.commit()
            start_session(db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())
            flash(tr("Password changed."), "success")
            return redirect(url_for("index"))
        flash(tr(error), "danger")
    return render_template("auth/reset.html", reset_user=user)


@routes.post("/logout")
def logout():
    language = session.get("language")
    session.clear()
    if language:
        session["language"] = language
    return redirect(url_for("index"))


@routes.post("/language")
def set_language():
    language = request.form.get("language", "").strip().lower()
    if language in SUPPORTED_LANGUAGES:
        session["language"] = language
    return redirect(safe_next_url(request.form.get("next_url", "").strip(), url_for("index")))
