from __future__ import annotations

import secrets

from flask import g
from werkzeug.security import generate_password_hash

from ..definitions import TIME_CONTROL_PRESETS
from ..invites import direct_invite_url_for_group
from ..mail import email_looks_valid, placeholder_name_from_email, send_placeholder_invite_email
from ..presentation import build_time_control_label, match_side_player_ids, row_value
from ..services.members import get_group_members


def match_confirmation_fields(group) -> tuple[str, int | None]:
    is_admin_report = group["membership_role"] in {"owner", "admin"}
    return ("confirmed", g.user["id"]) if is_admin_report else ("pending", None)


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
        "opening_name": form.get("opening_name", "").strip() or None,
        "opening_code": form.get("opening_code", "").strip() or None,
        "pgn_text": form.get("pgn_text", "").strip() or None,
        "notes": form.get("notes", "").strip(),
        "challenge_id": int(form["challenge_id"]) if form.get("challenge_id") else None,
    }
    if payload["game_type"] == "standard":
        payload["white_partner_user_id"] = None
        payload["black_partner_user_id"] = None
        payload["white_instruction_clarity"] = None
        payload["black_instruction_clarity"] = None
    return payload


def resolve_guest_player(db, group, email: str, *, created_by_user_id: int) -> tuple[int, str | None]:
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
        raise ValueError("This email already belongs to a registered account. Ask that player to join the group first.")

    invite_status = None
    if existing_user is None:
        user_id = db.insert_and_get_id(
            """
            INSERT INTO users (name, email, password_hash, is_placeholder, placeholder_created_by)
            VALUES (?, ?, ?, 1, ?)
            """,
            (
                placeholder_name_from_email(normalized_email),
                normalized_email,
                generate_password_hash(secrets.token_urlsafe(32)),
                created_by_user_id,
            ),
        )
        existing_user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    membership = db.execute(
        "SELECT id, is_active FROM memberships WHERE group_id = ? AND user_id = ?",
        (group["id"], existing_user["id"]),
    ).fetchone()
    if membership is None:
        db.execute(
            "INSERT INTO memberships (group_id, user_id, role) VALUES (?, ?, 'member')",
            (group["id"], existing_user["id"]),
        )
        invite_status = send_placeholder_invite_email(
            existing_user["email"],
            existing_user["name"],
            group["name"],
            direct_invite_url_for_group(group),
            g.user["name"],
            g.user["email"],
        )
    elif not membership["is_active"]:
        db.execute("UPDATE memberships SET is_active = 1 WHERE id = ?", (membership["id"],))
        invite_status = send_placeholder_invite_email(
            existing_user["email"],
            existing_user["name"],
            group["name"],
            direct_invite_url_for_group(group),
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
                )
            except ValueError as exc:
                return str(exc), []
            if invite_status:
                invite_statuses.append(invite_status)
        elif payload[f"{side}_user_id"] is None:
            return "Choose a player or guest email for both sides.", []
    return None, invite_statuses


def validate_match_payload(db, group_id: int, payload: dict, *, allow_former_employees: bool = False) -> str | None:
    members = get_group_members(db, group_id)
    member_ids = {member["id"] for member in members}
    former_employee_ids = {member["id"] for member in members if member["is_former_employee"]}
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
        return "All selected players must be members of the group."
    if not allow_former_employees and any(player_id in former_employee_ids for player_id in participant_ids):
        return "Former employee accounts cannot be selected for new matches."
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
        ORDER BY CASE status WHEN 'accepted' THEN 0 ELSE 1 END, created_at ASC, id ASC
        LIMIT 1
        """,
        (group_id, white_user_id, black_user_id, black_user_id, white_user_id),
    ).fetchone()


def complete_challenge_for_match(db, group_id: int, match_id: int, payload: dict) -> int | None:
    challenge_id = payload["challenge_id"]
    if not challenge_id:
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
