from __future__ import annotations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_admin_required, group_membership_or_404, login_required
from ..db import get_db
from ..definitions import FORMER_EMPLOYEE_AVATAR_ICON, FORMER_EMPLOYEE_TITLE
from ..presentation import tr
from ..routing import Routes
from ..services.achievements import (
    get_unlocked_achievements_for_user,
    get_unlocked_reward_choices,
)
from ..services.members import get_group_member_profile, get_group_members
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
        flash("You do not have access to this group.", "danger")
        return redirect(url_for("index"))

    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "role")
        member_id = int(request.form["member_id"])
        if action == "remove":
            if group["membership_role"] != "owner":
                flash(tr("Only group owners can remove members."), "danger")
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
            flash(tr("Member removed. The group has a new invite link, so the old one stopped working."), "success")
            return redirect(url_for("group_members", slug=slug))

        if action == "mark_former_employee":
            try:
                group_admin_required(group)
            except PermissionError:
                flash(tr("Only admins can update member accounts."), "danger")
                return redirect(url_for("group_members", slug=slug))
            if member_id == g.user["id"]:
                flash(tr("You cannot mark your own account as former employee."), "danger")
                return redirect(url_for("group_members", slug=slug))
            target_member = db.execute(
                """
                SELECT u.id, m.role
                FROM memberships m
                JOIN users u ON u.id = m.user_id
                WHERE m.group_id = ? AND m.user_id = ? AND m.is_active = 1
                """,
                (group["id"], member_id),
            ).fetchone()
            if target_member is None:
                flash(tr("Member not found in this group."), "danger")
                return redirect(url_for("group_members", slug=slug))
            if target_member["role"] == "owner":
                flash(tr("Owners cannot be marked as former employees from this page."), "danger")
                return redirect(url_for("group_members", slug=slug))
            db.execute(
                """
                UPDATE users
                SET is_former_employee = 1,
                    selected_title = ?,
                    avatar_icon = ?,
                    avatar_color = '#5e6973',
                    tagline = COALESCE(NULLIF(tagline, ''), ?)
                WHERE id = ?
                """,
                (FORMER_EMPLOYEE_TITLE, FORMER_EMPLOYEE_AVATAR_ICON, FORMER_EMPLOYEE_TITLE, member_id),
            )
            db.commit()
            flash(tr("Member marked as former employee."), "success")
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
        flash("You do not have access to this group.", "danger")
        return redirect(url_for("index"))

    db = get_db()
    profile = get_group_member_profile(db, group["id"], user_id)
    if profile is None:
        flash(tr("Member not found in this group."), "danger")
        return redirect(url_for("group_members", slug=slug))

    leaderboard = get_group_leaderboard(db, group["id"])
    stats_by_user = {row["id"]: row for row in leaderboard}
    braccio_stats_by_user = {row["id"]: row for row in get_ladder_leaderboard(db, group["id"], "braccio_mente")}
    unlocked_achievements = get_unlocked_achievements_for_user(db, user_id, group["id"])
    unlocked_titles, unlocked_reward_icons = get_unlocked_reward_choices(db, user_id, group["id"])
    profile_series = build_member_series(db, group["id"], user_id)
    color_row = next((row for row in get_color_stats(db, group["id"]) if row["id"] == user_id), None)
    trend = next((row for row in get_player_trends(db, group["id"]) if row["user_id"] == user_id), None)
    rank = next((index for index, row in enumerate(leaderboard, start=1) if row["id"] == user_id), None)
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
        member_count=len(leaderboard),
        unlocked_achievements=unlocked_achievements,
        unlocked_titles=unlocked_titles,
        unlocked_reward_icons=unlocked_reward_icons,
    )
