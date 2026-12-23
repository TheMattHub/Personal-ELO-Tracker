from __future__ import annotations

import re

from ..presentation import match_side_label, row_value


def parse_pgn_bundle(raw_pgn: str):
    chunks = [chunk.strip() for chunk in re.split(r"\n\s*\n(?=\[Event )", raw_pgn.strip()) if chunk.strip()]
    games = []
    for chunk in chunks:
        tags = dict(re.findall(r'\[(\w+)\s+"([^"]*)"\]', chunk))
        moves = re.sub(r'(\[(\w+)\s+"([^"]*)"\]\s*)+', "", chunk, flags=re.MULTILINE).strip()
        games.append({"tags": tags, "moves": moves})
    return games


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
    tag_text = "\n".join(f'[{key} "{value}"]' for key, value in tags)
    return f"{tag_text}\n\n{match_row['pgn_text'] or ''}".strip()


def parse_pgn_time_control(value: str | None) -> tuple[int | None, int | None]:
    if not value or value in {"-", "?"}:
        return None, None
    first_control = value.split(":", 1)[0]
    match = re.match(r"^(\d+)(?:\+(\d+))?$", first_control)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2) or 0)
