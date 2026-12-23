from __future__ import annotations

import re
from datetime import datetime

from ..presentation import build_time_control_label, match_side_label, row_value
from ..security import is_group_admin
from .matches import is_iso_date
from .members import get_group_members
from .stats import get_active_season


def parse_pgn_bundle(raw_pgn: str):
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n(?=\[Event )", raw_pgn.strip()) if chunk.strip()]
    games = []
    for chunk in chunks:
        tags = dict(re.findall(r'\[(\w+)\s+"([^"]*)"\]', chunk))
        moves = re.sub(r'(\[(\w+)\s+"([^"]*)"\]\s*)+', "", chunk, flags=re.MULTILINE).strip()
        games.append({"tags": tags, "moves": moves})
    return games


def pgn_tag_value(value: str) -> str:
    return " ".join(value.replace("\\", "\\\\").replace('"', '\\"').split())


def build_pgn(match_row):
    tags = [
        ("Event", "Lunchbreak ELO"),
        ("Date", match_row["played_at"].replace("-", ".")),
        ("White", match_side_label(match_row, "white")),
        ("Black", match_side_label(match_row, "black")),
        ("Result", "1-0" if match_row["result"] == "white" else "0-1" if match_row["result"] == "black" else "1/2-1/2"),
    ]
    if match_row["opening_name"]:
        tags.append(("Opening", match_row["opening_name"]))
    if match_row["opening_code"]:
        tags.append(("ECO", match_row["opening_code"]))
    if row_value(match_row, "time_control_base_seconds"):
        tags.append(("TimeControl", f"{match_row['time_control_base_seconds']}+{match_row['time_control_increment_seconds'] or 0}"))
    tag_text = "\n".join(f'[{key} "{pgn_tag_value(value)}"]' for key, value in tags)
    return f"{tag_text}\n\n{match_row['pgn_text'] or ''}".strip()


def parse_pgn_time_control(value: str | None) -> tuple[int | None, int | None]:
    if not value or value in {"-", "?"}:
        return None, None
    first_control = value.split(":", 1)[0]
    match = re.match(r"^(\d+)(?:\+(\d+))?$", first_control)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2) or 0)


def import_pgn_games(db, group, raw_pgn: str, *, reporter_id: int) -> tuple[int, int]:
    """Add games between members of this group. Returns ``(imported, skipped)``.

    Like logged matches, games from a member wait for confirmation and games from
    an admin count at once.
    """
    members = {member["name"].casefold(): member["id"] for member in get_group_members(db, group["id"])}
    confirmed = is_group_admin(group)
    season = get_active_season(db, group["id"])
    results = {"1-0": "white", "0-1": "black", "1/2-1/2": "draw"}
    imported = skipped = 0
    for game in parse_pgn_bundle(raw_pgn):
        tags = game["tags"]
        white_id = members.get(tags.get("White", "").casefold())
        black_id = members.get(tags.get("Black", "").casefold())
        result = results.get(tags.get("Result", ""))
        played_at = tags.get("Date", datetime.now().strftime("%Y-%m-%d")).replace(".", "-")
        moves = game["moves"] or None
        if (
            not white_id
            or not black_id
            or white_id == black_id
            or not result
            or not is_iso_date(played_at)
            or db.execute(
                """
                SELECT 1 FROM matches
                WHERE group_id = ? AND white_user_id = ? AND black_user_id = ? AND result = ? AND played_at = ?
                  AND pgn_text IS ? AND deleted_at IS NULL
                """,
                (group["id"], white_id, black_id, result, played_at, moves),
            ).fetchone()
        ):
            skipped += 1
            continue
        base_seconds, increment_seconds = parse_pgn_time_control(tags.get("TimeControl"))
        db.execute(
            """
            INSERT INTO matches
            (group_id, season_id, white_user_id, black_user_id, result, played_at, time_control_label,
             time_control_base_seconds, time_control_increment_seconds, confirmation_status, confirmed_by,
             opening_name, opening_code, pgn_text, notes, reported_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                group["id"],
                season["id"] if season else None,
                white_id,
                black_id,
                result,
                played_at,
                build_time_control_label(base_seconds, increment_seconds),
                base_seconds,
                increment_seconds,
                "confirmed" if confirmed else "pending",
                reporter_id if confirmed else None,
                tags.get("Opening") or None,
                tags.get("ECO") or None,
                moves,
                "Imported from PGN",
                reporter_id,
            ),
        )
        imported += 1
    return imported, skipped
