from __future__ import annotations

from collections import defaultdict
from math import pow

# (ladder name in rating_history, game type in matches)
LADDERS = (("standard", "standard"), ("braccio_mente", "one_arm_one_brain"))


def expected_score(player_rating: float, opponent_rating: float) -> float:
    return 1 / (1 + pow(10, (opponent_rating - player_rating) / 400))


def calculate_elo_change(
    player_rating: float,
    opponent_rating: float,
    actual_score: float,
    k_factor: int,
) -> float:
    expected = expected_score(player_rating, opponent_rating)
    return k_factor * (actual_score - expected)


def recalculate_group_ratings(db, group_id: int) -> None:
    """Replay every confirmed match and store the ratings that changed.

    Only changed rows are written: hosted databases bill and limit rows written.
    """
    group = db.execute(
        "SELECT starting_rating, default_k_factor FROM groups_workspace WHERE id = ?",
        (group_id,),
    ).fetchone()
    starting_rating = float(group["starting_rating"])
    k_factor = int(group["default_k_factor"])

    stored = {
        (row["match_id"], row["user_id"]): row
        for row in db.execute("SELECT * FROM rating_history WHERE group_id = ?", (group_id,)).fetchall()
    }
    for ladder_type, game_type in LADDERS:
        matches = db.execute(
            """
            SELECT m.*, s.reset_ratings
            FROM matches m
            LEFT JOIN seasons s ON s.id = m.season_id
            WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ?
            ORDER BY m.played_at ASC, m.id ASC
            """,
            (group_id, game_type),
        ).fetchall()
        for match, user_id, before, delta in replay_ratings(matches, starting_rating, k_factor):
            values = (match["season_id"], ladder_type, before, before + delta, delta)
            row = stored.pop((match["id"], user_id), None)
            if row is None:
                db.execute(
                    """
                    INSERT INTO rating_history (
                        group_id, match_id, user_id, season_id, ladder_type, rating_before, rating_after, delta
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (group_id, match["id"], user_id, *values),
                )
            elif values != (row["season_id"], row["ladder_type"], row["rating_before"], row["rating_after"], row["delta"]):
                db.execute(
                    """
                    UPDATE rating_history
                    SET season_id = ?, ladder_type = ?, rating_before = ?, rating_after = ?, delta = ?
                    WHERE id = ?
                    """,
                    (*values, row["id"]),
                )
    db.executemany("DELETE FROM rating_history WHERE id = ?", [(row["id"],) for row in stored.values()])
    db.commit()


def replay_ratings(matches, starting_rating: float, k_factor: int):
    """Yield ``(match, user_id, rating_before, delta)`` for each player, oldest match first."""
    ratings = defaultdict(lambda: starting_rating)
    seasons_reset = set()
    for match in matches:
        season_id = match["season_id"]
        if season_id and match["reset_ratings"] and season_id not in seasons_reset:
            ratings.clear()
            seasons_reset.add(season_id)

        white_team = [match["white_user_id"]] + [p for p in [match["white_partner_user_id"]] if p]
        black_team = [match["black_user_id"]] + [p for p in [match["black_partner_user_id"]] if p]
        white_before = sum(ratings[user_id] for user_id in white_team) / len(white_team)
        black_before = sum(ratings[user_id] for user_id in black_team) / len(black_team)
        white_score = {"white": 1.0, "black": 0.0}.get(match["result"], 0.5)

        white_delta = calculate_elo_change(white_before, black_before, white_score, k_factor)
        black_delta = calculate_elo_change(black_before, white_before, 1.0 - white_score, k_factor)
        for team, delta in ((white_team, white_delta), (black_team, black_delta)):
            for user_id in team:
                before = ratings[user_id]
                ratings[user_id] = before + delta
                yield match, user_id, before, delta
