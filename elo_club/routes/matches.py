from __future__ import annotations

from datetime import datetime

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..definitions import TIME_CONTROL_PRESETS
from ..elo import recalculate_group_ratings
from ..presentation import result_label, tr
from ..routing import Routes
from ..security import safe_next_url
from ..services.coffee import sync_match_coffee_debts
from ..services.matches import (
    apply_saved_match,
    can_confirm_match,
    can_edit_match,
    complete_challenge_for_match,
    get_known_openings,
    match_form_values,
    match_pickers,
    new_match_values,
    parse_match_form,
    resolve_match_payload_players,
    save_match_record,
    saved_match_summary,
    tournament_of_match,
    validate_match_payload,
)
from ..services.members import get_group_members, get_match_eligible_group_members
from ..services.stats import get_active_season

routes = Routes()


HISTORY_PAGE = 25

MATCH_SELECT = """
    SELECT m.*, w.name AS white_name, wp.name AS white_partner_name,
           b.name AS black_name, bp.name AS black_partner_name,
           r.name AS reporter_name, s.name AS season_name, t.name AS tournament_name
    FROM matches m
    JOIN users w ON w.id = m.white_user_id
    LEFT JOIN users wp ON wp.id = m.white_partner_user_id
    JOIN users b ON b.id = m.black_user_id
    LEFT JOIN users bp ON bp.id = m.black_partner_user_id
    JOIN users r ON r.id = m.reported_by
    LEFT JOIN seasons s ON s.id = m.season_id
    LEFT JOIN tournament_games tg ON tg.match_id = m.id
    LEFT JOIN tournaments t ON t.id = tg.tournament_id
    WHERE m.group_id = ? AND m.deleted_at IS NULL
"""


def log_match(db, group) -> tuple[str | None, int | None]:
    """Save the submitted game. Returns an error or the new match id."""
    payload = parse_match_form(request.form)
    error, invite_statuses = resolve_match_payload_players(db, group, payload, created_by_user_id=g.user["id"])
    error = error or validate_match_payload(db, group["id"], payload)
    if error:
        return error, None
    match_id, _ = save_match_record(db, group, payload, reporter_id=g.user["id"])
    completed_challenge_id = complete_challenge_for_match(db, group["id"], match_id, payload)
    apply_saved_match(db, group["id"], match_id)
    if completed_challenge_id:
        flash(tr("Linked challenge completed."), "success")
    if "sent" in invite_statuses:
        flash(tr("Guest invite email sent."), "success")
    elif "logged" in invite_statuses:
        flash(tr("Guest invite email saved to the local outbox."), "success")
    return None, match_id


@routes.route("/groups/<slug>/matches", methods=("GET", "POST"))
@login_required
def group_matches(slug: str):
    try:
        group = group_membership_or_404(slug)
    except PermissionError:
        flash(tr("You do not have access to this group."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    submitted = None
    if request.method == "POST":
        error, match_id = log_match(db, group)
        if error is None:
            return redirect(url_for("group_matches", slug=slug, saved=match_id))
        flash(tr(error), "danger")
        submitted = request.form.to_dict()

    def find_match(match_id: int | None):
        if match_id is None:
            return None
        return db.execute(MATCH_SELECT + " AND m.id = ?", (group["id"], match_id)).fetchone()

    season_filter = request.args.get("season", type=int)
    player_filter = request.args.get("player", type=int)
    conditions, params = "", [group["id"]]
    if season_filter:
        conditions += " AND m.season_id = ?"
        params.append(season_filter)
    if player_filter:
        conditions += " AND ? IN (m.white_user_id, m.black_user_id, m.white_partner_user_id, m.black_partner_user_id)"
        params.append(player_filter)
    shown = min(max(request.args.get("show", HISTORY_PAGE, type=int), 1), 5000)
    matches = db.execute(
        MATCH_SELECT + conditions + " ORDER BY m.played_at DESC, m.id DESC LIMIT ?", (*params, shown + 1)
    ).fetchall()

    active_season = get_active_season(db, group["id"])
    match_members = get_match_eligible_group_members(db, group["id"])
    pickers = match_pickers(db, group, match_members, g.user["id"], active_season)
    challenge = None
    if request.args.get("challenge", type=int):
        challenge = db.execute(
            "SELECT * FROM challenges WHERE id = ? AND group_id = ? AND status IN ('open', 'accepted')",
            (request.args.get("challenge", type=int), group["id"]),
        ).fetchone()
    rematch = find_match(request.args.get("rematch", type=int))
    opponent_id = request.args.get("opponent", type=int)
    if challenge and g.user["id"] in (challenge["challenger_user_id"], challenge["challenged_user_id"]):
        opponent_id = challenge["challenger_user_id"] + challenge["challenged_user_id"] - g.user["id"]
    values = submitted or new_match_values(
        pickers,
        g.user["id"],
        today=datetime.now().strftime("%Y-%m-%d"),
        season_id=active_season["id"] if active_season else None,
        opponent_id=opponent_id,
        rematch_of=rematch,
    )
    if challenge and not submitted and opponent_id is None:
        values["white_user_id"] = str(challenge["challenger_user_id"])
        values["black_user_id"] = str(challenge["challenged_user_id"])
    saved = find_match(request.args.get("saved", type=int))
    to_confirm = [
        row
        for row in db.execute(
            MATCH_SELECT + " AND m.confirmation_status = 'pending' ORDER BY m.played_at DESC, m.id DESC", (group["id"],)
        ).fetchall()
        if can_confirm_match(group, row)
    ]
    return render_template(
        "groups/matches.html",
        group=group,
        values=values,
        submitted=submitted,
        pickers=pickers,
        field_members=match_members,
        selected_challenge=challenge,
        openings=get_known_openings(db, group["id"]),
        active_season=active_season,
        time_control_presets=TIME_CONTROL_PRESETS,
        saved=saved_match_summary(db, saved) if saved else None,
        to_confirm=to_confirm,
        matches=matches[:shown],
        next_page=shown + 4 * HISTORY_PAGE if len(matches) > shown else None,
        seasons=get_group_seasons(db, group["id"]),
        members=get_group_members(db, group["id"]),
        season_filter=season_filter,
        player_filter=player_filter,
        can_edit=lambda row: can_edit_match(group, row),
    )


def get_group_seasons(db, group_id: int):
    return db.execute(
        "SELECT * FROM seasons WHERE group_id = ? ORDER BY start_date DESC, id DESC", (group_id,)
    ).fetchall()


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
            apply_saved_match(db, group["id"], match_id)
            flash(tr("Match confirmed."), "success")
        else:
            flash(tr("Only an opponent or an admin can confirm this match."), "danger")
        return redirect(safe_next_url(request.form.get("next_url", ""), url_for("group_confirmations", slug=slug)))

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

    tournament = tournament_of_match(db, match_id)
    if request.method == "POST":
        payload = parse_match_form(request.form)
        error = validate_match_payload(db, group["id"], payload, allow_former_employees=True)
        fixed = ("game_type", "white_user_id", "black_user_id", "result")
        if error is None and tournament and any(payload[field] != match_row[field] for field in fixed):
            error = "This game belongs to a tournament. Change its result on the tournament page."
        if error is not None:
            flash(tr(error), "danger")
            return render_edit_form(db, group, match_row, request.form.to_dict())
        save_match_record(db, group, payload, reporter_id=match_row["reported_by"], match_id=match_id)
        apply_saved_match(db, group["id"], match_id)
        flash(tr("Match updated."), "success")
        return redirect(url_for("group_matches", slug=slug))

    return render_edit_form(db, group, match_row, match_form_values(match_row))


def render_edit_form(db, group, match_row, values: dict):
    members = get_group_members(db, group["id"])
    return render_template(
        "groups/edit_match.html",
        group=group,
        match=match_row,
        values=values,
        pickers=match_pickers(db, group, members, g.user["id"], None),
        field_members=members,
        seasons=get_group_seasons(db, group["id"]),
        openings=get_known_openings(db, group["id"]),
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
    elif tournament_of_match(db, match_id):
        flash(tr("This game belongs to a tournament. Change its result on the tournament page."), "danger")
    else:
        db.execute("UPDATE matches SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", (match_id,))
        sync_match_coffee_debts(db, group["id"], match_id)
        db.commit()
        recalculate_group_ratings(db, group["id"])
        flash(tr("Match deleted."), "success")

    return redirect(url_for("group_matches", slug=slug))
