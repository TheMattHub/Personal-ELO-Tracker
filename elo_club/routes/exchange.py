from __future__ import annotations

import csv
import io
from datetime import datetime

from flask import Response, flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..elo import recalculate_group_ratings
from ..presentation import build_time_control_label, time_control_label, tr
from ..routing import Routes
from ..services.pgn import build_pgn, parse_pgn_bundle, parse_pgn_time_control
from ..services.stats import get_group_leaderboard, get_recent_matches

routes = Routes()


@routes.route("/groups/<slug>/pgn", methods=("GET", "POST"))
@login_required
def group_pgn(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    if request.method == "POST":
        imported = 0
        for game in parse_pgn_bundle(request.form["pgn_bundle"]):
            tags = game["tags"]
            white = db.execute("SELECT id FROM users WHERE name = ?", (tags.get("White", ""),)).fetchone()
            black = db.execute("SELECT id FROM users WHERE name = ?", (tags.get("Black", ""),)).fetchone()
            if not white or not black:
                continue
            result_map = {"1-0": "white", "0-1": "black", "1/2-1/2": "draw"}
            time_control_base_seconds, time_control_increment_seconds = parse_pgn_time_control(tags.get("TimeControl"))
            db.execute(
                """
                INSERT INTO matches
                (group_id, white_user_id, black_user_id, result, played_at, time_control_label, time_control_base_seconds, time_control_increment_seconds, confirmation_status, confirmed_by, opening_name, opening_code, pgn_text, notes, reported_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?, ?, ?, ?, ?)
                """,
                (
                    group["id"],
                    white["id"],
                    black["id"],
                    result_map.get(tags.get("Result", "1/2-1/2"), "draw"),
                    tags.get("Date", datetime.now().strftime("%Y-%m-%d")).replace(".", "-"),
                    build_time_control_label(time_control_base_seconds, time_control_increment_seconds),
                    time_control_base_seconds,
                    time_control_increment_seconds,
                    g.user["id"],
                    tags.get("Opening") or None,
                    tags.get("ECO") or None,
                    game["moves"] or None,
                    "Imported from PGN",
                    g.user["id"],
                ),
            )
            imported += 1
        db.commit()
        recalculate_group_ratings(db, group["id"])
        flash(tr("Imported {count} PGN games.", count=imported), "success")
        return redirect(url_for("group_pgn", slug=slug))

    matches = db.execute(
        """
        SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
               b.name AS black_name, bp.name AS black_partner_name
        FROM matches m
        JOIN users w ON w.id = m.white_user_id
        LEFT JOIN users wp ON wp.id = m.white_partner_user_id
        JOIN users b ON b.id = m.black_user_id
        LEFT JOIN users bp ON bp.id = m.black_partner_user_id
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.pgn_text IS NOT NULL
        ORDER BY m.played_at DESC, m.id DESC
        LIMIT 20
        """,
        (group["id"],),
    ).fetchall()
    return render_template("groups/pgn.html", group=group, matches=matches, build_pgn=build_pgn)


@routes.route("/groups/<slug>/export/matches.csv")
@login_required
def export_matches(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    rows = get_recent_matches(get_db(), group["id"], limit=5000)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "played_at", "time_control", "game_type", "season", "white", "white_partner", "black", "black_partner", "result", "reported_by", "notes"])
    for row in rows:
        writer.writerow(
            [
                row["id"],
                row["played_at"],
                time_control_label(row) or "",
                row["game_type"],
                row["season_name"] or "",
                row["white_name"],
                row["white_partner_name"] or "",
                row["black_name"],
                row["black_partner_name"] or "",
                row["result"],
                row["reporter_name"],
                row["notes"] or "",
            ]
        )
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={group['slug']}-matches.csv"},
    )


@routes.route("/groups/<slug>/export/leaderboard.csv")
@login_required
def export_leaderboard(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    rows = get_group_leaderboard(get_db(), group["id"])
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["name", "email", "rating", "games", "wins", "draws"])
    for row in rows:
        writer.writerow([row["name"], row["email"], round(row["rating"]), row["games"], row["wins"], row["draws"]])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={group['slug']}-leaderboard.csv"},
    )


@routes.route("/groups/<slug>/export/games.pgn")
@login_required
def export_pgn(slug: str):
    group = group_membership_or_404(slug)
    rows = get_db().execute(
        """
        SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
               b.name AS black_name, bp.name AS black_partner_name
        FROM matches m
        JOIN users w ON w.id = m.white_user_id
        LEFT JOIN users wp ON wp.id = m.white_partner_user_id
        JOIN users b ON b.id = m.black_user_id
        LEFT JOIN users bp ON bp.id = m.black_partner_user_id
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
        ORDER BY m.played_at DESC, m.id DESC
        """,
        (group["id"],),
    ).fetchall()
    bundle = "\n\n".join(build_pgn(row) for row in rows)
    return Response(
        bundle,
        mimetype="application/x-chess-pgn",
        headers={"Content-Disposition": f"attachment; filename={group['slug']}-games.pgn"},
    )
