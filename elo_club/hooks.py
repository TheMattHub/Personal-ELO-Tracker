"""Request hooks, template helpers and error handlers, attached by ``register_hooks``."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Response, current_app, flash, g, redirect, request, session, url_for

from .access import user_can_manage_app_data
from .db import get_db
from .definitions import BASE_AVATAR_CHOICES
from .i18n import SUPPORTED_LANGUAGES, translate_html
from .presentation import (
    achievement_reward_asset,
    avatar_asset,
    challenge_status_label,
    game_type_label,
    language_flag,
    match_result_label,
    match_role_summary,
    match_side_label,
    role_label,
    time_control_label,
    time_control_preset_value,
    tr,
    treat_breakdown,
    treat_label,
    ui_icon,
)
from .services.achievements import get_pending_achievement_unlocks


def register_hooks(app) -> None:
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
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
            return
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    @app.before_request
    def load_pending_achievement_unlocks() -> None:
        g.pending_achievement_unlocks = []
        if getattr(g, "user", None):
            g.pending_achievement_unlocks = get_pending_achievement_unlocks(get_db(), g.user["id"])

    @app.after_request
    def translate_html_response(response: Response) -> Response:
        if response.mimetype == "text/html" and not response.direct_passthrough:
            response.set_data(translate_html(getattr(g, "lang", current_app.config["DEFAULT_LANGUAGE"]), response.get_data(as_text=True)))
        return response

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
            "can_manage_app_data": user_can_manage_app_data(g.user["id"]) if getattr(g, "user", None) else False,
            "pending_achievement_unlocks": getattr(g, "pending_achievement_unlocks", []),
        }

    @app.errorhandler(PermissionError)
    def handle_permission_error(_: PermissionError):
        flash(tr("You do not have permission for that action."), "danger")
        return redirect(url_for("index"))
