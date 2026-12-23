"""Request hooks, template helpers and error handlers, attached by ``register_hooks``."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import (
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.exceptions import HTTPException

from .assets import add_static_version
from .db import get_db
from .definitions import BASE_AVATAR_CHOICES
from .i18n import SUPPORTED_LANGUAGES
from .presentation import (
    achievement_reward_asset,
    ago_label,
    avatar_asset,
    challenge_status_label,
    day_label,
    game_type_label,
    language_flag,
    match_result_label,
    match_role_summary,
    match_side_label,
    month_label,
    role_label,
    time_control_label,
    time_control_preset_value,
    tr,
    treat_breakdown,
    treat_label,
    ui_icon,
)
from .security import add_security_headers, load_session_user, reject_cross_site_writes
from .services.achievements import get_pending_achievement_unlocks
from .services.demo import DAILY_LIMIT, count_writes, is_demo_club, limit_visitors
from .services.members import get_user_groups
from .services.play import empty_chairs, player_to_act, seat_of, side_name, waiting_for_user


def register_hooks(app) -> None:
    app.before_request(reject_cross_site_writes)
    app.after_request(add_security_headers)
    app.url_defaults(add_static_version)

    @app.before_request
    def load_language() -> None:
        session_language = session.get("language")
        if session_language in SUPPORTED_LANGUAGES:
            g.lang = session_language
        else:
            g.lang = request.accept_languages.best_match(list(SUPPORTED_LANGUAGES.keys())) or current_app.config["DEFAULT_LANGUAGE"]

    @app.before_request
    def load_theme() -> None:
        cookie_theme = request.cookies.get("theme")
        g.theme = cookie_theme if cookie_theme in {"light", "dark"} else "light"

    @app.before_request
    def load_logged_in_user() -> None:
        g.user = None if request.endpoint == "static" else load_session_user()

    if app.config["DEMO"]:
        app.before_request(limit_visitors)
        app.after_request(count_writes)

    @app.before_request
    def load_pending_achievement_unlocks() -> None:
        g.pending_achievement_unlocks = []
        if getattr(g, "user", None):
            g.pending_achievement_unlocks = get_pending_achievement_unlocks(get_db(), g.user["id"])

    @app.context_processor
    def inject_helpers():
        def avatar_initials(name: str) -> str:
            parts = [part for part in name.split() if part]
            return "".join(part[0] for part in parts[:2]).upper() or "?"

        def achievement_badge(title: str) -> dict[str, str]:
            badge_map = {
                "Table Boss": {"icon": ui_icon("badge-crown"), "tone": "gold"},
                "Draw Specialist": {"icon": ui_icon("badge-shield"), "tone": "slate"},
                "Giant Killer": {"icon": ui_icon("badge-sword"), "tone": "ember"},
                "Heat Check": {"icon": ui_icon("badge-bolt"), "tone": "crimson"},
                "Coffee Shark": {"icon": ui_icon("badge-coffee"), "tone": "teal"},
            }
            return badge_map.get(title, {"icon": ui_icon("badge-star"), "tone": "indigo"})

        def my_groups() -> list:
            return get_user_groups(get_db(), g.user["id"])

        def placement_tier(position: int) -> str:
            if position == 1:
                return "gold"
            if position == 2:
                return "silver"
            if position == 3:
                return "bronze"
            return "default"

        return {
            "now": datetime.now(timezone.utc),
            "ago": ago_label,
            "day": day_label,
            "month": month_label,
            "avatar_initials": avatar_initials,
            "avatar_asset": avatar_asset,
            "achievement_reward_asset": achievement_reward_asset,
            "avatar_choices": BASE_AVATAR_CHOICES,
            "ui_icon": ui_icon,
            "language_flag": language_flag,
            "t": tr,
            "current_language": getattr(g, "lang", current_app.config["DEFAULT_LANGUAGE"]),
            "current_theme": getattr(g, "theme", "light"),
            "language_options": SUPPORTED_LANGUAGES,
            "achievement_badge": achievement_badge,
            "endpoints": current_app.view_functions,
            "my_groups": my_groups,
            "is_demo": current_app.config["DEMO"],
            "is_demo_club": is_demo_club,
            "placement_tier": placement_tier,
            "game_type_label": game_type_label,
            "match_side_label": match_side_label,
            "match_role_summary": match_role_summary,
            "match_result_label": match_result_label,
            "time_control_label": time_control_label,
            "time_control_preset_value": time_control_preset_value,
            "role_label": role_label,
            "challenge_status_label": challenge_status_label,
            "treat_breakdown": treat_breakdown,
            "treat_label": treat_label,
            "can_manage_app_data": bool(g.get("user") and g.user["is_site_admin"]),
            "empty_chairs": empty_chairs,
            "player_to_act": player_to_act,
            "seat_of": seat_of,
            "side_name": side_name,
            "games_waiting_for_me": lambda: waiting_for_user(get_db(), g.user["id"]) if g.get("user") else [],
            "pending_achievement_unlocks": getattr(g, "pending_achievement_unlocks", []),
        }

    @app.errorhandler(PermissionError)
    def handle_permission_error(_: PermissionError):
        flash(tr("You do not have permission for that action."), "danger")
        return redirect(url_for("index"))

    @app.errorhandler(ValueError)
    def handle_bad_input(error: ValueError):
        # Views read numbers with int(request.form[...]); a normal form never sends text there.
        if request.method != "POST":
            raise error
        app.logger.warning("Rejected form input on %s: %s", request.path, error, exc_info=error)
        flash(tr("Something in that form was not valid. Nothing was saved."), "danger")
        return redirect(url_for("index"))

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        if error.code is None or error.code < 400:
            return error
        messages = {
            404: tr("This page is not on the board."),
            413: tr("That file is too large."),
            429: tr("Too many attempts. Take a coffee break and try again in 15 minutes."),
        }
        if current_app.config["DEMO"] and error.description == DAILY_LIMIT:
            messages[429] = tr("That was a lot of clicking for one day. The demo opens again tomorrow.")
        message = messages.get(error.code, tr("That move is not allowed."))
        return render_template("error.html", code=error.code, message=message), error.code

    @app.get("/healthz")
    def health():
        get_db().execute("SELECT 1").fetchone()
        return {"status": "ok"}
