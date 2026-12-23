from __future__ import annotations

from datetime import datetime

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..definitions import TIME_CONTROL_PRESETS
from ..elo import recalculate_group_ratings
from ..presentation import result_label, tr
from ..routing import Routes
from ..services.achievements import evaluate_group_achievements
from ..services.coffee import sync_match_coffee_debts
from ..services.matches import (
    can_confirm_match,
    can_edit_match,
    complete_challenge_for_match,
    parse_match_form,
    resolve_match_payload_players,
    save_match_record,
    validate_match_payload,
)
from ..services.members import get_group_members, get_match_eligible_group_members
from ..services.stats import get_active_season

routes = Routes()


@routes.route("/groups/<slug>/matches", methods=("GET", "POST"))
@login_required
def group_matches(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    if request.method == "POST":
        payload = parse_match_form(request.form)
        guest_error, invite_statuses = resolve_match_payload_players(db, group, payload, created_by_user_id=g.user["id"])
        if guest_error is not None:
            flash(tr(guest_error), "danger")
            return redirect(url_for("group_matches", slug=slug))
        error = validate_match_payload(db, group["id"], payload)
        if error is None:
            match_id, confirmation_status = save_match_record(db, group, payload, reporter_id=g.user["id"])
            completed_challenge_id = complete_challenge_for_match(db, group["id"], match_id, payload)
            sync_match_coffee_debts(db, group["id"], match_id)
            db.commit()
            recalculate_group_ratings(db, group["id"])
            evaluate_group_achievements(db, group["id"], source_match_id=match_id)
            db.commit()
            flash(tr("Match saved.") + (" " + tr("Ratings were recalculated.") if confirmation_status == "confirmed" else " " + tr("Waiting for confirmation.")), "success")
            if completed_challenge_id:
                flash(tr("Linked challenge completed."), "success")
            if "sent" in invite_statuses:
                flash(tr("Guest invite email sent."), "success")
            elif "logged" in invite_statuses:
                flash(tr("Guest invite email saved to the local outbox."), "success")
            return redirect(url_for("group_matches", slug=slug))

        flash(tr(error), "danger")

    season_filter = request.args.get("season", "").strip()
    player_filter = request.args.get("player", "").strip()
    challenge_prefill = request.args.get("challenge", "").strip()
    query = """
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
        WHERE m.group_id = ? AND m.deleted_at IS NULL
    """
    params = [group["id"]]
    if season_filter.isdigit():
        query += " AND m.season_id = ?"
        params.append(int(season_filter))
    if player_filter.isdigit():
        query += " AND (m.white_user_id = ? OR m.black_user_id = ? OR m.white_partner_user_id = ? OR m.black_partner_user_id = ?)"
        params.extend([int(player_filter), int(player_filter), int(player_filter), int(player_filter)])
    query += " ORDER BY m.played_at DESC, m.id DESC"
    matches = db.execute(query, tuple(params)).fetchall()
    seasons = db.execute(
        "SELECT * FROM seasons WHERE group_id = ? ORDER BY start_date DESC, id DESC",
        (group["id"],),
    ).fetchall()
    active_season = get_active_season(db, group["id"])
    challenges = db.execute(
        """
        SELECT c.*,
               challenger.name AS challenger_name,
               challenger.avatar_color AS challenger_avatar_color,
               challenger.avatar_icon AS challenger_avatar_icon,
               challenged.name AS challenged_name,
               challenged.avatar_color AS challenged_avatar_color,
               challenged.avatar_icon AS challenged_avatar_icon
        FROM challenges c
        JOIN users challenger ON challenger.id = c.challenger_user_id
        JOIN users challenged ON challenged.id = c.challenged_user_id
        WHERE c.group_id = ? AND c.status IN ('open', 'accepted')
        ORDER BY c.created_at DESC
        """,
        (group["id"],),
    ).fetchall()
    selected_challenge = None
    if challenge_prefill.isdigit():
        selected_challenge = db.execute(
            """
            SELECT *
            FROM challenges
            WHERE id = ? AND group_id = ? AND status IN ('open', 'accepted')
            """,
            (int(challenge_prefill), group["id"]),
        ).fetchone()
    members = get_group_members(db, group["id"])
    match_members = get_match_eligible_group_members(db, group["id"])
    return render_template(
        "groups/matches.html",
        group=group,
        matches=matches,
        seasons=seasons,
        challenges=challenges,
        selected_challenge=selected_challenge,
        members=members,
        match_members=match_members,
        active_season=active_season,
        default_played_at=datetime.now().strftime("%Y-%m-%d"),
        time_control_presets=TIME_CONTROL_PRESETS,
        result_label=result_label,
        season_filter=season_filter,
        player_filter=player_filter,
    )


@routes.route("/groups/<slug>/confirmations", methods=("GET", "POST"))
@login_required
def group_confirmations(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    if request.method == "POST":
        match_id = int(request.form["match_id"])
        match_row = db.execute(
            "SELECT * FROM matches WHERE id = ? AND group_id = ? AND deleted_at IS NULL",
            (match_id, group["id"]),
        ).fetchone()
        if match_row and can_confirm_match(group, match_row):
            db.execute(
                """
                UPDATE matches
                SET confirmation_status = 'confirmed', confirmed_by = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (g.user["id"], match_id),
            )
            sync_match_coffee_debts(db, group["id"], match_id)
            db.commit()
            recalculate_group_ratings(db, group["id"])
            evaluate_group_achievements(db, group["id"], source_match_id=match_id)
            db.commit()
            flash(tr("Match confirmed."), "success")
        else:
            flash(tr("Only an opponent or an admin can confirm this match."), "danger")
        return redirect(url_for("group_confirmations", slug=slug))

    pending_matches = db.execute(
        """
        SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
               b.name AS black_name, bp.name AS black_partner_name, r.name AS reporter_name
        FROM matches m
        JOIN users w ON w.id = m.white_user_id
        LEFT JOIN users wp ON wp.id = m.white_partner_user_id
        JOIN users b ON b.id = m.black_user_id
        LEFT JOIN users bp ON bp.id = m.black_partner_user_id
        JOIN users r ON r.id = m.reported_by
        WHERE m.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'pending'
        ORDER BY m.played_at DESC, m.id DESC
        """,
        (group["id"],),
    ).fetchall()
    return render_template(
        "groups/confirmations.html",
        group=group,
        pending_matches=pending_matches,
        result_label=result_label,
        can_confirm_match=can_confirm_match,
    )


@routes.route("/groups/<slug>/matches/<int:match_id>/edit", methods=("GET", "POST"))
@login_required
def edit_match(slug: str, match_id: int):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    match_row = db.execute(
        "SELECT * FROM matches WHERE id = ? AND group_id = ? AND deleted_at IS NULL",
        (match_id, group["id"]),
    ).fetchone()
    if match_row is None:
        flash(tr("Match not found."), "danger")
        return redirect(url_for("group_matches", slug=slug))
    if not can_edit_match(group, match_row):
        flash(tr("You cannot edit this match."), "danger")
        return redirect(url_for("group_matches", slug=slug))

    if request.method == "POST":
        payload = parse_match_form(request.form)
        error = validate_match_payload(db, group["id"], payload, allow_former_employees=True)
        if error == "All selected players must be members of the group." or error == "Each player can only appear once in a match.":
            flash(tr("Choose distinct group members for the match."), "danger")
            return redirect(url_for("edit_match", slug=slug, match_id=match_id))
        if error is not None:
            flash(tr(error), "danger")
            return redirect(url_for("edit_match", slug=slug, match_id=match_id))
        save_match_record(db, group, payload, reporter_id=match_row["reported_by"], match_id=match_id)
        sync_match_coffee_debts(db, group["id"], match_id)
        db.commit()
        recalculate_group_ratings(db, group["id"])
        evaluate_group_achievements(db, group["id"], source_match_id=match_id)
        db.commit()
        flash(tr("Match updated."), "success")
        return redirect(url_for("group_matches", slug=slug))

    seasons = db.execute(
        "SELECT * FROM seasons WHERE group_id = ? ORDER BY start_date DESC, id DESC",
        (group["id"],),
    ).fetchall()
    members = get_group_members(db, group["id"])
    return render_template(
        "groups/edit_match.html",
        group=group,
        match=match_row,
        seasons=seasons,
        members=members,
        time_control_presets=TIME_CONTROL_PRESETS,
    )


@routes.post("/groups/<slug>/matches/<int:match_id>/delete")
@login_required
def delete_match(slug: str, match_id: int):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    match_row = db.execute(
        "SELECT * FROM matches WHERE id = ? AND group_id = ? AND deleted_at IS NULL",
        (match_id, group["id"]),
    ).fetchone()
    if match_row is None:
        flash(tr("Match not found."), "danger")
    elif not can_edit_match(group, match_row):
        flash(tr("You cannot delete this match."), "danger")
    else:
        db.execute("UPDATE matches SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", (match_id,))
        sync_match_coffee_debts(db, group["id"], match_id)
        db.commit()
        recalculate_group_ratings(db, group["id"])
        flash(tr("Match deleted."), "success")

    return redirect(url_for("group_matches", slug=slug))
