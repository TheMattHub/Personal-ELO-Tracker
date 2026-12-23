from __future__ import annotations

import base64
import re

from flask import Response, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from ..access import login_required
from ..db import get_db
from ..definitions import (
    AVATAR_COLORS,
    BASE_AVATAR_CHOICES,
    OPENING_IDEAS,
    TAGLINE_IDEAS,
    achievement_avatar_code,
    achievement_definitions_by_key,
)
from ..presentation import tr
from ..routing import Routes
from ..security import (
    check_attempts,
    record_failed_attempt,
    safe_next_url,
    start_session,
)
from ..services.achievements import (
    get_locked_avatar_choices,
    get_trophy_shelf,
    get_unlocked_reward_choices,
)
from ..services.avatars import read_uploaded_avatar
from .auth import password_error

routes = Routes()

COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")


@routes.route("/avatars/<int:user_id>.jpg")
@login_required
def uploaded_avatar(user_id: int):
    """Only for people who share a club, now or in the past, so nobody can page through every picture."""
    row = get_db().execute(
        """
        SELECT avatar_upload_data, avatar_upload_format, avatar_version
        FROM users
        WHERE id = ? AND (id = ? OR EXISTS (
            SELECT 1
            FROM memberships mine
            JOIN memberships theirs ON theirs.group_id = mine.group_id
            WHERE mine.user_id = ? AND mine.is_active = 1 AND theirs.user_id = users.id
        ))
        """,
        (user_id, g.user["id"], g.user["id"]),
    ).fetchone()
    if row is None or not row["avatar_upload_data"]:
        abort(404)
    response = Response(
        base64.b64decode(row["avatar_upload_data"]),
        mimetype=row["avatar_upload_format"] or "image/jpeg",
    )
    if request.args.get("v") and request.args["v"] == row["avatar_version"]:
        response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    else:
        response.headers["Cache-Control"] = "private, no-cache"
    response.add_etag()
    return response.make_conditional(request)


@routes.route("/account", methods=("GET", "POST"))
@login_required
def account():
    db = get_db()
    unlocked_titles, unlocked_reward_icons = get_unlocked_reward_choices(db, g.user["id"])
    reward_icon_codes = {item["code"] for item in unlocked_reward_icons}
    if request.method == "POST":
        name = request.form["name"].strip()[:80]
        try:
            # Strangers use the demo, so it takes no pictures from them.
            upload = None if g.user["is_guest"] else read_uploaded_avatar(request.files.get("avatar_upload"))
            if not name:
                raise ValueError("Name is required.")
        except ValueError as error:
            flash(tr(str(error)), "danger")
            return redirect(url_for("account"))
        uploaded_avatar_data, uploaded_avatar_format, uploaded_avatar_version = upload or (None, None, None)
        avatar_color = request.form["avatar_color"].strip()
        if not COLOR_PATTERN.fullmatch(avatar_color):
            avatar_color = "#b5472f"
        avatar_icon = request.form.get("avatar_icon", "initials").strip()
        selected_title = request.form.get("selected_title", "").strip() or None
        allowed_avatar_icons = {code for code, _ in BASE_AVATAR_CHOICES} | reward_icon_codes
        if uploaded_avatar_data:
            avatar_icon = "uploaded"
        elif avatar_icon == "uploaded" and request.form.get("remove_photo"):
            avatar_icon = "initials"
        elif avatar_icon == "uploaded" and not g.user["avatar_upload_data"]:
            avatar_icon = "initials"
        elif avatar_icon not in allowed_avatar_icons | {"uploaded"}:
            avatar_icon = "initials"
        if selected_title and selected_title not in unlocked_titles:
            selected_title = None
        db.execute(
            """
            UPDATE users
            SET name = ?, bio = ?, favorite_opening = ?, avatar_color = ?, avatar_icon = ?, tagline = ?, selected_title = ?,
                avatar_upload_data = COALESCE(?, avatar_upload_data),
                avatar_upload_format = COALESCE(?, avatar_upload_format),
                avatar_version = COALESCE(?, avatar_version)
            WHERE id = ?
            """,
            (
                name,
                request.form["bio"].strip()[:1000],
                request.form["favorite_opening"].strip()[:80],
                avatar_color,
                avatar_icon,
                request.form["tagline"].strip()[:80],
                selected_title,
                uploaded_avatar_data,
                uploaded_avatar_format,
                uploaded_avatar_version,
                g.user["id"],
            ),
        )
        if request.form.get("remove_photo") and not upload:
            db.execute(
                "UPDATE users SET avatar_upload_data = NULL, avatar_upload_format = NULL, avatar_version = NULL WHERE id = ?",
                (g.user["id"],),
            )
        db.commit()
        flash(tr("Profile updated."), "success")
        return redirect(url_for("account"))

    profile = db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    return render_template(
        "account.html",
        profile=profile,
        base_avatar_choices=BASE_AVATAR_CHOICES,
        reward_avatar_choices=unlocked_reward_icons,
        unlocked_titles=unlocked_titles,
        locked_avatar_choices=get_locked_avatar_choices(reward_icon_codes),
        shelf=get_trophy_shelf(db, g.user["id"], show_locked=True),
        avatar_colors=AVATAR_COLORS,
        tagline_ideas=[tr(idea) for idea in TAGLINE_IDEAS],
        opening_ideas=OPENING_IDEAS,
    )


@routes.post("/notifications/achievements/read")
@login_required
def mark_achievement_notifications_read():
    next_url = safe_next_url(request.form.get("next_url", "").strip(), url_for("index"))
    db = get_db()
    db.execute("UPDATE user_achievements SET is_seen = 1 WHERE user_id = ? AND is_seen = 0", (g.user["id"],))
    db.commit()
    return redirect(next_url)


@routes.post("/account/wear")
@login_required
def wear_achievement():
    """Put an earned achievement on the player card, as the title or as the picture."""
    db = get_db()
    key = request.form["achievement_key"]
    definition = achievement_definitions_by_key.get(key)
    earned = definition and db.execute(
        "SELECT 1 FROM user_achievements WHERE user_id = ? AND achievement_key = ?", (g.user["id"], key)
    ).fetchone()
    if not earned:
        abort(404)
    if request.form.get("as") == "picture":
        db.execute("UPDATE users SET avatar_icon = ? WHERE id = ?", (achievement_avatar_code(key), g.user["id"]))
        flash(tr("New picture. Very distinguished."), "success")
    else:
        db.execute("UPDATE users SET selected_title = ? WHERE id = ?", (definition["reward_title"], g.user["id"]))
        flash(tr("From now on, you are “{title}”.", title=tr(definition["reward_title"])), "success")
    db.execute("UPDATE user_achievements SET is_seen = 1 WHERE user_id = ? AND is_seen = 0", (g.user["id"],))
    db.commit()
    return redirect(safe_next_url(request.form.get("next_url", "").strip(), url_for("account")))


@routes.post("/account/password")
@login_required
def change_password():
    db = get_db()
    bucket = f"password:{g.user['id']}"
    check_attempts(bucket, limit=8)
    new_password = request.form["new_password"]
    if not check_password_hash(g.user["password_hash"], request.form["current_password"]):
        record_failed_attempt(bucket)
        flash(tr("Your current password is not right."), "danger")
    elif password_error(new_password):
        flash(tr(password_error(new_password)), "danger")
    else:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_password), g.user["id"]))
        db.commit()
        start_session(db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone())
        flash(tr("Password changed. Other devices were signed out."), "success")
    return redirect(url_for("account"))
