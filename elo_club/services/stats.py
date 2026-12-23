from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from itertools import combinations

from ..elo import calculate_elo_change
from ..presentation import chart_side_name, match_side_label, match_side_player_ids, tr
from ..services.members import get_group_members


def get_group_leaderboard(db, group_id: int):
    return get_ladder_leaderboard(db, group_id, ladder_type="standard")


def get_ladder_leaderboard(db, group_id: int, ladder_type: str = "standard"):
    game_type = "standard" if ladder_type == "standard" else "one_arm_one_brain"
    return db.execute(
        """
        WITH latest AS (
            SELECT rh.user_id, rh.rating_after, rh.delta, rh.match_id,
                   ROW_NUMBER() OVER (PARTITION BY rh.user_id ORDER BY m.played_at DESC, m.id DESC) AS rn
            FROM rating_history rh
            JOIN matches m ON m.id = rh.match_id
            WHERE rh.group_id = ? AND rh.ladder_type = ?
              AND m.deleted_at IS NULL
              AND m.confirmation_status = 'confirmed'
              AND m.game_type = ?
        ),
        stats AS (
            SELECT user_id,
                   COUNT(*) AS games,
                   SUM(draw_value) AS draws,
                   SUM(win_value) AS wins
            FROM (
                SELECT m.id, m.white_user_id AS user_id, 'white' AS side,
                       CASE WHEN m.result = 'draw' THEN 1 ELSE 0 END AS draw_value,
                       CASE WHEN m.result = 'white' THEN 1 ELSE 0 END AS win_value
                FROM matches m
                WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ?
                UNION ALL
                SELECT m.id, m.black_user_id AS user_id, 'black' AS side,
                       CASE WHEN m.result = 'draw' THEN 1 ELSE 0 END AS draw_value,
                       CASE WHEN m.result = 'black' THEN 1 ELSE 0 END AS win_value
                FROM matches m
                WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ?
                UNION ALL
                SELECT m.id, m.white_partner_user_id AS user_id, 'white' AS side,
                       CASE WHEN m.result = 'draw' THEN 1 ELSE 0 END AS draw_value,
                       CASE WHEN m.result = 'white' THEN 1 ELSE 0 END AS win_value
                FROM matches m
                WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ? AND m.white_partner_user_id IS NOT NULL
                UNION ALL
                SELECT m.id, m.black_partner_user_id AS user_id, 'black' AS side,
                       CASE WHEN m.result = 'draw' THEN 1 ELSE 0 END AS draw_value,
                       CASE WHEN m.result = 'black' THEN 1 ELSE 0 END AS win_value
                FROM matches m
                WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ? AND m.black_partner_user_id IS NOT NULL
            )
            GROUP BY user_id
         )
        SELECT u.id, u.name, u.email, u.avatar_color, u.avatar_icon, u.tagline, m.is_retired, COALESCE(latest.rating_after, g.starting_rating) AS rating,
                COALESCE(latest.delta, 0) AS last_delta, COALESCE(stats.games, 0) AS games,
                COALESCE(stats.wins, 0) AS wins, COALESCE(stats.draws, 0) AS draws,
                COALESCE(stats.games, 0) - COALESCE(stats.wins, 0) - COALESCE(stats.draws, 0) AS losses
         FROM memberships m
        JOIN users u ON u.id = m.user_id
        JOIN groups_workspace g ON g.id = m.group_id
        LEFT JOIN latest ON latest.user_id = u.id AND latest.rn = 1
        LEFT JOIN stats ON stats.user_id = u.id
        WHERE m.group_id = ? AND m.is_active = 1
        -- Nobody gets on the podium without playing
        ORDER BY COALESCE(stats.games, 0) = 0, rating DESC, wins DESC, lower(u.name)
        """,
        (group_id, ladder_type, game_type, group_id, game_type, group_id, game_type, group_id, game_type, group_id, game_type, group_id),
    ).fetchall()


def get_standing(leaderboard, user_id: int) -> dict | None:
    """Where one player sits on the ladder, and who is within reach."""
    for index, player in enumerate(leaderboard):
        if player["id"] == user_id:
            above = leaderboard[index - 1] if index else None
            below = leaderboard[index + 1] if index + 1 < len(leaderboard) else None
            return {
                "player": player,
                "position": index + 1,
                "above": above,
                "gap_above": max(1, round(above["rating"] - player["rating"])) if above else None,
                "gap_below": round(player["rating"] - below["rating"]) if below and below["games"] else None,
            }
    return None


def get_recent_matches(db, group_id: int, limit: int = 12):
    return db.execute(
        """
        SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
               b.name AS black_name, bp.name AS black_partner_name,
               r.name AS reporter_name, s.name AS season_name
        FROM matches m
        JOIN users w ON w.id = m.white_user_id
        LEFT JOIN users wp ON wp.id = m.white_partner_user_id
        JOIN users b ON b.id = m.black_user_id
        LEFT JOIN users bp ON bp.id = m.black_partner_user_id
        JOIN users r ON r.id = m.reported_by
        LEFT JOIN seasons s ON s.id = m.season_id
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
        ORDER BY m.played_at DESC, m.id DESC
        LIMIT ?
        """,
        (group_id, limit),
    ).fetchall()


def get_active_season(db, group_id: int):
    return db.execute(
        """
        SELECT * FROM seasons
        WHERE group_id = ? AND is_active = 1
        ORDER BY start_date DESC, id DESC
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()


def get_color_stats(db, group_id: int):
    return db.execute(
        """
        SELECT u.id, u.name,
               SUM(CASE WHEN m.white_user_id = u.id OR m.white_partner_user_id = u.id THEN 1 ELSE 0 END) AS white_games,
               SUM(CASE WHEN m.black_user_id = u.id OR m.black_partner_user_id = u.id THEN 1 ELSE 0 END) AS black_games,
               SUM(CASE WHEN (m.white_user_id = u.id OR m.white_partner_user_id = u.id) AND m.result = 'white' THEN 1 ELSE 0 END) AS white_wins,
               SUM(CASE WHEN (m.black_user_id = u.id OR m.black_partner_user_id = u.id) AND m.result = 'black' THEN 1 ELSE 0 END) AS black_wins
        FROM memberships ms
        JOIN users u ON u.id = ms.user_id
        LEFT JOIN matches m ON m.group_id = ms.group_id AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
            AND (m.white_user_id = u.id OR m.black_user_id = u.id OR m.white_partner_user_id = u.id OR m.black_partner_user_id = u.id)
        WHERE ms.group_id = ? AND ms.is_active = 1
        GROUP BY u.id, u.name
        ORDER BY lower(u.name)
        """,
        (group_id,),
    ).fetchall()


def get_opening_stats(db, group_id: int):
    return db.execute(
        """
        SELECT COALESCE(opening_name, 'Unknown opening') AS opening_name,
               COALESCE(opening_code, '') AS opening_code,
               COUNT(*) AS games,
               SUM(CASE WHEN result = 'white' THEN 1 ELSE 0 END) AS white_wins,
               SUM(CASE WHEN result = 'black' THEN 1 ELSE 0 END) AS black_wins,
               SUM(CASE WHEN result = 'draw' THEN 1 ELSE 0 END) AS draws
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        GROUP BY COALESCE(opening_name, 'Unknown opening'), COALESCE(opening_code, '')
        ORDER BY games DESC, opening_name
        LIMIT 12
        """,
        (group_id,),
    ).fetchall()


def get_belt_history(db, group_id: int):
    matches = db.execute(
        """
        SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
               b.name AS black_name, bp.name AS black_partner_name
        FROM matches m
        JOIN users w ON w.id = m.white_user_id
        LEFT JOIN users wp ON wp.id = m.white_partner_user_id
        JOIN users b ON b.id = m.black_user_id
        LEFT JOIN users bp ON bp.id = m.black_partner_user_id
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = 'standard'
        ORDER BY m.played_at ASC, m.id ASC
        """,
        (group_id,),
    ).fetchall()
    holder_id = None
    holder_name = None
    history = []
    for match in matches:
        if match["result"] == "draw":
            continue
        winner_side = "white" if match["result"] == "white" else "black"
        loser_side = "black" if winner_side == "white" else "white"
        winner_id = tuple(sorted(match_side_player_ids(match, winner_side)))
        winner_name = match_side_label(match, winner_side)
        loser_id = tuple(sorted(match_side_player_ids(match, loser_side)))
        loser_name = match_side_label(match, loser_side)
        if holder_id is None:
            holder_id = winner_id
            holder_name = winner_name
            history.append({"played_at": match["played_at"], "holder_name": holder_name, "reason": tr("Claimed the belt")})
        elif loser_id == holder_id:
            holder_id = winner_id
            holder_name = winner_name
            history.append({"played_at": match["played_at"], "holder_name": holder_name, "reason": tr("Took the belt from {name}", name=loser_name)})
    return {"current_holder_id": holder_id, "current_holder_name": holder_name, "history": history[::-1][:12]}


def get_player_trends(db, group_id: int):
    members = {row["id"]: row["name"] for row in get_group_members(db, group_id)}
    matches = db.execute(
        """
        SELECT *
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        ORDER BY played_at ASC, id ASC
        """,
        (group_id,),
    ).fetchall()
    history = defaultdict(list)
    for match in matches:
        white_team = match_side_player_ids(match, "white")
        black_team = match_side_player_ids(match, "black")
        if match["result"] == "white":
            outcomes = {user_id: "W" for user_id in white_team} | {user_id: "L" for user_id in black_team}
        elif match["result"] == "black":
            outcomes = {user_id: "L" for user_id in white_team} | {user_id: "W" for user_id in black_team}
        else:
            outcomes = {user_id: "D" for user_id in white_team + black_team}
        for user_id, outcome in outcomes.items():
            history[user_id].append({"outcome": outcome, "played_at": match["played_at"]})

    trends = []
    for user_id, name in members.items():
        series = history[user_id]
        recent = "".join(item["outcome"] for item in series[-5:]) or "-"
        win_streak = 0
        unbeaten_streak = 0
        for item in reversed(series):
            if item["outcome"] == "W":
                win_streak += 1
                unbeaten_streak += 1
            elif item["outcome"] == "D":
                unbeaten_streak += 1
                if win_streak == 0:
                    pass
                else:
                    break
            else:
                break
        last_played = series[-1]["played_at"] if series else None
        trends.append(
            {
                "user_id": user_id,
                "name": name,
                "recent_form": recent,
                "win_streak": win_streak,
                "unbeaten_streak": unbeaten_streak,
                "games_played": len(series),
                "last_played": last_played,
            }
        )
    return trends


def get_group_records(db, group_id: int):
    biggest_upset = db.execute(
        """
        SELECT winner.name AS winner_name, loser.name AS loser_name, ABS(winner_history.rating_before - loser_history.rating_before) AS gap,
               m.played_at
        FROM rating_history winner_history
        JOIN rating_history loser_history ON loser_history.match_id = winner_history.match_id AND loser_history.user_id != winner_history.user_id
        JOIN matches m ON m.id = winner_history.match_id
        JOIN users winner ON winner.id = winner_history.user_id
        JOIN users loser ON loser.id = loser_history.user_id
        WHERE winner_history.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
          AND (
            (m.result = 'white' AND m.white_user_id = winner_history.user_id) OR
            (m.result = 'black' AND m.black_user_id = winner_history.user_id)
          )
          AND m.game_type = 'standard'
          AND winner_history.rating_before < loser_history.rating_before
        ORDER BY gap DESC, m.played_at DESC
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    biggest_gain = db.execute(
        """
        SELECT u.name, MAX(rh.delta) AS best_gain
        FROM rating_history rh
        JOIN users u ON u.id = rh.user_id
        WHERE rh.group_id = ? AND rh.ladder_type = 'standard'
        GROUP BY u.id, u.name
        ORDER BY best_gain DESC, lower(u.name)
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    peak_rating = db.execute(
        """
        SELECT u.name, MAX(rh.rating_after) AS peak_rating
        FROM rating_history rh
        JOIN users u ON u.id = rh.user_id
        WHERE rh.group_id = ? AND rh.ladder_type = 'standard'
        GROUP BY u.id, u.name
        ORDER BY peak_rating DESC, lower(u.name)
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    hottest_month = db.execute(
        """
        SELECT u.name, SUM(rh.delta) AS monthly_gain, substr(m.played_at, 1, 7) AS month_key
        FROM rating_history rh
        JOIN matches m ON m.id = rh.match_id
        JOIN users u ON u.id = rh.user_id
        WHERE rh.group_id = ? AND rh.ladder_type = 'standard'
        GROUP BY u.id, u.name, month_key
        ORDER BY monthly_gain DESC, month_key DESC
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    return {
        "biggest_upset": biggest_upset,
        "biggest_gain": biggest_gain,
        "peak_rating": peak_rating,
        "hottest_month": hottest_month,
    }


def get_activity_nudges(db, group_id: int):
    current_month = datetime.now().strftime("%Y-%m")
    monthly = db.execute(
        """
        SELECT u.name, COUNT(*) AS total
        FROM (
            SELECT white_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
            UNION ALL
            SELECT black_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
            UNION ALL
            SELECT white_partner_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND white_partner_user_id IS NOT NULL
            UNION ALL
            SELECT black_partner_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND black_partner_user_id IS NOT NULL
        ) played
        JOIN users u ON u.id = played.user_id
        WHERE substr(played_at, 1, 7) = ?
        GROUP BY u.id, u.name
        ORDER BY total DESC, lower(u.name)
        LIMIT 3
        """,
        (group_id, group_id, group_id, group_id, current_month),
    ).fetchall()
    inactive = db.execute(
        """
        SELECT u.name, MAX(played.played_at) AS last_played
        FROM memberships ms
        JOIN users u ON u.id = ms.user_id
        LEFT JOIN (
            SELECT white_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
            UNION ALL
            SELECT black_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
            UNION ALL
            SELECT white_partner_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND white_partner_user_id IS NOT NULL
            UNION ALL
            SELECT black_partner_user_id AS user_id, played_at FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND black_partner_user_id IS NOT NULL
        ) played ON played.user_id = u.id
        WHERE ms.group_id = ? AND ms.is_active = 1 AND ms.is_retired = 0
        GROUP BY u.id, u.name
        ORDER BY (last_played IS NOT NULL) DESC, last_played ASC, lower(u.name)
        """,
        (group_id, group_id, group_id, group_id, group_id),
    ).fetchall()
    return {"monthly_leaders": monthly, "inactive_players": inactive[:5]}


def get_achievements(db, group_id: int):
    leaderboard = [row for row in get_group_leaderboard(db, group_id) if not row["is_retired"]]
    trends = get_player_trends(db, group_id)
    results = []
    if leaderboard and leaderboard[0]["games"]:
        top = leaderboard[0]
        results.append({"title": "Table Boss", "player": top["name"], "description": tr("Current rating leader.")})
    most_draws = max(leaderboard, key=lambda row: row["draws"], default=None)
    if most_draws and most_draws["draws"] > 0:
        results.append({"title": "Draw Specialist", "player": most_draws["name"], "description": tr("{count} drawn games.", count=most_draws["draws"])})
    giant_killer = get_group_records(db, group_id)["biggest_upset"]
    if giant_killer:
        results.append({"title": "Giant Killer", "player": giant_killer["winner_name"], "description": tr("Beat {name} as the underdog.", name=giant_killer["loser_name"])})
    hottest = max(trends, key=lambda row: row["win_streak"], default=None)
    if hottest and hottest["win_streak"] > 1:
        results.append({"title": "Heat Check", "player": hottest["name"], "description": tr("{count} straight wins.", count=hottest["win_streak"])})
    coffee_shark = db.execute(
        """
        SELECT u.name, SUM(amount) AS total
        FROM coffee_ledger c
        JOIN users u ON u.id = c.creditor_user_id
        WHERE c.group_id = ?
        GROUP BY u.id, u.name
        ORDER BY total DESC, lower(u.name)
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    if coffee_shark and coffee_shark["total"]:
        results.append({"title": "Coffee Shark", "player": coffee_shark["name"], "description": tr("Has earned {count} coffee credits.", count=coffee_shark["total"])})
    return results


def get_weekly_missions(db, group_id: int, user_id: int):
    missions = []
    recent_date = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")
    this_week_games = db.execute(
        """
        SELECT COUNT(*) AS total
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
          AND (white_user_id = ? OR black_user_id = ?)
          AND played_at >= ?
        """,
        (group_id, user_id, user_id, recent_date),
    ).fetchone()["total"]
    color_split = db.execute(
        """
        SELECT
            SUM(CASE WHEN white_user_id = ? THEN 1 ELSE 0 END) AS white_games,
            SUM(CASE WHEN black_user_id = ? THEN 1 ELSE 0 END) AS black_games
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
          AND played_at >= ?
        """,
        (user_id, user_id, group_id, recent_date),
    ).fetchone()
    ratings = {row["id"]: row["rating"] for row in get_group_leaderboard(db, group_id)}
    recent_wins = db.execute(
        """
        SELECT CASE WHEN white_user_id = ? THEN black_user_id ELSE white_user_id END AS opponent_id
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND game_type = 'standard'
          AND played_at >= ?
          AND ((result = 'white' AND white_user_id = ?) OR (result = 'black' AND black_user_id = ?))
        """,
        (user_id, group_id, recent_date, user_id, user_id),
    ).fetchall()
    above_me = sum(1 for win in recent_wins if ratings.get(win["opponent_id"], 0) > ratings.get(user_id, 0))
    missions.append({"title": tr("Three-game week"), "progress": min(this_week_games, 3), "target": 3})
    missions.append({"title": tr("Play both colors"), "progress": int((color_split["white_games"] or 0) > 0) + int((color_split["black_games"] or 0) > 0), "target": 2})
    missions.append({"title": tr("Beat someone above you"), "progress": min(above_me, 1), "target": 1})
    return missions


def get_team_standings(db, group_id: int):
    teams = db.execute(
        """
        SELECT t.id, t.name, t.color,
               COUNT(DISTINCT m.user_id) AS members
        FROM teams t
        LEFT JOIN memberships m ON m.team_id = t.id AND m.is_active = 1
        WHERE t.group_id = ?
        GROUP BY t.id, t.name, t.color
        ORDER BY lower(t.name)
        """,
        (group_id,),
    ).fetchall()
    standings = []
    for team in teams:
        row = db.execute(
            """
            SELECT
                SUM(CASE
                    WHEN ms.team_id = ? AND (
                        (matches.result = 'white' AND (matches.white_user_id = ms.user_id OR matches.white_partner_user_id = ms.user_id)) OR
                        (matches.result = 'black' AND (matches.black_user_id = ms.user_id OR matches.black_partner_user_id = ms.user_id))
                    )
                    THEN 1 ELSE 0 END) AS wins,
                SUM(CASE
                    WHEN ms.team_id = ? AND (
                        (matches.result = 'white' AND (matches.black_user_id = ms.user_id OR matches.black_partner_user_id = ms.user_id)) OR
                        (matches.result = 'black' AND (matches.white_user_id = ms.user_id OR matches.white_partner_user_id = ms.user_id))
                    )
                    THEN 1 ELSE 0 END) AS losses,
                SUM(CASE WHEN ms.team_id = ? AND matches.result = 'draw' THEN 1 ELSE 0 END) AS draws
            FROM memberships ms
            LEFT JOIN matches ON matches.group_id = ms.group_id AND matches.deleted_at IS NULL AND matches.confirmation_status = 'confirmed'
                AND (
                    matches.white_user_id = ms.user_id OR matches.black_user_id = ms.user_id
                    OR matches.white_partner_user_id = ms.user_id OR matches.black_partner_user_id = ms.user_id
                )
            WHERE ms.group_id = ? AND ms.is_active = 1
            """,
            (team["id"], team["id"], team["id"], group_id),
        ).fetchone()
        standings.append(
            {
                "id": team["id"],
                "name": team["name"],
                "color": team["color"],
                "members": team["members"],
                "wins": row["wins"] or 0,
                "losses": row["losses"] or 0,
                "draws": row["draws"] or 0,
                "points": (row["wins"] or 0) * 3 + (row["draws"] or 0),
            }
        )
    return sorted(standings, key=lambda row: (-row["points"], -row["wins"], row["name"].lower()))


def get_match_suggestions(db, group_id: int, limit: int = 4, user_id: int | None = None):
    players = [player for player in get_group_leaderboard(db, group_id) if not player["is_retired"]]
    group_row = db.execute(
        "SELECT default_k_factor FROM groups_workspace WHERE id = ?",
        (group_id,),
    ).fetchone()
    k_factor = int(group_row["default_k_factor"]) if group_row else 24
    pair_history = {
        tuple(sorted((row["white_user_id"], row["black_user_id"]))): row
        for row in db.execute(
            """
            SELECT MIN(white_user_id, black_user_id) AS white_user_id,
                   MAX(white_user_id, black_user_id) AS black_user_id,
                   COUNT(*) AS games,
                   MAX(played_at) AS last_played
            FROM matches
            WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND game_type = 'standard'
            GROUP BY MIN(white_user_id, black_user_id), MAX(white_user_id, black_user_id)
            """,
            (group_id,),
        ).fetchall()
    }

    suggestions = []
    player_pairs = []
    if user_id is None:
        player_pairs = list(combinations(players, 2))
    else:
        current_player = next((player for player in players if player["id"] == user_id), None)
        if current_player is None:
            return []
        player_pairs = [(current_player, opponent) for opponent in players if opponent["id"] != user_id]

    for left, right in player_pairs:
        pair_key = tuple(sorted((left["id"], right["id"])))
        history = pair_history.get(pair_key)
        games = history["games"] if history else 0
        last_played = history["last_played"] if history else None
        focus = left if user_id is None else next(player for player in (left, right) if player["id"] == user_id)
        opponent = right if focus["id"] == left["id"] else left
        rating_gap = opponent["rating"] - focus["rating"]
        win_delta = calculate_elo_change(focus["rating"], opponent["rating"], 1.0, k_factor)
        loss_delta = calculate_elo_change(focus["rating"], opponent["rating"], 0.0, k_factor)
        suggestions.append(
            {
                "left": left,
                "right": right,
                "player": focus,
                "opponent": opponent,
                "games": games,
                "last_played": last_played,
                "rating_gap": round(rating_gap),
                "win_points": round(win_delta, 1),
                "loss_points": round(abs(loss_delta), 1),
                "score": win_delta,
            }
        )

    return sorted(suggestions, key=lambda item: (-item["score"], item["opponent"]["name"].lower()))[:limit]


def get_hall_of_fame(db, group_id: int):
    champions = [player for player in get_group_leaderboard(db, group_id) if player["games"] and not player["is_retired"]]
    champion = champions[0] if champions else None
    most_wins = db.execute(
        """
        SELECT u.name, COUNT(*) AS total
        FROM matches m
        JOIN users u
          ON (u.id = m.white_user_id AND m.result = 'white')
          OR (u.id = m.black_user_id AND m.result = 'black')
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = 'standard'
        GROUP BY u.id, u.name
        ORDER BY total DESC, lower(u.name)
        LIMIT 1
        """,
        (group_id,),
    ).fetchone()
    busiest = db.execute(
        """
        SELECT u.name, COUNT(*) AS total
        FROM (
            SELECT white_user_id AS user_id FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND game_type = 'standard'
            UNION ALL
            SELECT black_user_id AS user_id FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed' AND game_type = 'standard'
        ) played
        JOIN users u ON u.id = played.user_id
        GROUP BY u.id, u.name
        ORDER BY total DESC, lower(u.name)
        LIMIT 1
        """,
        (group_id, group_id),
    ).fetchone()
    tournament_winners = db.execute(
        """
        SELECT u.name, COUNT(*) AS titles
        FROM tournaments t
        JOIN users u ON u.id = t.winner_user_id
        WHERE t.group_id = ? AND t.winner_user_id IS NOT NULL
        GROUP BY u.id, u.name
        ORDER BY titles DESC, lower(u.name)
        LIMIT 5
        """,
        (group_id,),
    ).fetchall()
    return {
        "champion": champion,
        "most_wins": most_wins,
        "busiest": busiest,
        "tournament_winners": tournament_winners,
    }


def build_rating_series(rows, max_series: int = 8) -> dict | None:
    if not rows:
        return None

    matches = []
    match_index = {}
    for row in rows:
        if row["match_id"] not in match_index:
            match_index[row["match_id"]] = len(matches)
            matches.append(
                {
                    "date": row["played_at"],
                    "label": f"{chart_side_name(row['white_name'], row['white_partner_name'])} vs {chart_side_name(row['black_name'], row['black_partner_name'])}",
                }
            )

    series_map = defaultdict(list)
    for row in rows:
        series_map[row["name"]].append(
            {
                "i": match_index[row["match_id"]],
                "r": round(row["rating_after"], 1),
                "d": round(row["delta"], 1),
            }
        )

    included = list(series_map.items())
    if not included or len(matches) < 2:
        return None
    included.sort(key=lambda item: (-len(item[1]), item[0].lower()))
    overflow = max(0, len(included) - max_series)
    included = included[:max_series]

    series = [
        {"name": name, "points": points, "last": round(points[-1]["r"])}
        for name, points in included
    ]
    return {"matches": matches, "series": series, "overflow": overflow}


def get_rating_sparklines(db, group_id: int, ladder_type: str = "standard", points: int = 20) -> dict[int, list[float]]:
    game_type = "standard" if ladder_type == "standard" else "one_arm_one_brain"
    rows = db.execute(
        """
        SELECT rh.user_id, rh.rating_after
        FROM rating_history rh
        JOIN matches m ON m.id = rh.match_id
        WHERE rh.group_id = ? AND rh.ladder_type = ?
          AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ?
        ORDER BY m.played_at ASC, m.id ASC, rh.id ASC
        """,
        (group_id, ladder_type, game_type),
    ).fetchall()
    sparklines: dict[int, list[float]] = defaultdict(list)
    for row in rows:
        sparklines[row["user_id"]].append(round(row["rating_after"], 1))
    return {user_id: values[-points:] for user_id, values in sparklines.items()}


def get_monthly_activity(db, group_id: int, months: int = 12):
    rows = db.execute(
        """
        SELECT substr(played_at, 1, 7) AS month,
               COUNT(*) AS total,
               SUM(CASE WHEN result = 'draw' THEN 1 ELSE 0 END) AS draws
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        GROUP BY month
        ORDER BY month DESC
        LIMIT ?
        """,
        (group_id, months),
    ).fetchall()
    return [dict(row) for row in reversed(rows)]


def build_member_series(db, group_id: int, user_id: int) -> dict:
    results = {}
    for ladder_type, game_type in (("standard", "standard"), ("braccio_mente", "one_arm_one_brain")):
        rows = db.execute(
            """
            SELECT rh.rating_after, rh.delta, m.played_at, m.result,
                   m.white_user_id, m.white_partner_user_id, m.black_user_id, m.black_partner_user_id,
                   white.name AS white_name, white_partner.name AS white_partner_name,
                   black.name AS black_name, black_partner.name AS black_partner_name
            FROM rating_history rh
            JOIN matches m ON m.id = rh.match_id
            JOIN users white ON white.id = m.white_user_id
            LEFT JOIN users white_partner ON white_partner.id = m.white_partner_user_id
            JOIN users black ON black.id = m.black_user_id
            LEFT JOIN users black_partner ON black_partner.id = m.black_partner_user_id
            WHERE rh.group_id = ? AND rh.ladder_type = ? AND rh.user_id = ?
              AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = ?
            ORDER BY m.played_at ASC, m.id ASC, rh.id ASC
            """,
            (group_id, ladder_type, user_id, game_type),
        ).fetchall()
        points = []
        for position, row in enumerate(rows):
            on_white = user_id in {row["white_user_id"], row["white_partner_user_id"]}
            if row["result"] == "draw":
                outcome = "D"
            elif (row["result"] == "white") == on_white:
                outcome = "W"
            else:
                outcome = "L"
            opponent_side = "black" if on_white else "white"
            opponent = chart_side_name(row[f"{opponent_side}_name"], row[f"{opponent_side}_partner_name"])
            points.append(
                {
                    "i": position,
                    "r": round(row["rating_after"], 1),
                    "d": round(row["delta"], 1),
                    "date": row["played_at"],
                    "vs": opponent,
                    "o": outcome,
                }
            )
        results[ladder_type] = points
    return results
