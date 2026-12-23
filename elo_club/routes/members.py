from __future__ import annotations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_admin_required, group_membership_or_404, login_required
from ..db import get_db
from ..presentation import tr
from ..routing import Routes
from ..services.achievements import get_trophy_shelf
from ..services.members import get_group_member_profile, get_group_members, get_rivals
from ..services.stats import (
    build_member_series,
    get_color_stats,
    get_group_leaderboard,
    get_ladder_leaderboard,
    get_player_trends,
)
from .groups import new_invite_code

routes = Routes()


@routes.route("/groups/<slug>/members", methods=("GET", "POST"))
@login_required
def group_members(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this club."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "role")
        if action == "leave":
            left = db.execute(
                """
                UPDATE memberships
                SET is_active = 0, team_id = NULL
                WHERE group_id = ? AND user_id = ? AND role != 'owner'
                RETURNING id
                """,
                (group["id"], g.user["id"]),
            ).fetchall()
            db.commit()
            if not left:
                flash(tr("The owner cannot leave the club."), "danger")
                return redirect(url_for("group_members", slug=slug))
            flash(tr("You left {group_name}. The door stays open.", group_name=group["name"]), "success")
            return redirect(url_for("index"))
        member_id = int(request.form["member_id"])
        if action == "remove":
            if group["membership_role"] != "owner":
                flash(tr("Only club owners can remove members."), "danger")
                return redirect(url_for("group_members", slug=slug))
            db.execute(
                """
                UPDATE memberships
                SET is_active = 0, team_id = NULL
                WHERE group_id = ? AND user_id = ? AND role != 'owner'
                """,
                (group["id"], member_id),
            )
            db.execute("UPDATE groups_workspace SET invite_code = ? WHERE id = ?", (new_invite_code(), group["id"]))
            db.commit()
            flash(tr("Member removed. The club has a new invite link, so the old one stopped working."), "success")
            return redirect(url_for("group_members", slug=slug))

        if action in {"retire", "unretire"}:
            try:
                group_admin_required(group)
            except PermissionError:
                flash(tr("Only admins can retire players."), "danger")
                return redirect(url_for("group_members", slug=slug))
            changed = db.execute(
                """
                UPDATE memberships
                SET is_retired = ?
                WHERE group_id = ? AND user_id = ? AND user_id != ? AND is_active = 1 AND role != 'owner'
                RETURNING id
                """,
                (int(action == "retire"), group["id"], member_id, g.user["id"]),
            ).fetchall()
            db.commit()
            if not changed:
                flash(tr("That player cannot be retired."), "danger")
            elif action == "retire":
                flash(tr("Retired. The history stays, the trash talk too."), "success")
            else:
                flash(tr("Back from retirement. The comeback is on."), "success")
            return redirect(url_for("group_members", slug=slug))

        try:
            group_admin_required(group)
        except PermissionError:
            flash(tr("Only admins can update member roles."), "danger")
            return redirect(url_for("group_members", slug=slug))

        role = request.form["role"]
        if role in {"member", "admin"}:
            db.execute(
                "UPDATE memberships SET role = ? WHERE group_id = ? AND user_id = ? AND role != 'owner'",
                (role, group["id"], member_id),
            )
            db.commit()
            flash(tr("Member role updated."), "success")
        return redirect(url_for("group_members", slug=slug))

    members = get_group_members(db, group["id"])
    leaderboard = get_group_leaderboard(db, group["id"])
    stats_by_user = {row["id"]: row for row in leaderboard}
    return render_template(
        "groups/members.html",
        group=group,
        members=members,
        stats_by_user=stats_by_user,
    )


@routes.get("/groups/<slug>/members/<int:user_id>")
@login_required
def group_member_profile(slug: str, user_id: int):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this club."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    profile = get_group_member_profile(db, group["id"], user_id)
    if profile is None:
        flash(tr("Member not found in this club."), "danger")
        return redirect(url_for("group_members", slug=slug))

    leaderboard = get_group_leaderboard(db, group["id"])
    stats_by_user = {row["id"]: row for row in leaderboard}
    braccio_stats_by_user = {row["id"]: row for row in get_ladder_leaderboard(db, group["id"], "braccio_mente")}
    profile_series = build_member_series(db, group["id"], user_id)
    color_row = next((row for row in get_color_stats(db, group["id"]) if row["id"] == user_id), None)
    trend = next((row for row in get_player_trends(db, group["id"]) if row["user_id"] == user_id), None)
    ladder = [row["id"] for row in leaderboard if not row["is_retired"]]
    rank = ladder.index(user_id) + 1 if user_id in ladder else None
    return render_template(
        "groups/member_profile.html",
        group=group,
        profile=profile,
        stats=stats_by_user.get(user_id),
        braccio_stats=braccio_stats_by_user.get(user_id),
        profile_series=profile_series,
        color_row=color_row,
        trend=trend,
        rank=rank,
        member_count=len(ladder),
        shelf=get_trophy_shelf(db, user_id, group["id"], show_locked=user_id == g.user["id"]),
        rivals=get_rivals(db, group["id"], user_id),
    )
