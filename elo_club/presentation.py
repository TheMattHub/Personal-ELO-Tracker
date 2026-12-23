from __future__ import annotations

from datetime import datetime

from flask import current_app, g, url_for

from .assets import static_version
from .db import get_db
from .definitions import (
    TIME_CONTROL_PRESETS,
    TREAT_UNIT_VALUES,
    achievement_avatar_key,
)
from .i18n import MONTHS, translate_text


def existing_icon(name: str) -> str | None:
    for extension in ("png", "svg"):
        if static_version(f"icons/{name}.{extension}"):
            return url_for("static", filename=f"icons/{name}.{extension}")
    return None


def ui_icon(name: str) -> str:
    return existing_icon(name) or url_for("static", filename=f"icons/{name}.svg")


def language_flag(code: str) -> str:
    return url_for("static", filename=f"icons/flag-{code}.svg")


def uploaded_avatar_version(user_id: int) -> str:
    """Part of the picture's address, so a new picture shows at once and an old one stays cached."""
    if "avatar_versions" not in g:
        rows = get_db().execute("SELECT id, avatar_version FROM users WHERE avatar_version IS NOT NULL").fetchall()
        g.avatar_versions = {row["id"]: row["avatar_version"] for row in rows}
    return g.avatar_versions.get(user_id, "1")


def avatar_asset(icon_name: str | None, user_id: int | None = None) -> str | None:
    if not icon_name or icon_name == "initials":
        return None
    if icon_name == "uploaded" and user_id:
        return url_for("uploaded_avatar", user_id=user_id, v=uploaded_avatar_version(user_id))
    achievement_key = achievement_avatar_key(icon_name)
    if achievement_key:
        return achievement_reward_asset(achievement_key)
    return url_for("static", filename=f"icons/avatar-{icon_name}.svg")


def achievement_reward_asset(achievement_key: str, reward_avatar_icon: str | None = None) -> str:
    own_icon = existing_icon(f"achievement-reward-{achievement_key}")
    if own_icon:
        return own_icon
    fallback = avatar_asset(reward_avatar_icon)
    return fallback or ui_icon("section-achievement")


def tr(key: str, **kwargs) -> str:
    lang = getattr(g, "lang", current_app.config["DEFAULT_LANGUAGE"])
    return translate_text(lang, key, **kwargs)


def row_value(row, key: str, default=None):
    if row is None:
        return default
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def game_type_label(game_type: str | None) -> str:
    if game_type == "one_arm_one_brain":
        return tr("One Arm, One Brain")
    return tr("Standard")


def format_clock_seconds(total_seconds: int | None) -> str:
    if total_seconds is None:
        return ""
    minutes, seconds = divmod(int(total_seconds), 60)
    if seconds:
        return f"{minutes}m {seconds}s"
    return f"{minutes}m"


def build_time_control_label(base_seconds: int | None, increment_seconds: int | None, custom_label: str | None = None) -> str | None:
    if custom_label:
        return custom_label
    if base_seconds is None:
        return None
    increment_seconds = increment_seconds or 0
    label = format_clock_seconds(base_seconds)
    if increment_seconds:
        label = f"{label} + {increment_seconds}s increment"
    return label


def clock_name(base_seconds: int, increment_seconds: int) -> str:
    """Such as "Blitz 5+3". The kind follows the length of a game of 40 moves, like on Lichess."""
    length = base_seconds + 40 * increment_seconds
    kind = "Bullet" if length < 180 else "Blitz" if length < 480 else "Rapid" if length < 1500 else "Classical"
    return f"{kind} {base_seconds // 60}+{increment_seconds}"


def time_control_label(match_row) -> str | None:
    return build_time_control_label(
        row_value(match_row, "time_control_base_seconds"),
        row_value(match_row, "time_control_increment_seconds"),
        row_value(match_row, "time_control_label"),
    )


def time_control_preset_value(match_row) -> str:
    base_seconds = row_value(match_row, "time_control_base_seconds")
    if base_seconds is None:
        return ""
    increment_seconds = row_value(match_row, "time_control_increment_seconds") or 0
    value = f"{base_seconds}|{increment_seconds}"
    return value if any(preset["value"] == value for preset in TIME_CONTROL_PRESETS) else "custom"


def match_side_player_ids(match_row, side: str) -> list[int]:
    player_ids = [row_value(match_row, f"{side}_user_id")]
    partner_id = row_value(match_row, f"{side}_partner_user_id")
    if partner_id:
        player_ids.append(partner_id)
    return [player_id for player_id in player_ids if player_id]


def match_side_label(match_row, side: str) -> str:
    lead_name = row_value(match_row, f"{side}_name", "Unknown")
    partner_name = row_value(match_row, f"{side}_partner_name")
    if row_value(match_row, "game_type") == "one_arm_one_brain" and partner_name:
        return f"{lead_name} + {partner_name}"
    return lead_name


def clarity_label(score: int | None) -> str:
    labels = {
        1: tr("chaotic hint"),
        2: tr("loose idea"),
        3: tr("piece-first call"),
        4: tr("clear square plan"),
        5: tr("laser precise"),
    }
    return labels.get(score, tr("Not rated"))


def treat_breakdown(amount: int | None) -> dict[str, int]:
    total_coffees = max(0, int(amount or 0))
    cakes, remainder = divmod(total_coffees, TREAT_UNIT_VALUES["cake"])
    pizzas, coffees = divmod(remainder, TREAT_UNIT_VALUES["pizza"])
    return {
        "total_coffees": total_coffees,
        "cakes": cakes,
        "pizzas": pizzas,
        "coffees": coffees,
    }


def treat_label(amount: int | None) -> str:
    breakdown = treat_breakdown(amount)
    parts = []
    for key in ("cakes", "pizzas", "coffees"):
        value = breakdown[key]
        if not value:
            continue
        noun = key[:-1] if value == 1 else key
        parts.append(f"{value} {tr(noun)}")
    return ", ".join(parts) if parts else f"0 {tr('coffees')}"


def match_role_summary(match_row, side: str) -> str | None:
    if row_value(match_row, "game_type") != "one_arm_one_brain":
        return None
    lead_name = row_value(match_row, f"{side}_name", "Unknown")
    partner_name = row_value(match_row, f"{side}_partner_name")
    if not partner_name:
        return None
    clarity = row_value(match_row, f"{side}_instruction_clarity")
    summary = f"{tr('Mente')}: {lead_name} · {tr('Braccio')}: {partner_name}"
    if clarity:
        summary += f" · {tr('clarity')} {clarity}/5 ({clarity_label(clarity)})"
    return summary


def role_label(role: str) -> str:
    labels = {"owner": tr("Owner"), "admin": tr("Admin"), "member": tr("Member")}
    return labels.get(role, role.title())


def challenge_status_label(status: str) -> str:
    labels = {
        "open": tr("Open"),
        "accepted": tr("Accepted"),
        "declined": tr("Declined"),
        "completed": tr("Completed"),
    }
    return labels.get(status, status.title())


def match_result_label(match_row) -> str:
    return result_label(
        row_value(match_row, "result", "draw"),
        match_side_label(match_row, "white"),
        match_side_label(match_row, "black"),
    )


def ago_label(played_at: str | None) -> str:
    """How long ago a day like 2026-12-23 was, in words."""
    try:
        days = (datetime.now().date() - datetime.fromisoformat((played_at or "")[:10]).date()).days
    except ValueError:
        return played_at or ""
    if days <= 0:
        return tr("today")
    if days == 1:
        return tr("yesterday")
    if days < 14:
        return tr("{count} days ago", count=days)
    if days < 60:
        return tr("{count} weeks ago", count=days // 7)
    if days < 365:
        return tr("{count} months ago", count=days // 30)
    return tr("over a year ago")


def month_label(month_key: str, short: bool = False) -> str:
    """2026-03 as "Mar 2026", or "Mar" when ``short``."""
    year, month = month_key.split("-")[:2]
    name = MONTHS[getattr(g, "lang", "en")][int(month) - 1]
    return name if short else f"{name} {year}"


def day_label(day: str | None) -> str:
    """2026-03-26 as "26 Mar", with the year unless it is this one."""
    try:
        date = datetime.fromisoformat((day or "")[:10]).date()
    except ValueError:
        return day or ""
    label = f"{date.day} {MONTHS[getattr(g, 'lang', 'en')][date.month - 1]}"
    return label if date.year == datetime.now().year else f"{label} {date.year}"


def challenge_age_label(created_at: str | None) -> str:
    if not created_at:
        return tr("Launched today")
    try:
        launched_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        try:
            launched_at = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return tr("Launched recently")
    days = max(0, (datetime.now() - launched_at.replace(tzinfo=None)).days)
    if days == 0:
        return tr("Launched today")
    if days == 1:
        return tr("Launched 1 day ago")
    return tr("Launched {days} days ago", days=days)


def result_label(result: str, white_name: str, black_name: str) -> str:
    if result == "white":
        return f"{white_name} {tr('won')}"
    if result == "black":
        return f"{black_name} {tr('won')}"
    return tr("Draw")


def chart_side_name(primary_name: str | None, partner_name: str | None) -> str:
    if partner_name:
        return f"{primary_name} + {partner_name}"
    return primary_name or "Unknown"
