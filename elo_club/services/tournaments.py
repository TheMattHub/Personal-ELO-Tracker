from __future__ import annotations


def swiss_pairings(db, tournament_id: int):
    standings = db.execute(
        """
        SELECT u.id AS user_id, u.name,
               SUM(points) AS total_points
        FROM tournament_entries te
        JOIN users u ON u.id = te.user_id
        LEFT JOIN (
            SELECT tournament_id, white_user_id AS user_id,
                   CASE result WHEN 'white' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
            FROM tournament_games
            UNION ALL
            SELECT tournament_id, black_user_id AS user_id,
                   CASE result WHEN 'black' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
            FROM tournament_games
        ) score ON score.tournament_id = te.tournament_id AND score.user_id = te.user_id
        WHERE te.tournament_id = ?
        GROUP BY u.id, u.name
        ORDER BY total_points DESC, lower(u.name)
        """,
        (tournament_id,),
    ).fetchall()
    existing_pairs = {
        tuple(sorted((row["white_user_id"], row["black_user_id"])))
        for row in db.execute(
            "SELECT white_user_id, black_user_id FROM tournament_games WHERE tournament_id = ?",
            (tournament_id,),
        ).fetchall()
    }
    pairings = []
    remaining = [row["user_id"] for row in standings]
    round_number = db.execute(
        "SELECT COUNT(DISTINCT round_name) AS total FROM tournament_games WHERE tournament_id = ?",
        (tournament_id,),
    ).fetchone()["total"] + 1
    while len(remaining) >= 2:
        left = remaining.pop(0)
        opponent_index = 0
        while opponent_index < len(remaining):
            candidate = remaining[opponent_index]
            if tuple(sorted((left, candidate))) not in existing_pairs:
                break
            opponent_index += 1
        if opponent_index >= len(remaining):
            opponent_index = 0
        right = remaining.pop(opponent_index)
        pairings.append((left, right, f"Round {round_number}"))
    return pairings
