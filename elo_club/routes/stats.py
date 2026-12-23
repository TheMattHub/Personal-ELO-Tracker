from __future__ import annotations

from statistics import mean

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..presentation import result_label, tr
from ..routing import Routes
from ..services.members import get_group_members
from ..services.stats import (
    build_rating_series,
    get_achievements,
    get_activity_nudges,
    get_belt_history,
    get_color_stats,
    get_group_leaderboard,
    get_group_records,
    get_hall_of_fame,
    get_ladder_leaderboard,
    get_match_suggestions,
    get_monthly_activity,
    get_opening_stats,
    get_player_trends,
    get_recent_matches,
    get_team_standings,
)

routes = Routes()


@routes.route("/groups/<slug>/stats")
@login_required
def group_stats(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    members = get_group_members(db, group["id"])
    match_rows = get_recent_matches(db, group["id"], limit=500)
    ratings = db.execute(
        """
        SELECT rh.*, u.name, m.played_at, m.result, m.white_user_id, m.white_partner_user_id, m.black_user_id, m.black_partner_user_id,
               m.notes, white.name AS white_name, white_partner.name AS white_partner_name,
                black.name AS black_name, black_partner.name AS black_partner_name
        FROM rating_history rh
        JOIN matches m ON m.id = rh.match_id
        JOIN users u ON u.id = rh.user_id
        JOIN users white ON white.id = m.white_user_id
        LEFT JOIN users white_partner ON white_partner.id = m.white_partner_user_id
        JOIN users black ON black.id = m.black_user_id
        LEFT JOIN users black_partner ON black_partner.id = m.black_partner_user_id
        WHERE rh.group_id = ? AND rh.ladder_type = 'standard'
          AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = 'standard'
        ORDER BY m.played_at ASC, m.id ASC, rh.id ASC
        """,
        (group["id"],),
    ).fetchall()
    braccio_ratings = db.execute(
        """
        SELECT rh.*, u.name, m.played_at, m.result, m.white_user_id, m.white_partner_user_id, m.black_user_id, m.black_partner_user_id,
               m.notes, white.name AS white_name, white_partner.name AS white_partner_name,
               black.name AS black_name, black_partner.name AS black_partner_name
        FROM rating_history rh
        JOIN matches m ON m.id = rh.match_id
        JOIN users u ON u.id = rh.user_id
        JOIN users white ON white.id = m.white_user_id
        LEFT JOIN users white_partner ON white_partner.id = m.white_partner_user_id
        JOIN users black ON black.id = m.black_user_id
        LEFT JOIN users black_partner ON black_partner.id = m.black_partner_user_id
        WHERE rh.group_id = ? AND rh.ladder_type = 'braccio_mente'
          AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = 'one_arm_one_brain'
        ORDER BY m.played_at ASC, m.id ASC, rh.id ASC
        """,
        (group["id"],),
    ).fetchall()

    rivalry_rows = db.execute(
        """
        SELECT
            MIN(u1.name, u2.name) AS player_one,
            MAX(u1.name, u2.name) AS player_two,
            COUNT(*) AS games,
            SUM(CASE WHEN m.result = 'draw' THEN 1 ELSE 0 END) AS draws
        FROM matches m
        JOIN users u1 ON u1.id = m.white_user_id
        JOIN users u2 ON u2.id = m.black_user_id
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
        GROUP BY player_one, player_two
        HAVING COUNT(*) > 0
        ORDER BY games DESC, player_one
        LIMIT 10
        """,
        (group["id"],),
    ).fetchall()

    busiest_day = db.execute(
        """
        SELECT played_at, COUNT(*) AS total
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        GROUP BY played_at
        ORDER BY total DESC, played_at DESC
        LIMIT 1
        """,
        (group["id"],),
    ).fetchone()

    chart_data = build_rating_series(ratings)
    braccio_chart_data = build_rating_series(braccio_ratings)
    monthly_activity = get_monthly_activity(db, group["id"])

    average_games = round(mean([row["games"] for row in get_group_leaderboard(db, group["id"])]) if members else 0, 1)
    leaderboard = get_group_leaderboard(db, group["id"])
    braccio_average_games = round(mean([row["games"] for row in get_ladder_leaderboard(db, group["id"], "braccio_mente")]) if members else 0, 1)
    color_stats = get_color_stats(db, group["id"])
    opening_stats = get_opening_stats(db, group["id"])
    belt = get_belt_history(db, group["id"])
    trends = get_player_trends(db, group["id"])
    records = get_group_records(db, group["id"])
    nudges = get_activity_nudges(db, group["id"])
    achievements = get_achievements(db, group["id"])
    team_standings = get_team_standings(db, group["id"])

    return render_template(
        "groups/stats.html",
        group=group,
        members=members,
        match_rows=match_rows,
        rivalry_rows=rivalry_rows,
        busiest_day=busiest_day,
        chart_data=chart_data,
        braccio_chart_data=braccio_chart_data,
        monthly_activity=monthly_activity,
        leaderboard=leaderboard,
        average_games=average_games,
        braccio_average_games=braccio_average_games,
        braccio_leaderboard=get_ladder_leaderboard(db, group["id"], "braccio_mente"),
        color_stats=color_stats,
        opening_stats=opening_stats,
        belt=belt,
        trends=trends,
        records=records,
        nudges=nudges,
        achievements=achievements,
        team_standings=team_standings,
    )


@routes.route("/groups/<slug>/suggestions")
@login_required
def group_suggestions(slug: str):
    group = group_membership_or_404(slug)
    suggestions = get_match_suggestions(get_db(), group["id"], limit=12, user_id=g.user["id"])
    return render_template("groups/suggestions.html", group=group, suggestions=suggestions)


@routes.route("/groups/<slug>/head-to-head")
@login_required
def group_head_to_head(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_group_members(db, group["id"])
    left_id = request.args.get("left", "").strip()
    right_id = request.args.get("right", "").strip()
    comparison = None
    summary = None
    selected_players = None
    if left_id.isdigit() and right_id.isdigit() and left_id != right_id:
        selected_players = {
            int(left_id): next((member for member in members if member["id"] == int(left_id)), None),
            int(right_id): next((member for member in members if member["id"] == int(right_id)), None),
        }
        comparison = db.execute(
            """
            SELECT m.*, w.name AS white_name, b.name AS black_name
            FROM matches m
            JOIN users w ON w.id = m.white_user_id
            JOIN users b ON b.id = m.black_user_id
            WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed' AND m.game_type = 'standard'
              AND ((m.white_user_id = ? AND m.black_user_id = ?) OR (m.white_user_id = ? AND m.black_user_id = ?))
            ORDER BY m.played_at DESC, m.id DESC
            """,
            (group["id"], int(left_id), int(right_id), int(right_id), int(left_id)),
        ).fetchall()
        if selected_players[int(left_id)] and selected_players[int(right_id)]:
            left_wins = 0
            right_wins = 0
            draws = 0
            latest_match = comparison[0] if comparison else None
            for match in comparison:
                if match["result"] == "draw":
                    draws += 1
                elif (
                    (match["result"] == "white" and match["white_user_id"] == int(left_id))
                    or (match["result"] == "black" and match["black_user_id"] == int(left_id))
                ):
                    left_wins += 1
                else:
                    right_wins += 1
            summary = {
                "left_player": selected_players[int(left_id)],
                "right_player": selected_players[int(right_id)],
                "total_games": len(comparison),
                "left_wins": left_wins,
                "right_wins": right_wins,
                "draws": draws,
                "latest_match": latest_match,
            }
    return render_template(
        "groups/head_to_head.html",
        group=group,
        members=members,
        comparison=comparison,
        summary=summary,
        selected_players=selected_players,
        left_id=left_id,
        right_id=right_id,
        result_label=result_label,
    )


@routes.route("/groups/<slug>/winners")
@login_required
def group_winners(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    hall_of_fame = get_hall_of_fame(db, group["id"])
    season_summaries = db.execute(
        """
        WITH season_rank AS (
            SELECT season_id, player_name, rating_after,
                   ROW_NUMBER() OVER (PARTITION BY season_id ORDER BY rating_after DESC, lower(player_name)) AS rn
            FROM (
                SELECT s.id AS season_id, u.name AS player_name, rh.rating_after,
                       ROW_NUMBER() OVER (PARTITION BY s.id, u.id ORDER BY m.played_at DESC, m.id DESC) AS latest
                FROM seasons s
                JOIN matches m ON m.season_id = s.id AND m.deleted_at IS NULL AND m.game_type = 'standard'
                JOIN rating_history rh ON rh.match_id = m.id AND rh.ladder_type = 'standard'
                JOIN users u ON u.id = rh.user_id
                WHERE s.group_id = ?
            )
            WHERE latest = 1
        )
        SELECT s.id AS season_id, s.name AS season_name, s.end_date, s.is_active,
               season_rank.player_name, season_rank.rating_after
        FROM seasons s
        LEFT JOIN season_rank ON season_rank.season_id = s.id AND season_rank.rn = 1
        WHERE s.group_id = ?
        ORDER BY s.is_active DESC, s.start_date DESC, s.id DESC
        """,
        (group["id"], group["id"]),
    ).fetchall()
    return render_template("groups/winners.html", group=group, hall_of_fame=hall_of_fame, season_summaries=season_summaries)
