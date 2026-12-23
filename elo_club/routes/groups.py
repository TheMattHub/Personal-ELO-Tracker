from __future__ import annotations

import secrets
from datetime import datetime

from flask import flash, g, redirect, render_template, request, session, url_for

from ..access import (
    group_admin_required,
    group_membership_or_404,
    login_required,
    user_can_manage_app_data,
)
from ..db import get_db
from ..elo import recalculate_group_ratings
from ..invites import invite_urls_for_group
from ..presentation import result_label, tr
from ..routing import Routes
from ..services.members import get_group_members, get_signup_notifications
from ..services.stats import (
    get_achievements,
    get_active_season,
    get_activity_nudges,
    get_belt_history,
    get_group_leaderboard,
    get_group_records,
    get_hall_of_fame,
    get_ladder_leaderboard,
    get_match_suggestions,
    get_player_trends,
    get_rating_sparklines,
    get_recent_matches,
    get_team_standings,
    get_weekly_missions,
)

routes = Routes()


@routes.route("/")
def index():
    if g.user is None:
        return render_template("home.html")
    db = get_db()
    groups = db.execute(
        """
        SELECT g.*, m.role
        FROM memberships m
        JOIN groups_workspace g ON g.id = m.group_id
        WHERE m.user_id = ? AND m.is_active = 1
        ORDER BY lower(g.name)
        """,
        (g.user["id"],),
    ).fetchall()
    signup_notifications = get_signup_notifications(db, g.user["id"])
    can_manage_app_data = user_can_manage_app_data(g.user["id"])
    return render_template(
        "dashboard_home.html",
        groups=groups,
        signup_notifications=signup_notifications,
        can_manage_app_data=can_manage_app_data,
    )


@routes.route("/groups/create", methods=("GET", "POST"))
@login_required
def create_group():
    if request.method == "POST":
        name = request.form["name"].strip()
        slug = request.form["slug"].strip().lower()
        description = request.form["description"].strip()
        company_domain = request.form["company_domain"].strip().lower()
        starting_rating = int(request.form.get("starting_rating", 1200))
        default_k_factor = int(request.form.get("default_k_factor", 24))
        invite_code = secrets.token_hex(4)
        db = get_db()
        error = None

        if not name:
            error = "Group name is required."
        elif not slug or not slug.replace("-", "").isalnum():
            error = "Slug can contain letters, numbers, and hyphens."
        elif db.execute("SELECT id FROM groups_workspace WHERE slug = ?", (slug,)).fetchone():
            error = "Slug is already in use."
        elif starting_rating < 100 or default_k_factor < 4:
            error = "Starting rating and K-factor should be sensible values."

        if error is None:
            group_id = db.insert_and_get_id(
                """
                INSERT INTO groups_workspace
                (name, slug, description, company_domain, invite_code, starting_rating, default_k_factor, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    slug,
                    description,
                    company_domain or None,
                    invite_code,
                    starting_rating,
                    default_k_factor,
                    g.user["id"],
                ),
            )
            db.execute(
                "INSERT INTO memberships (group_id, user_id, role) VALUES (?, ?, 'owner')",
                (group_id, g.user["id"]),
            )
            db.execute(
                """
                INSERT INTO seasons (group_id, name, start_date, is_active, reset_ratings)
                VALUES (?, ?, ?, 1, 0)
                """,
                (group_id, "Launch Season", datetime.now().strftime("%Y-%m-%d")),
            )
            db.commit()
            flash(tr("Group created. Share the invite code with your colleagues."), "success")
            return redirect(url_for("group_dashboard", slug=slug))

        flash(error, "danger")

    return render_template("groups/create.html")


@routes.route("/groups/join", methods=("GET", "POST"))
@login_required
def join_group():
    prefilled_slug = request.args.get("slug", "").strip().lower()
    prefilled_code = request.args.get("invite_code", "").strip()
    if prefilled_slug and prefilled_code:
        session["pending_invite"] = {"slug": prefilled_slug, "invite_code": prefilled_code}
    if request.method == "POST":
        slug = request.form["slug"].strip().lower()
        invite_code = request.form["invite_code"].strip()
        db = get_db()
        group = db.execute(
            "SELECT * FROM groups_workspace WHERE slug = ? AND invite_code = ?",
            (slug, invite_code),
        ).fetchone()
        error = None

        if group is None:
            error = "Group or invite code not found."
        elif group["company_domain"] and not g.user["email"].endswith(f"@{group['company_domain']}"):
            error = f"Only @{group['company_domain']} accounts can join this group."
        elif db.execute(
            "SELECT id FROM memberships WHERE group_id = ? AND user_id = ?",
            (group["id"], g.user["id"]),
        ).fetchone():
            error = "You are already in this group."

        if error is None:
            db.execute(
                "INSERT INTO memberships (group_id, user_id, role) VALUES (?, ?, 'member')",
                (group["id"], g.user["id"]),
            )
            db.commit()
            session.pop("pending_invite", None)
            flash(tr("You joined the group."), "success")
            return redirect(url_for("group_dashboard", slug=group["slug"]))

        flash(error, "danger")

    return render_template(
        "groups/join.html",
        prefilled_slug=prefilled_slug,
        prefilled_code=prefilled_code,
        pending_invite=session.get("pending_invite"),
    )


@routes.route("/invite/<slug>/<invite_code>")
def invite_link(slug: str, invite_code: str):
    session["pending_invite"] = {"slug": slug, "invite_code": invite_code}
    group = get_db().execute(
        "SELECT id, name, slug, invite_code, description FROM groups_workspace WHERE slug = ? AND invite_code = ?",
        (slug, invite_code),
    ).fetchone()
    if g.user is None:
        return render_template("invite_landing.html", group=group, invite_slug=slug, invite_code=invite_code)
    if group and get_db().execute(
        "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1",
        (group["id"], g.user["id"]),
    ).fetchone():
        flash(tr("You are already in this group."), "success")
        return redirect(url_for("group_dashboard", slug=slug))
    return redirect(url_for("join_group", slug=slug, invite_code=invite_code))


@routes.route("/groups/<slug>")
@login_required
def group_dashboard(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    leaderboard = get_group_leaderboard(db, group["id"])
    braccio_leaderboard = get_ladder_leaderboard(db, group["id"], ladder_type="braccio_mente")
    recent_matches = get_recent_matches(db, group["id"])
    members = get_group_members(db, group["id"])
    active_season = get_active_season(db, group["id"])
    suggestions = get_match_suggestions(db, group["id"], user_id=g.user["id"])
    hall_of_fame = get_hall_of_fame(db, group["id"])
    belt = get_belt_history(db, group["id"])
    trends = get_player_trends(db, group["id"])
    records = get_group_records(db, group["id"])
    nudges = get_activity_nudges(db, group["id"])
    achievements = get_achievements(db, group["id"])
    missions = get_weekly_missions(db, group["id"], g.user["id"])
    team_standings = get_team_standings(db, group["id"])
    open_challenges = db.execute(
        """
        SELECT c.*, challenger.name AS challenger_name, challenged.name AS challenged_name
        FROM challenges c
        JOIN users challenger ON challenger.id = c.challenger_user_id
        JOIN users challenged ON challenged.id = c.challenged_user_id
        WHERE c.group_id = ? AND c.status IN ('open', 'accepted')
        ORDER BY c.created_at DESC
        LIMIT 6
        """,
        (group["id"],),
    ).fetchall()
    coffee_balance = db.execute(
        """
        SELECT
            SUM(CASE WHEN creditor_user_id = ? AND is_settled = 0 THEN amount ELSE 0 END) AS owed_to_me,
            SUM(CASE WHEN debtor_user_id = ? AND is_settled = 0 THEN amount ELSE 0 END) AS i_owe
        FROM coffee_ledger
        WHERE group_id = ?
        """,
        (g.user["id"], g.user["id"], group["id"]),
    ).fetchone()
    stats = db.execute(
        """
        SELECT
            COUNT(*) AS total_matches,
            SUM(CASE WHEN game_type = 'standard' THEN 1 ELSE 0 END) AS standard_matches,
            SUM(CASE WHEN game_type = 'one_arm_one_brain' THEN 1 ELSE 0 END) AS braccio_matches,
            SUM(CASE WHEN result = 'draw' THEN 1 ELSE 0 END) AS draws
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        """,
        (group["id"],),
    ).fetchone()
    sparklines = get_rating_sparklines(db, group["id"], "standard")
    braccio_sparklines = get_rating_sparklines(db, group["id"], "braccio_mente")
    pending_count = db.execute(
        "SELECT COUNT(*) AS total FROM matches WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'pending'",
        (group["id"],),
    ).fetchone()["total"]

    return render_template(
        "groups/dashboard.html",
        group=group,
        leaderboard=leaderboard,
        braccio_leaderboard=braccio_leaderboard,
        sparklines=sparklines,
        braccio_sparklines=braccio_sparklines,
        pending_count=pending_count,
        recent_matches=recent_matches,
        members=members,
        active_season=active_season,
        suggestions=suggestions,
        hall_of_fame=hall_of_fame,
        belt=belt,
        trends=trends,
        records=records,
        nudges=nudges,
        achievements=achievements,
        missions=missions,
        team_standings=team_standings,
        open_challenges=open_challenges,
        coffee_balance=coffee_balance,
        stats=stats,
        result_label=result_label,
    )


@routes.route("/groups/<slug>/settings", methods=("GET", "POST"))
@login_required
def group_settings(slug: str):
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
            flash(tr("Only admins can update settings."), "danger")
            return redirect(url_for("group_settings", slug=slug))

        db.execute(
            """
            UPDATE groups_workspace
            SET description = ?, company_domain = ?, starting_rating = ?, default_k_factor = ?
            WHERE id = ?
            """,
            (
                request.form["description"].strip(),
                request.form["company_domain"].strip().lower() or None,
                int(request.form["starting_rating"]),
                int(request.form["default_k_factor"]),
                group["id"],
            ),
        )
        if request.form.get("rotate_invite_code"):
            db.execute(
                "UPDATE groups_workspace SET invite_code = ? WHERE id = ?",
                (secrets.token_hex(4), group["id"]),
            )
        db.commit()
        recalculate_group_ratings(db, group["id"])
        flash(tr("Settings updated."), "success")
        return redirect(url_for("group_settings", slug=slug))

    refreshed_group = db.execute("SELECT * FROM groups_workspace WHERE id = ?", (group["id"],)).fetchone()
    return render_template(
        "groups/settings.html",
        group=refreshed_group,
        role=group["membership_role"],
        invite_urls=invite_urls_for_group(refreshed_group),
    )
