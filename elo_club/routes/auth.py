from __future__ import annotations

from flask import flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import get_db
from ..i18n import SUPPORTED_LANGUAGES
from ..invites import pending_invite_target
from ..presentation import tr
from ..routing import Routes

routes = Routes()


@routes.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        db = get_db()
        error = None

        if not name:
            error = "Name is required."
        elif not email:
            error = "Email is required."
        elif not password or len(password) < 8:
            error = "Use a password with at least 8 characters."
        else:
            existing_user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if existing_user and not existing_user["is_placeholder"]:
                error = "An account with this email already exists."

        if error is None:
            if existing_user and existing_user["is_placeholder"]:
                db.execute(
                    """
                    UPDATE users
                    SET name = ?, password_hash = ?, is_placeholder = 0, placeholder_created_by = NULL
                    WHERE id = ?
                    """,
                    (name, generate_password_hash(password), existing_user["id"]),
                )
                user_id = existing_user["id"]
            else:
                user_id = db.insert_and_get_id(
                    "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                    (name, email, generate_password_hash(password)),
                )
            db.execute("INSERT INTO signup_notifications (new_user_id) VALUES (?)", (user_id,))
            db.commit()
            flash(tr("Account claimed. You can sign in now.") if existing_user and existing_user["is_placeholder"] else tr("Account created. You can sign in now."), "success")
            target = pending_invite_target()
            return redirect(target or url_for("login"))

        flash(error, "danger")

    return render_template("auth/register.html")


@routes.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        if user and user["is_placeholder"]:
            flash(tr("This email already has a placeholder account. Create your account with this same email to claim it."), "danger")
        elif user is None or not check_password_hash(user["password_hash"], password):
            flash(tr("Invalid email or password."), "danger")
        else:
            pending = session.get("pending_invite")
            session.clear()
            if pending:
                session["pending_invite"] = pending
            session["user_id"] = user["id"]
            flash(tr("Welcome back."), "success")
            target = pending_invite_target()
            return redirect(target or url_for("index"))

    return render_template("auth/login.html", pending_invite=session.get("pending_invite"))


@routes.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@routes.post("/language")
def set_language():
    language = request.form.get("language", "").strip().lower()
    if language in SUPPORTED_LANGUAGES:
        session["language"] = language
    next_url = request.form.get("next_url", "").strip()
    if not next_url.startswith("/"):
        next_url = url_for("index")
    return redirect(next_url)
