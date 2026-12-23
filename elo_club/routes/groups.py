from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime

from flask import flash, g, redirect, render_template, request, session, url_for

from ..access import (
    group_admin_required,
    group_membership_or_404,
    login_required,
)
from ..db import get_db
from ..elo import recalculate_group_ratings
from ..invites import (
    add_member,
    find_invited_group,
    invite_details,
    join_error,
    lan_access_urls,
)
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


def new_invite_code() -> str:
    return secrets.token_urlsafe(9)


def rating_settings_error(starting_rating: int, k_factor: int) -> str | None:
    if not 100 <= starting_rating <= 4000 or not 4 <= k_factor <= 100:
        return "Use a starting rating from 100 to 4000 and a K-factor from 4 to 100."
    return None


RESERVED_SLUGS = {"create", "join"}


def free_group_slug(db, name: str) -> str:
    """Turn "Café Élan Chess" into "cafe-elan-chess", with a number if that is taken."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain)[:40].strip("-") or "club"
    slug, number = base, 1
    while slug in RESERVED_SLUGS or db.execute("SELECT 1 FROM groups_workspace WHERE slug = ?", (slug,)).fetchone():
        number += 1
        slug = f"{base}-{number}"
    return slug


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
    signup_notifications = get_signup_notifications(db, g.user["id"]) if g.user["is_site_admin"] else []
    return render_template(
        "dashboard_home.html",
        groups=groups,
        signup_notifications=signup_notifications,
    )


@routes.route("/groups/create", methods=("GET", "POST"))
@login_required
def create_group():
    if request.method == "POST":
        name = request.form["name"].strip()
        slug = request.form.get("slug", "").strip().lower() or free_group_slug(get_db(), name)
        description = request.form.get("description", "").strip()
        company_domain = request.form.get("company_domain", "").strip().lower()
        starting_rating = int(request.form.get("starting_rating", 1200))
        default_k_factor = int(request.form.get("default_k_factor", 24))
        invite_code = new_invite_code()
        db = get_db()
        error = None

        if not name:
            error = "Group name is required."
        elif not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug) or slug in RESERVED_SLUGS:
            error = "Slug can contain letters, numbers, and hyphens."
        elif db.execute("SELECT id FROM groups_workspace WHERE slug = ?", (slug,)).fetchone():
            error = "Slug is already in use."
        elif rating_settings_error(starting_rating, default_k_factor):
            error = rating_settings_error(starting_rating, default_k_factor)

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
                (group_id, tr("Launch Season"), datetime.now().strftime("%Y-%m-%d")),
            )
            db.commit()
            flash(tr("Group created. Share the invite link to fill the board."), "success")
            return redirect(url_for("group_dashboard", slug=slug))

        flash(tr(error), "danger")

    return render_template("groups/create.html", values=request.form)


@routes.route("/groups/join", methods=("GET", "POST"))
@login_required
def join_group():
    db = get_db()
    pending = session.get("pending_invite") or {}
    slug = request.values.get("slug", pending.get("slug", "")).strip().lower()
    invite_code = request.values.get("invite_code", pending.get("invite_code", "")).strip()
    group = find_invited_group(db, slug, invite_code) if slug and invite_code else None
    if request.method == "POST":
        error = tr("Group or invite code not found.") if group is None else join_error(db, group, g.user)
        if error is None:
            add_member(db, group["id"], g.user["id"])
            db.commit()
            session.pop("pending_invite", None)
            flash(tr("You joined the group."), "success")
            return redirect(url_for("group_dashboard", slug=group["slug"]))
        flash(error, "danger")

    return render_template("groups/join.html", slug=slug, invite_code=invite_code, invited_group=group)


@routes.route("/invite/<slug>/<invite_code>")
def invite_link(slug: str, invite_code: str):
    db = get_db()
    group = find_invited_group(db, slug, invite_code)
    if group is None:
        return render_template("invite_landing.html", group=None), 404
    if g.user is None:
        session["pending_invite"] = {"slug": slug, "invite_code": invite_code}
        return render_template("invite_landing.html", group=group)
    if db.execute(
        "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1",
        (group["id"], g.user["id"]),
    ).fetchone():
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

        starting_rating = int(request.form["starting_rating"])
        default_k_factor = int(request.form["default_k_factor"])
        if rating_settings_error(starting_rating, default_k_factor):
            flash(tr(rating_settings_error(starting_rating, default_k_factor)), "danger")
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
                starting_rating,
                default_k_factor,
                group["id"],
            ),
        )
        if request.form.get("rotate_invite_code"):
            db.execute(
                "UPDATE groups_workspace SET invite_code = ? WHERE id = ?",
                (new_invite_code(), group["id"]),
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
        invite=invite_details(refreshed_group),
    )


@routes.route("/invite-friends")
@login_required
def invite_friends():
    """One page to share every group the person belongs to."""
    groups = get_db().execute(
        """
        SELECT g.*
        FROM groups_workspace g
        JOIN memberships m ON m.group_id = g.id
        WHERE m.user_id = ? AND m.is_active = 1
        ORDER BY lower(g.name)
        """,
        (g.user["id"],),
    ).fetchall()
    return render_template(
        "invite_friends.html",
        invites=[{"group": group, **invite_details(group)} for group in groups],
        lan_urls=lan_access_urls(),
    )


@routes.route("/system/network")
@login_required
def system_network():
    return redirect(url_for("invite_friends"))
