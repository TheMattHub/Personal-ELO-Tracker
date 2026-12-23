from __future__ import annotations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..presentation import tr
from ..routing import Routes
from ..security import is_group_admin
from ..services.members import get_group_members
from ..services.stats import get_team_standings
from .account import COLOR_PATTERN

routes = Routes()


@routes.route("/groups/<slug>/teams", methods=("GET", "POST"))
@login_required
def group_teams(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_group_members(db, group["id"])
    if request.method == "POST":
        action = request.form["action"]
        if not is_group_admin(group) and not (action == "assign" and int(request.form["member_id"]) == g.user["id"]):
            flash(tr("Only admins can manage teams. You can pick your own team."), "danger")
            return redirect(url_for("group_teams", slug=slug))
        if action == "create":
            color = request.form["color"].strip()
            db.execute(
                "INSERT INTO teams (group_id, name, color) VALUES (?, ?, ?)",
                (group["id"], request.form["name"].strip()[:60], color if COLOR_PATTERN.fullmatch(color) else "#247ba0"),
            )
            db.commit()
            flash(tr("Team created."), "success")
        elif action == "assign":
            team_id = int(request.form["team_id"]) if request.form.get("team_id") else None
            if team_id is not None and db.execute(
                "SELECT 1 FROM teams WHERE id = ? AND group_id = ?", (team_id, group["id"])
            ).fetchone() is None:
                raise PermissionError
            db.execute(
                "UPDATE memberships SET team_id = ? WHERE group_id = ? AND user_id = ?",
                (
                    team_id,
                    group["id"],
                    int(request.form["member_id"]),
                ),
            )
            db.commit()
            flash(tr("Team assignment updated."), "success")
        return redirect(url_for("group_teams", slug=slug))

    teams = db.execute("SELECT * FROM teams WHERE group_id = ? ORDER BY lower(name)", (group["id"],)).fetchall()
    assignments = db.execute(
        """
        SELECT m.user_id, m.team_id, t.name AS team_name, t.color
        FROM memberships m
        LEFT JOIN teams t ON t.id = m.team_id
        WHERE m.group_id = ? AND m.is_active = 1
        """,
        (group["id"],),
    ).fetchall()
    assignment_map = {row["user_id"]: row for row in assignments}
    standings = get_team_standings(db, group["id"])
    return render_template(
        "groups/teams.html",
        group=group,
        teams=teams,
        members=members,
        assignment_map=assignment_map,
        standings=standings,
    )
