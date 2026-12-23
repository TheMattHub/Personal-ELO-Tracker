from __future__ import annotations

from datetime import datetime

from flask import g

from ..db import create_user
from ..definitions import TIME_CONTROL_PRESETS
from ..elo import recalculate_group_ratings
from ..invites import add_member, invite_url
from ..mail import (
    email_looks_valid,
    placeholder_name_from_email,
    send_placeholder_invite_email,
)
from ..presentation import (
    build_time_control_label,
    match_side_player_ids,
    row_value,
    time_control_preset_value,
    tr,
)
from ..services.achievements import evaluate_group_achievements
from ..services.coffee import sync_match_coffee_debts
from ..services.demo import MAX_MEMBERS, create_made_up_player, is_demo_club, member_count
from ..services.members import get_group_members


def match_confirmation_fields(group) -> tuple[str, int | None]:
    is_admin_report = group["membership_role"] in {"owner", "admin"}
    return ("confirmed", g.user["id"]) if is_admin_report else ("pending", None)


def is_iso_date(value: str) -> bool:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        return False


def parse_match_form(form) -> dict:
    time_control_preset = form.get("time_control_preset", "").strip()
    time_control_base_seconds = None
    time_control_increment_seconds = None
    time_control_custom_label = None
    if time_control_preset == "custom":
        custom_minutes = int(form.get("time_control_custom_minutes") or 0)
        custom_seconds = int(form.get("time_control_custom_seconds") or 0)
        time_control_base_seconds = (custom_minutes * 60) + custom_seconds
        time_control_increment_seconds = int(form.get("time_control_custom_increment") or 0)
        time_control_custom_label = form.get("time_control_custom_label", "").strip() or None
    elif "|" in time_control_preset:
        base_seconds, increment_seconds = time_control_preset.split("|", 1)
        time_control_base_seconds = int(base_seconds)
        time_control_increment_seconds = int(increment_seconds)
        preset = next((item for item in TIME_CONTROL_PRESETS if item["value"] == time_control_preset), None)
        time_control_custom_label = preset["label"] if preset else None

    payload = {
        "game_type": form.get("game_type", "standard"),
        "white_user_id": int(form["white_user_id"]) if form.get("white_user_id") else None,
        "black_user_id": int(form["black_user_id"]) if form.get("black_user_id") else None,
        "white_partner_user_id": int(form["white_partner_user_id"]) if form.get("white_partner_user_id") else None,
        "black_partner_user_id": int(form["black_partner_user_id"]) if form.get("black_partner_user_id") else None,
        "white_instruction_clarity": int(form["white_instruction_clarity"]) if form.get("white_instruction_clarity") else None,
        "black_instruction_clarity": int(form["black_instruction_clarity"]) if form.get("black_instruction_clarity") else None,
        "white_use_guest": form.get("white_use_guest") == "1",
        "black_use_guest": form.get("black_use_guest") == "1",
        "white_guest_email": form.get("white_guest_email", "").strip().lower(),
        "black_guest_email": form.get("black_guest_email", "").strip().lower(),
        "white_guest_name": form.get("white_guest_name", "").strip()[:60],
        "black_guest_name": form.get("black_guest_name", "").strip()[:60],
        "result": form.get("result", ""),
        "played_at": form.get("played_at", ""),
        "time_control_label": build_time_control_label(
            time_control_base_seconds,
            time_control_increment_seconds,
            time_control_custom_label,
        ),
        "time_control_base_seconds": time_control_base_seconds,
        "time_control_increment_seconds": time_control_increment_seconds,
        "season_id": int(form["season_id"]) if form.get("season_id") else None,
        "opening_name": form.get("opening_name", "").strip()[:80] or None,
        "opening_code": form.get("opening_code", "").strip()[:10] or None,
        "pgn_text": form.get("pgn_text", "").strip()[:20000] or None,
        "notes": form.get("notes", "").strip()[:2000],
        "challenge_id": int(form["challenge_id"]) if form.get("challenge_id") else None,
    }
    if payload["game_type"] == "standard":
        payload["white_partner_user_id"] = None
        payload["black_partner_user_id"] = None
        payload["white_instruction_clarity"] = None
        payload["black_instruction_clarity"] = None
    return payload


def resolve_guest_player(db, group, email: str, *, created_by_user_id: int, name: str = "") -> tuple[int, str | None]:
    if is_demo_club(group):
        # No real addresses in the demo, and no way to find out which ones the site knows.
        if member_count(db, group["id"]) >= MAX_MEMBERS:
            raise ValueError("This demo club is full.")
        guest_id = create_made_up_player(db, name or tr("Mystery Guest"))
        add_member(db, group["id"], guest_id)
        return guest_id, None

    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Guest email is required.")
    if not email_looks_valid(normalized_email):
        raise ValueError("Use a valid guest email address.")

    existing_user = db.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()
    if existing_user and not existing_user["is_placeholder"]:
        membership = db.execute(
            "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1",
            (group["id"], existing_user["id"]),
        ).fetchone()
        if membership:
            return existing_user["id"], None
        raise ValueError("This email already belongs to a registered account. Ask that player to join the club first.")

    invite_status = None
    if existing_user is None:
        # "!" is not a hash, so no password ever matches.
        user_id = create_user(db, name or placeholder_name_from_email(normalized_email), normalized_email, "!")
        db.execute(
            "UPDATE users SET is_placeholder = 1, placeholder_created_by = ? WHERE id = ?", (created_by_user_id, user_id)
        )
        existing_user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    membership = db.execute(
        "SELECT id, is_active FROM memberships WHERE group_id = ? AND user_id = ?",
        (group["id"], existing_user["id"]),
    ).fetchone()
    if membership is None or not membership["is_active"]:
        add_member(db, group["id"], existing_user["id"])
        invite_status = send_placeholder_invite_email(
            existing_user["email"],
            existing_user["name"],
            group["name"],
            invite_url(group),
            g.user["name"],
            g.user["email"],
        )
    return existing_user["id"], invite_status


def resolve_match_payload_players(db, group, payload: dict, *, created_by_user_id: int) -> tuple[str | None, list[str]]:
    invite_statuses: list[str] = []
    for side in ("white", "black"):
        if payload[f"{side}_use_guest"]:
            try:
                payload[f"{side}_user_id"], invite_status = resolve_guest_player(
                    db,
                    group,
                    payload[f"{side}_guest_email"],
                    created_by_user_id=created_by_user_id,
                    name=payload.get(f"{side}_guest_name", ""),
                )
            except ValueError as exc:
                return str(exc), []
            if invite_status:
                invite_statuses.append(invite_status)
        elif payload[f"{side}_user_id"] is None:
            return "Choose a player or guest email for both sides.", []
    return None, invite_statuses


def validate_match_payload(db, group_id: int, payload: dict, *, allow_retired: bool = False) -> str | None:
    members = get_group_members(db, group_id)
    member_ids = {member["id"] for member in members}
    retired_ids = {member["id"] for member in members if member["is_retired"]}
    participant_ids = [payload["white_user_id"], payload["black_user_id"]]
    if payload["white_partner_user_id"]:
        participant_ids.append(payload["white_partner_user_id"])
    if payload["black_partner_user_id"]:
        participant_ids.append(payload["black_partner_user_id"])

    if payload["game_type"] not in {"standard", "one_arm_one_brain"}:
        return "Invalid game type."
    if payload["white_user_id"] == payload["black_user_id"]:
        return "A match needs two different players."
    if any(player_id not in member_ids for player_id in participant_ids):
        return "All selected players must be members of the club."
    if not allow_retired and any(player_id in retired_ids for player_id in participant_ids):
        return "Retired players cannot play new games. Bring them back first."
    if len(participant_ids) != len(set(participant_ids)):
        return "Each player can only appear once in a match."
    if payload["game_type"] == "one_arm_one_brain" and (
        not payload["white_partner_user_id"] or not payload["black_partner_user_id"]
    ):
        return "One Arm, One Brain matches need a caller and a mover for both teams."
    if payload["result"] not in {"white", "black", "draw"}:
        return "Invalid result."
    if not payload["played_at"]:
        return "Played date is required."
    if not is_iso_date(payload["played_at"]):
        return "Use a valid date."
    if payload["season_id"] is not None and db.execute(
        "SELECT 1 FROM seasons WHERE id = ? AND group_id = ?", (payload["season_id"], group_id)
    ).fetchone() is None:
        return "Choose a season of this club."
    if payload["time_control_base_seconds"] is not None and payload["time_control_base_seconds"] <= 0:
        return "Time control needs a positive starting time."
    if payload["time_control_increment_seconds"] is not None and payload["time_control_increment_seconds"] < 0:
        return "Time increment cannot be negative."
    return None


def save_match_record(db, group, payload: dict, *, reporter_id: int, match_id: int | None = None) -> tuple[int, str]:
    confirmation_status, confirmed_by = match_confirmation_fields(group)
    if match_id is None:
        match_id = db.insert_and_get_id(
            """
            INSERT INTO matches
            (group_id, season_id, game_type, white_user_id, white_partner_user_id, black_user_id, black_partner_user_id, result, played_at, time_control_label, time_control_base_seconds, time_control_increment_seconds, white_instruction_clarity, black_instruction_clarity, confirmation_status, confirmed_by, opening_name, opening_code, pgn_text, notes, reported_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                group["id"],
                payload["season_id"],
                payload["game_type"],
                payload["white_user_id"],
                payload["white_partner_user_id"],
                payload["black_user_id"],
                payload["black_partner_user_id"],
                payload["result"],
                payload["played_at"],
                payload["time_control_label"],
                payload["time_control_base_seconds"],
                payload["time_control_increment_seconds"],
                payload["white_instruction_clarity"],
                payload["black_instruction_clarity"],
                confirmation_status,
                confirmed_by,
                payload["opening_name"],
                payload["opening_code"],
                payload["pgn_text"],
                payload["notes"],
                reporter_id,
            ),
        )
    else:
        db.execute(
            """
            UPDATE matches
            SET game_type = ?, white_user_id = ?, white_partner_user_id = ?, black_user_id = ?, black_partner_user_id = ?,
                result = ?, played_at = ?, time_control_label = ?, time_control_base_seconds = ?, time_control_increment_seconds = ?,
                season_id = ?, white_instruction_clarity = ?, black_instruction_clarity = ?,
                confirmation_status = ?, confirmed_by = ?, opening_name = ?, opening_code = ?, pgn_text = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                payload["game_type"],
                payload["white_user_id"],
                payload["white_partner_user_id"],
                payload["black_user_id"],
                payload["black_partner_user_id"],
                payload["result"],
                payload["played_at"],
                payload["time_control_label"],
                payload["time_control_base_seconds"],
                payload["time_control_increment_seconds"],
                payload["season_id"],
                payload["white_instruction_clarity"],
                payload["black_instruction_clarity"],
                confirmation_status,
                confirmed_by,
                payload["opening_name"],
                payload["opening_code"],
                payload["pgn_text"],
                payload["notes"],
                match_id,
            ),
        )
    return match_id, confirmation_status


def can_edit_match(group, match_row) -> bool:
    return group["membership_role"] in {"owner", "admin"} or match_row["reported_by"] == g.user["id"]


def can_confirm_match(group, match_row) -> bool:
    if row_value(match_row, "confirmation_status") != "pending":
        return False
    if group["membership_role"] in {"owner", "admin"}:
        return True
    participants = set(match_side_player_ids(match_row, "white") + match_side_player_ids(match_row, "black"))
    return g.user["id"] in participants and row_value(match_row, "reported_by") != g.user["id"]


def find_active_challenge_for_match(db, group_id: int, payload: dict):
    """The open challenge between the two players; ``challenge_id`` wins if there are several."""
    if payload["game_type"] != "standard":
        return None
    white_user_id = payload["white_user_id"]
    black_user_id = payload["black_user_id"]
    if not white_user_id or not black_user_id:
        return None
    return db.execute(
        """
        SELECT *
        FROM challenges
        WHERE group_id = ? AND status IN ('open', 'accepted')
          AND (
            (challenger_user_id = ? AND challenged_user_id = ?)
            OR (challenger_user_id = ? AND challenged_user_id = ?)
          )
        ORDER BY id = ? DESC, CASE status WHEN 'accepted' THEN 0 ELSE 1 END, created_at ASC, id ASC
        LIMIT 1
        """,
        (group_id, white_user_id, black_user_id, black_user_id, white_user_id, payload["challenge_id"] or 0),
    ).fetchone()


def complete_challenge_for_match(db, group_id: int, match_id: int, payload: dict) -> int | None:
    challenge = find_active_challenge_for_match(db, group_id, payload)
    challenge_id = challenge["id"] if challenge else None
    if challenge_id:
        db.execute(
            """
            UPDATE challenges
            SET status = 'completed', match_id = ?, responded_at = CURRENT_TIMESTAMP
            WHERE id = ? AND group_id = ? AND status IN ('open', 'accepted')
            """,
            (match_id, challenge_id, group_id),
        )
    return challenge_id


def apply_saved_match(db, group_id: int, match_id: int) -> None:
    """Everything that follows from a new, changed or confirmed match: coffee, ratings, achievements. Commits."""
    sync_match_coffee_debts(db, group_id, match_id)
    db.commit()
    recalculate_group_ratings(db, group_id)
    evaluate_group_achievements(db, group_id, source_match_id=match_id)
    db.commit()


def tournament_of_match(db, match_id: int):
    """The tournament that owns this match's result, if any."""
    return db.execute(
        "SELECT t.* FROM tournament_games tg JOIN tournaments t ON t.id = tg.tournament_id WHERE tg.match_id = ?",
        (match_id,),
    ).fetchone()


FORM_FIELDS = (
    "game_type", "white_user_id", "black_user_id", "white_partner_user_id", "black_partner_user_id", "result",
    "played_at", "season_id", "opening_name", "opening_code", "pgn_text", "notes",
    "white_instruction_clarity", "black_instruction_clarity",
)  # fmt: skip


def match_form_values(match_row) -> dict[str, str]:
    """A stored match as form fields. Every value is text, like a submitted form."""
    values = {name: str(match_row[name]) for name in FORM_FIELDS if match_row[name] is not None}
    base_seconds = match_row["time_control_base_seconds"] or 0
    values["time_control_preset"] = time_control_preset_value(match_row)
    if values["time_control_preset"] == "custom":
        values["time_control_custom_minutes"] = str(base_seconds // 60)
        values["time_control_custom_seconds"] = str(base_seconds % 60)
        values["time_control_custom_increment"] = str(match_row["time_control_increment_seconds"] or 0)
        values["time_control_custom_label"] = match_row["time_control_label"] or ""
    return values


def new_match_values(pickers, user_id: int, *, today: str, season_id=None, opponent_id=None, rematch_of=None) -> dict:
    """Start with the user on the board, then add an opponent or repeat a match with colours swapped."""
    values = {"game_type": "standard", "played_at": today, "season_id": str(season_id or "")}
    pickers_by_id = {picker["id"]: picker for picker in pickers}
    if rematch_of is not None:
        values["game_type"] = rematch_of["game_type"]
        values["time_control_preset"] = time_control_preset_value(rematch_of)
        if values["time_control_preset"] == "custom":
            values["time_control_preset"] = ""
        for old, new in (("white", "black"), ("black", "white")):
            for field in ("user_id", "partner_user_id"):
                if rematch_of[f"{old}_{field}"] in pickers_by_id:
                    values[f"{new}_{field}"] = str(rematch_of[f"{old}_{field}"])
        return values
    if user_id not in pickers_by_id:
        return values
    opponent = pickers_by_id.get(opponent_id) if opponent_id != user_id else None
    mine = (opponent and opponent["next_colour"]) or "white"
    values[f"{mine}_user_id"] = str(user_id)
    if opponent:
        values["black_user_id" if mine == "white" else "white_user_id"] = str(opponent_id)
    return values


def match_pickers(db, group, members, user_id: int, season) -> list[dict]:
    """The players to tap: the user first, then whoever they played most recently."""
    ratings = current_ratings(db, group, season)
    last_games: dict[int, str] = {}
    for row in db.execute(
        """
        SELECT white_user_id, black_user_id FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND game_type = 'standard' AND ? IN (white_user_id, black_user_id)
        ORDER BY played_at DESC, id DESC
        """,
        (group["id"], user_id),
    ).fetchall():
        i_was_white = row["white_user_id"] == user_id
        opponent_id = row["black_user_id"] if i_was_white else row["white_user_id"]
        last_games.setdefault(opponent_id, "black" if i_was_white else "white")
    challengers = {
        player_id
        for row in db.execute(
            """
            SELECT challenger_user_id, challenged_user_id FROM challenges
            WHERE group_id = ? AND status IN ('open', 'accepted') AND ? IN (challenger_user_id, challenged_user_id)
            """,
            (group["id"], user_id),
        ).fetchall()
        for player_id in (row["challenger_user_id"], row["challenged_user_id"])
        if player_id != user_id
    }
    recent = {player_id: position for position, player_id in enumerate(last_games)}
    pickers = [
        {
            "id": member["id"],
            "name": member["name"],
            "avatar_color": member["avatar_color"],
            "avatar_icon": member["avatar_icon"],
            "rating": round(ratings["standard"].get(member["id"], group["starting_rating"]), 2),
            "team_rating": round(ratings["braccio_mente"].get(member["id"], group["starting_rating"]), 2),
            "next_colour": last_games.get(member["id"]),
            "has_challenge": member["id"] in challengers,
        }
        for member in members
    ]
    pickers.sort(key=lambda row: (row["id"] != user_id, not row["has_challenge"], recent.get(row["id"], len(recent))))
    return pickers


def current_ratings(db, group, season) -> dict[str, dict[int, float]]:
    """What each player would bring to a game today, per ladder."""
    latest = db.execute(
        """
        SELECT user_id, ladder_type, season_id, rating_after FROM (
            SELECT rh.*, ROW_NUMBER() OVER (
                PARTITION BY rh.user_id, rh.ladder_type ORDER BY m.played_at DESC, m.id DESC
            ) AS position
            FROM rating_history rh
            JOIN matches m ON m.id = rh.match_id
            WHERE rh.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
        ) WHERE position = 1
        """,
        (group["id"],),
    ).fetchall()
    ratings: dict[str, dict[int, float]] = {"standard": {}, "braccio_mente": {}}
    for row in latest:
        # A season that resets ratings starts everyone afresh.
        if season is None or not season["reset_ratings"] or row["season_id"] == season["id"]:
            ratings[row["ladder_type"]][row["user_id"]] = row["rating_after"]
    return ratings


def get_known_openings(db, group_id: int):
    return db.execute(
        """
        SELECT opening_name, MAX(opening_code) AS opening_code
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND opening_name IS NOT NULL
        GROUP BY opening_name
        ORDER BY COUNT(*) DESC, opening_name
        LIMIT 40
        """,
        (group_id,),
    ).fetchall()


def saved_match_summary(db, match_row) -> dict:
    """What to show right after a game is saved: who moved how far, and a word of comfort."""
    changes = db.execute(
        """
        SELECT u.id, u.name, u.avatar_color, u.avatar_icon, rh.rating_before, rh.rating_after, rh.delta
        FROM rating_history rh
        JOIN users u ON u.id = rh.user_id
        WHERE rh.match_id = ?
        ORDER BY rh.delta DESC, rh.id
        """,
        (match_row["id"],),
    ).fetchall()
    if match_row["confirmation_status"] == "pending":
        line = tr("One tap from the other side and it counts.")
    elif match_row["result"] == "draw":
        line = tr("Nobody lost. Nobody is happy.")
    elif len(changes) == 2 and changes[1]["rating_before"] - changes[0]["rating_before"] >= 100:
        line = tr("Nobody saw that coming, least of all {name}.", name=changes[1]["name"])
    elif len(changes) == 2:
        line = tr("{name} would like a recount.", name=changes[1]["name"])
    else:
        line = tr("The losing arms blame the losing brains.")
    return {"match": match_row, "changes": changes, "line": line}
