"""The public demo: every visitor gets a private sample club that is deleted later.

Only used when ``DEMO`` is on. Demo clubs carry a ``demo_expires_at`` date, and the people
in them (visitors and made-up players) are marked ``is_guest``. Nothing else is ever deleted.
"""

from __future__ import annotations

import ipaddress
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app, g, request
from werkzeug.exceptions import TooManyRequests

from ..db import create_user
from ..definitions import TAGLINE_IDEAS
from ..elo import recalculate_group_ratings
from ..presentation import tr
from ..security import client_address
from .achievements import evaluate_group_achievements
from .coffee import sync_match_coffee_debts

DEMO_DAYS = 30
MAX_MEMBERS = 16
MAX_CLUBS_PER_GUEST = 3
# Visitors send small forms: photo uploads are off.
MAX_REQUEST_BYTES = 64 * 1024
# Cloudflare's free plan stops at 100,000 written rows a day, and counts every index entry
# too. These keep one visitor, or one busy day, from using them all up.
NEW_CLUBS_PER_DAY = 40
NEW_CLUBS_PER_ADDRESS = 5
WRITES_PER_ADDRESS = 4000
DAILY_LIMIT = "Daily limit of the demo reached."

# Name, picture, colour, favourite opening. The visitor is player 0 in GAMES, these are 1 to 6.
PLAYERS = [
    ("Rook Skywalker", "rook", "#b5472f", "King's Gambit"),
    ("Queen Bea", "queen", "#6f3a72", "Queen's Gambit"),
    ("Pawn Stars", "pawn", "#1f6b4a", "Bongcloud Attack"),
    ("Sir Loin", "crown", "#c77718", "Scotch Game"),
    ("Knight Mare", "knight", "#3c57a3", "Sicilian Defense"),
    ("Al Passant", "coffee", "#1d7a80", "French Defense"),
]

# Days ago, white, black, result, opening, minutes on the clock. Oldest first.
GAMES = [
    (66, 1, 2, "white", "King's Gambit", 10), (64, 3, 4, "black", "Scotch Game", 5),
    (61, 5, 6, "white", "Sicilian Defense", 10), (57, 2, 3, "white", "Queen's Gambit", 10),
    (52, 4, 1, "black", "Scotch Game", 3), (47, 6, 2, "draw", "French Defense", 10),
    (43, 1, 5, "white", "King's Gambit", 5), (38, 2, 4, "white", "Queen's Gambit", 10),
    (27, 0, 3, "white", "Italian Game", 10), (25, 2, 1, "white", "Queen's Gambit", 10),
    (23, 5, 0, "white", "Sicilian Defense", 5), (21, 4, 6, "draw", "French Defense", 10),
    (19, 0, 4, "white", "Italian Game", 10), (17, 1, 3, "white", "King's Gambit", 3),
    (15, 6, 5, "black", "Sicilian Defense", 10), (13, 0, 6, "white", "Ruy Lopez", 10),
    (11, 2, 5, "white", "Queen's Gambit", 5), (9, 3, 0, "black", "Bongcloud Attack", 3),
    (8, 4, 2, "black", "Scotch Game", 10), (6, 1, 0, "white", "King's Gambit", 10),
    (5, 5, 3, "draw", "Vienna Game", 5), (3, 2, 0, "draw", "Queen's Gambit", 10),
    (2, 6, 1, "black", "French Defense", 5),
]  # fmt: skip
# Days ago, white caller, white mover, black caller, black mover, result.
TEAM_GAMES = [(18, 0, 3, 1, 4, "white"), (10, 2, 6, 0, 5, "black"), (4, 1, 5, 2, 3, "black")]


class DemoFull(ValueError):
    """No room for another demo club. The message is translated and safe to show."""


def is_demo_club(group) -> bool:
    return bool(current_app.config["DEMO"] and group and group["demo_expires_at"])


def fictional_email() -> str:
    """Accounts need a unique address. ``.invalid`` can never belong to anyone."""
    return f"{secrets.token_hex(8)}@demo.invalid"


# --- Limits ----------------------------------------------------------------


def _visitor() -> str:
    """The visitor's network. A home connection owns a whole /64 of IPv6 addresses."""
    try:
        address = ipaddress.ip_address(client_address())
    except ValueError:
        return "unknown"
    return str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else str(address)


def _usage() -> dict:
    """What this visitor did today. Kept in memory only, so addresses are never stored."""
    today = datetime.now(timezone.utc).date()
    usage = current_app.extensions.get("demo_usage")
    if usage is None or usage["day"] != today:
        usage = current_app.extensions["demo_usage"] = {"day": today, "visitors": {}}
    return usage["visitors"].setdefault(_visitor(), {"writes": 0, "clubs": 0})


def limit_visitors() -> None:
    """Runs before every request of the demo. Whoever runs the site has no limits."""
    if request.method == "POST" and not (g.user and g.user["is_site_admin"]):
        request.max_content_length = MAX_REQUEST_BYTES
        if _usage()["writes"] >= WRITES_PER_ADDRESS:
            raise TooManyRequests(DAILY_LIMIT)


def count_writes(response):
    if request.method == "POST" and "db" in g:
        _usage()["writes"] += g.db.writes
    return response


# --- Starting --------------------------------------------------------------


def create_guest(db, name: str) -> int:
    """A visitor without a password: only the cookie of this browser opens the account."""
    user_id = create_user(db, name.strip()[:60] or tr("Mystery Guest"), fictional_email(), f"!{secrets.token_hex(16)}")
    db.execute("UPDATE users SET is_guest = 1 WHERE id = ?", (user_id,))
    return user_id


def create_made_up_player(db, name: str) -> int:
    """Someone to play against who has no account. Made-up players leave with their club."""
    user_id = create_user(db, name, fictional_email(), "!")
    db.execute("UPDATE users SET is_guest = 1, is_placeholder = 1 WHERE id = ?", (user_id,))
    return user_id


def member_count(db, group_id: int) -> int:
    """Everyone who was ever in the club: leaving does not make room for more."""
    return db.execute("SELECT COUNT(*) AS total FROM memberships WHERE group_id = ?", (group_id,)).fetchone()["total"]


def new_expiry_date(db, user_id: int | None = None) -> str:
    """When a new demo club goes. A second club of the same guest goes with their first one."""
    if user_id is not None:
        first = db.execute(
            """
            SELECT MIN(g.demo_expires_at) AS day
            FROM groups_workspace g JOIN memberships m ON m.group_id = g.id
            WHERE m.user_id = ?
            """,
            (user_id,),
        ).fetchone()["day"]
        if first:
            return first
    return (datetime.now(timezone.utc) + timedelta(days=DEMO_DAYS)).strftime("%Y-%m-%d")


def start_demo(db) -> int:
    """Create a visitor with a sample club of their own. Returns the visitor's user id."""
    delete_expired(db)
    usage = _usage()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total = db.execute(
        "SELECT COUNT(*) AS total FROM groups_workspace WHERE demo_expires_at IS NOT NULL AND created_at >= ?", (today,)
    ).fetchone()["total"]
    if usage["clubs"] >= NEW_CLUBS_PER_ADDRESS or total >= NEW_CLUBS_PER_DAY:
        raise DemoFull(tr("All demo tables are taken today. Come back tomorrow, we will save you a seat."))
    usage["clubs"] += 1
    user_id = create_guest(db, "")
    fill_sample_club(db, user_id)
    return user_id


def fill_sample_club(db, visitor_id: int) -> int:
    """A club in full swing, with dates that are recent whenever it is opened."""
    now = datetime.now(timezone.utc)

    def day(days_ago: int) -> str:
        return (now - timedelta(days=days_ago)).strftime("%Y-%m-%d")

    db.execute(
        "UPDATE users SET avatar_icon = 'gambit', avatar_color = '#a8386b', favorite_opening = 'Italian Game', tagline = ? WHERE id = ?",
        (tr(TAGLINE_IDEAS[6]), visitor_id),
    )
    players = [visitor_id]
    for (name, icon, color, opening), tagline in zip(PLAYERS, TAGLINE_IDEAS):
        user_id = create_made_up_player(db, name)
        db.execute(
            "UPDATE users SET avatar_icon = ?, avatar_color = ?, favorite_opening = ?, tagline = ? WHERE id = ?",
            (icon, color, opening, tr(tagline), user_id),
        )
        players.append(user_id)

    group_id = db.insert_and_get_id(
        """
        INSERT INTO groups_workspace (name, slug, description, invite_code, created_by, demo_expires_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("The Lunchbreak Club", f"demo-{secrets.token_hex(5)}", tr("Six regulars, one belt and a lot of unpaid coffee."),
         secrets.token_urlsafe(9), visitor_id, new_expiry_date(db)),
    )  # fmt: skip
    teams = [
        db.insert_and_get_id("INSERT INTO teams (group_id, name, color) VALUES (?, ?, ?)", (group_id, name, color))
        for name, color in ((tr("Team Espresso"), "#b5472f"), (tr("Team Dessert"), "#1f6b4a"))
    ]
    for index, user_id in enumerate(players):
        db.execute(
            "INSERT INTO memberships (group_id, user_id, role, team_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (group_id, user_id, "owner" if user_id == visitor_id else "member", teams[index % 2], day(70)),
        )
    past_season, season = (
        db.insert_and_get_id(
            "INSERT INTO seasons (group_id, name, start_date, end_date, is_active) VALUES (?, ?, ?, ?, ?)",
            (group_id, name, start, end, int(end is None)),
        )
        for name, start, end in ((tr("Season of Soup"), day(70), day(31)), (tr("Season of Second Helpings"), day(30), None))
    )

    recent_matches = []
    for days_ago, white, black, result, opening, minutes in GAMES:
        match_id = db.insert_and_get_id(
            """
            INSERT INTO matches (group_id, season_id, white_user_id, black_user_id, result, played_at, opening_name,
                                 time_control_label, time_control_base_seconds, time_control_increment_seconds,
                                 confirmed_by, reported_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (group_id, season if days_ago <= 30 else past_season, players[white], players[black], result, day(days_ago),
             opening, f"{minutes} min", minutes * 60, players[black], players[white]),
        )  # fmt: skip
        if days_ago <= 20:
            recent_matches.append(match_id)
    for days_ago, *seats, result in TEAM_GAMES:
        db.execute(
            """
            INSERT INTO matches (group_id, season_id, game_type, white_user_id, white_partner_user_id, black_user_id,
                                 black_partner_user_id, result, played_at, confirmed_by, reported_by)
            VALUES (?, ?, 'one_arm_one_brain', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (group_id, season, *(players[seat] for seat in seats), result, day(days_ago), visitor_id, visitor_id),
        )
    # One result for the visitor to confirm.
    db.execute(
        """
        INSERT INTO matches (group_id, season_id, white_user_id, black_user_id, result, played_at, opening_name,
                             confirmation_status, reported_by)
        VALUES (?, ?, ?, ?, 'black', ?, 'Bongcloud Attack', 'pending', ?)
        """,
        (group_id, season, players[3], visitor_id, day(1), players[3]),
    )
    for match_id in recent_matches:
        sync_match_coffee_debts(db, group_id, match_id)
    for challenger, challenged, status, message in (
        (2, 0, "open", tr("Our last game was a draw. My queen has not slept since.")),
        (4, 6, "accepted", tr("Winner picks dessert.")),
    ):
        db.execute(
            """
            INSERT INTO challenges (group_id, challenger_user_id, challenged_user_id, status, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (group_id, players[challenger], players[challenged], status, message, day(1)),
        )
    cup_id = db.insert_and_get_id(
        """
        INSERT INTO tournaments (group_id, name, format, status, created_by, created_at)
        VALUES (?, ?, 'knockout', 'active', ?, ?)
        """,
        (group_id, tr("The Leftovers Cup"), visitor_id, day(2)),
    )
    for seat in (1, 2, 0, 5):
        db.execute("INSERT INTO tournament_entries (tournament_id, user_id) VALUES (?, ?)", (cup_id, players[seat]))
    for white, black, result in ((1, 5, "white"), (2, 0, None)):
        db.execute(
            """
            INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, result, round_name, played_at)
            VALUES (?, ?, ?, ?, 'Semifinal', ?)
            """,
            (cup_id, players[white], players[black], result, day(1) if result else None),
        )
    recalculate_group_ratings(db, group_id)
    evaluate_group_achievements(db, group_id, mark_seen=True)
    return group_id


# --- Deleting --------------------------------------------------------------


def delete_expired(db) -> int:
    """Delete demo clubs whose date has come, and backups as old as that."""
    now = datetime.now(timezone.utc)
    expired = db.execute(
        "SELECT id FROM groups_workspace WHERE demo_expires_at <= ?", (now.strftime("%Y-%m-%d"),)
    ).fetchall()
    _delete_clubs(db, [row["id"] for row in expired])
    oldest_backup = (now - timedelta(days=DEMO_DAYS)).strftime("%Y-%m-%d")
    db.execute("DELETE FROM backups WHERE day <= ?", (oldest_backup,))
    return len(expired)


def end_demo(db, user_id: int) -> None:
    """Delete the demo clubs a guest owns, without waiting for their date."""
    owned = db.execute(
        "SELECT id FROM groups_workspace WHERE created_by = ? AND demo_expires_at IS NOT NULL", (user_id,)
    ).fetchall()
    _delete_clubs(db, [row["id"] for row in owned])


def _delete_clubs(db, group_ids: list[int]) -> None:
    if not group_ids:
        return
    db.defer_foreign_keys()
    for group_id in group_ids:
        for table in ("tournament_games", "tournament_entries"):
            db.execute(
                f"DELETE FROM {table} WHERE tournament_id IN (SELECT id FROM tournaments WHERE group_id = ?)", (group_id,)
            )
        for table in ("tournaments", "live_games", "coffee_ledger", "challenges", "user_achievements",
                      "rating_history", "matches", "seasons", "memberships", "teams"):  # fmt: skip
            db.execute(f"DELETE FROM {table} WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM groups_workspace WHERE id = ?", (group_id,))
    # Memberships stay when someone leaves a club, so whoever has none left no trace anywhere.
    db.execute(
        "DELETE FROM users WHERE is_guest = 1 AND NOT EXISTS (SELECT 1 FROM memberships m WHERE m.user_id = users.id)"
    )
