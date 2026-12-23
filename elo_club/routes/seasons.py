from __future__ import annotations

from flask import flash, redirect, render_template, request, url_for

from ..access import group_admin_required, group_membership_or_404, login_required
from ..db import get_db
from ..elo import recalculate_group_ratings
from ..presentation import tr
from ..routing import Routes
from ..services.achievements import evaluate_group_achievements
from ..services.matches import is_iso_date

routes = Routes()


@routes.route("/groups/<slug>/seasons", methods=("GET", "POST"))
@login_required
def group_seasons(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    if request.method == "POST":
        try:
            group_admin_required(group)
        except PermissionError:
            flash(tr("Only admins can manage seasons."), "danger")
            return redirect(url_for("group_seasons", slug=slug))

        action = request.form["action"]
        if action == "create":
            name = request.form["name"].strip()
            start_date = request.form["start_date"]
            end_date = request.form.get("end_date", "").strip() or None
            reset_ratings = 1 if request.form.get("reset_ratings") else 0
            if name and is_iso_date(start_date) and (end_date is None or is_iso_date(end_date)):
                db.execute("UPDATE seasons SET is_active = 0 WHERE group_id = ?", (group["id"],))
                db.execute(
                    """
                    INSERT INTO seasons (group_id, name, start_date, end_date, is_active, reset_ratings)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (group["id"], name, start_date, end_date, reset_ratings),
                )
                db.commit()
                recalculate_group_ratings(db, group["id"])
                evaluate_group_achievements(db, group["id"])
                db.commit()
                flash(tr("Season created and activated."), "success")
        elif action == "activate":
            season_id = int(request.form["season_id"])
            if db.execute("SELECT 1 FROM seasons WHERE id = ? AND group_id = ?", (season_id, group["id"])).fetchone() is None:
                raise PermissionError
            db.execute("UPDATE seasons SET is_active = (id = ?) WHERE group_id = ?", (season_id, group["id"]))
            db.commit()
            evaluate_group_achievements(db, group["id"])
            db.commit()
            flash(tr("Active season changed."), "success")

        return redirect(url_for("group_seasons", slug=slug))

    seasons = db.execute(
        "SELECT * FROM seasons WHERE group_id = ? ORDER BY start_date DESC, id DESC",
        (group["id"],),
    ).fetchall()
    coffee_leaders = {
        row["season_id"]: row
        for row in db.execute(
            """
            WITH ranked_credits AS (
                SELECT
                    m.season_id,
                    u.name AS player_name,
                    SUM(c.amount) AS credited_coffees,
                    ROW_NUMBER() OVER (
                        PARTITION BY m.season_id
                        ORDER BY SUM(c.amount) DESC, lower(u.name)
                    ) AS rn
                FROM coffee_ledger c
                JOIN matches m ON m.id = c.source_match_id
                JOIN users u ON u.id = c.creditor_user_id
                WHERE m.group_id = ? AND m.season_id IS NOT NULL
                GROUP BY m.season_id, u.id, u.name
            )
            SELECT season_id, player_name, credited_coffees
            FROM ranked_credits
            WHERE rn = 1
            """,
            (group["id"],),
        ).fetchall()
    }
    seasons_view = []
    for season in seasons:
        item = dict(season)
        item["coffee_leader"] = coffee_leaders.get(season["id"])
        seasons_view.append(item)
    return render_template("groups/seasons.html", group=group, seasons=seasons_view)
