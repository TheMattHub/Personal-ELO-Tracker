from __future__ import annotations

import base64

from flask import Response, flash, g, redirect, render_template, request, url_for

from ..access import login_required
from ..db import get_db
from ..definitions import BASE_AVATAR_CHOICES
from ..presentation import tr
from ..routing import Routes
from ..services.achievements import get_unlocked_achievements_for_user, get_unlocked_reward_choices
from ..services.avatars import normalize_uploaded_avatar

routes = Routes()


@routes.route("/avatars/<int:user_id>.jpg")
def uploaded_avatar(user_id: int):
    row = get_db().execute(
        "SELECT avatar_upload_data, avatar_upload_format FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None or not row["avatar_upload_data"]:
        return Response(status=404)
    return Response(
        base64.b64decode(row["avatar_upload_data"]),
        mimetype=row["avatar_upload_format"] or "image/jpeg",
    )


@routes.route("/account", methods=("GET", "POST"))
@login_required
def account():
    db = get_db()
    unlocked_titles, unlocked_reward_icons = get_unlocked_reward_choices(db, g.user["id"])
    reward_icon_codes = {item["code"] for item in unlocked_reward_icons}
    if request.method == "POST":
        avatar_color = request.form["avatar_color"].strip() or "#b5472f"
        avatar_icon = request.form.get("avatar_icon", "initials").strip()
        selected_title = request.form.get("selected_title", "").strip() or None
        uploaded_avatar_data, uploaded_avatar_format = normalize_uploaded_avatar(request.files.get("avatar_upload"))
        allowed_avatar_icons = {code for code, _ in BASE_AVATAR_CHOICES} | reward_icon_codes
        if uploaded_avatar_data:
            avatar_icon = "uploaded"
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
                avatar_upload_format = COALESCE(?, avatar_upload_format)
            WHERE id = ?
            """,
            (
                request.form["name"].strip(),
                request.form["bio"].strip(),
                request.form["favorite_opening"].strip(),
                avatar_color,
                avatar_icon,
                request.form["tagline"].strip(),
                selected_title,
                uploaded_avatar_data,
                uploaded_avatar_format,
                g.user["id"],
            ),
        )
        db.commit()
        flash(tr("Profile updated."), "success")
        return redirect(url_for("account"))

    profile = db.execute("SELECT * FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    unlocked_achievements = get_unlocked_achievements_for_user(db, g.user["id"])
    return render_template(
        "account.html",
        profile=profile,
        base_avatar_choices=BASE_AVATAR_CHOICES,
        reward_avatar_choices=unlocked_reward_icons,
        unlocked_titles=unlocked_titles,
        unlocked_achievements=unlocked_achievements,
    )


@routes.post("/notifications/achievements/read")
@login_required
def mark_achievement_notifications_read():
    next_url = request.form.get("next_url", "").strip()
    if not next_url.startswith("/"):
        next_url = url_for("index")
    db = get_db()
    db.execute("UPDATE user_achievements SET is_seen = 1 WHERE user_id = ? AND is_seen = 0", (g.user["id"],))
    db.commit()
    return redirect(next_url)
