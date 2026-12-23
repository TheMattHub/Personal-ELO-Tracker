from __future__ import annotations

from itertools import combinations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..presentation import tr
from ..routing import Routes
from ..services.members import get_group_members
from ..services.stats import get_group_leaderboard
from ..services.tournaments import swiss_pairings

routes = Routes()


@routes.route("/groups/<slug>/tournaments", methods=("GET", "POST"))
@login_required
def group_tournaments(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_group_members(db, group["id"])

    if request.method == "POST":
        action = request.form["action"]
        if action == "create":
            name = request.form["name"].strip()
            tournament_format = request.form.get("format", "round_robin")
            selected = [int(user_id) for user_id in request.form.getlist("participant_ids")]
            if name and len(selected) >= 2:
                tournament_id = db.insert_and_get_id(
                    "INSERT INTO tournaments (group_id, name, format, status, created_by) VALUES (?, ?, ?, 'active', ?)",
                    (group["id"], name, tournament_format, g.user["id"]),
                )
                db.executemany(
                    "INSERT INTO tournament_entries (tournament_id, user_id) VALUES (?, ?)",
                    [(tournament_id, user_id) for user_id in selected],
                )
                if tournament_format == "knockout":
                    bracket_players = selected[:]
                    if len(bracket_players) % 2 == 1:
                        bracket_players = bracket_players[:-1]
                    for index in range(0, len(bracket_players), 2):
                        white_id = bracket_players[index]
                        black_id = bracket_players[index + 1]
                        db.execute(
                            """
                            INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, round_name)
                            VALUES (?, ?, ?, 'Quarterfinal')
                            """,
                            (tournament_id, white_id, black_id),
                        )
                elif tournament_format == "swiss":
                    seeded = [row["id"] for row in get_group_leaderboard(db, group["id"]) if row["id"] in selected]
                    seeded += [user_id for user_id in selected if user_id not in seeded]
                    for index in range(0, len(seeded) - 1, 2):
                        db.execute(
                            """
                            INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, round_name)
                            VALUES (?, ?, ?, 'Round 1')
                            """,
                            (tournament_id, seeded[index], seeded[index + 1]),
                        )
                else:
                    for white_id, black_id in combinations(selected, 2):
                        db.execute(
                            """
                            INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, round_name)
                            VALUES (?, ?, ?, ?)
                            """,
                            (tournament_id, white_id, black_id, f"Round {tournament_id}"),
                        )
                db.commit()
                flash(tr("Tournament created."), "success")
        elif action == "record":
            db.execute(
                """
                UPDATE tournament_games
                SET result = ?, played_at = ?
                WHERE id = ?
                """,
                (request.form["result"], request.form["played_at"], int(request.form["game_id"])),
            )
            db.commit()
            flash(tr("Tournament game updated."), "success")
        elif action == "pair_next":
            tournament_id = int(request.form["tournament_id"])
            tournament = db.execute(
                "SELECT * FROM tournaments WHERE id = ? AND group_id = ?",
                (tournament_id, group["id"]),
            ).fetchone()
            if tournament and tournament["format"] == "swiss":
                pairings = swiss_pairings(db, tournament_id)
                db.executemany(
                    """
                    INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, round_name)
                    VALUES (?, ?, ?, ?)
                    """,
                    [(tournament_id, white_id, black_id, round_name) for white_id, black_id, round_name in pairings],
                )
                db.commit()
                flash(tr("Next Swiss round generated."), "success")
        elif action == "finish":
            tournament_id = int(request.form["tournament_id"])
            standings = db.execute(
                """
                SELECT user_id, SUM(points) AS total_points
                FROM (
                    SELECT white_user_id AS user_id,
                           CASE result WHEN 'white' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
                    FROM tournament_games WHERE tournament_id = ?
                    UNION ALL
                    SELECT black_user_id AS user_id,
                           CASE result WHEN 'black' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
                    FROM tournament_games WHERE tournament_id = ?
                )
                GROUP BY user_id
                ORDER BY total_points DESC, user_id
                LIMIT 1
                """,
                (tournament_id, tournament_id),
            ).fetchone()
            db.execute(
                "UPDATE tournaments SET status = 'completed', winner_user_id = ? WHERE id = ? AND group_id = ?",
                (standings["user_id"] if standings else None, tournament_id, group["id"]),
            )
            db.commit()
            flash(tr("Tournament marked as completed."), "success")
        return redirect(url_for("group_tournaments", slug=slug))

    tournaments = db.execute(
        """
        SELECT t.*, u.name AS winner_name
        FROM tournaments t
        LEFT JOIN users u ON u.id = t.winner_user_id
        WHERE t.group_id = ?
        ORDER BY t.created_at DESC, t.id DESC
        """,
        (group["id"],),
    ).fetchall()
    games_by_tournament = {}
    standings_by_tournament = {}
    for tournament in tournaments:
        games_by_tournament[tournament["id"]] = db.execute(
            """
            SELECT tg.*, w.name AS white_name, b.name AS black_name
            FROM tournament_games tg
            JOIN users w ON w.id = tg.white_user_id
            JOIN users b ON b.id = tg.black_user_id
            WHERE tg.tournament_id = ?
            ORDER BY tg.id
            """,
            (tournament["id"],),
        ).fetchall()
        standings_by_tournament[tournament["id"]] = db.execute(
            """
            SELECT u.name, user_id, SUM(points) AS total_points
            FROM (
                SELECT white_user_id AS user_id,
                       CASE result WHEN 'white' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
                FROM tournament_games WHERE tournament_id = ?
                UNION ALL
                SELECT black_user_id AS user_id,
                       CASE result WHEN 'black' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
                FROM tournament_games WHERE tournament_id = ?
            ) scoring
            JOIN users u ON u.id = scoring.user_id
            GROUP BY user_id, u.name
            ORDER BY total_points DESC, lower(u.name)
            """,
            (tournament["id"], tournament["id"]),
        ).fetchall()
    return render_template(
        "groups/tournaments.html",
        group=group,
        members=members,
        tournaments=tournaments,
        games_by_tournament=games_by_tournament,
        standings_by_tournament=standings_by_tournament,
    )
