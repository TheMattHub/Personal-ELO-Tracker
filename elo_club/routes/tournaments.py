from __future__ import annotations

from datetime import datetime

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..presentation import tr
from ..routing import Routes
from ..security import is_group_admin
from ..services.matches import is_iso_date
from ..services.members import get_match_eligible_group_members
from ..services.stats import get_group_leaderboard
from ..services.tournaments import (
    FORMATS,
    create_first_games,
    get_games,
    get_standings,
    pair_next_round,
    rate_game,
    tournament_winner,
)

routes = Routes()


@routes.route("/groups/<slug>/tournaments", methods=("GET", "POST"))
@login_required
def group_tournaments(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_match_eligible_group_members(db, group["id"])

    if request.method == "POST":
        actions = {
            "create": create_tournament,
            "record": record_game,
            "pair_next": start_next_round,
            "finish": finish_tournament,
        }
        try:
            message = actions[request.form["action"]](db, group, members)
        except ValueError as error:
            flash(str(error), "danger")
        else:
            db.commit()
            flash(message, "success")
        anchor = f"cup-{request.form['tournament_id']}" if request.form.get("tournament_id", "").isdigit() else None
        return redirect(url_for("group_tournaments", slug=slug, _anchor=anchor))

    tournaments = db.execute(
        """
        SELECT t.*, u.name AS winner_name
        FROM tournaments t
        LEFT JOIN users u ON u.id = t.winner_user_id
        WHERE t.group_id = ?
        ORDER BY t.created_at DESC, t.id DESC
        """,
        (group["id"],),
    ).fetchall()
    return render_template(
        "groups/tournaments.html",
        group=group,
        members=members,
        cups=[tournament_view(db, group, row) for row in tournaments],
        today=datetime.now().strftime("%Y-%m-%d"),
    )


def tournament_view(db, group, tournament) -> dict:
    """A tournament as the page shows it: rounds, standings, and what can be done next."""
    games = get_games(db, tournament["id"])
    rounds: dict[str, list] = {}
    for game in games:
        rounds.setdefault(game["round_name"], []).append(game)
    running = tournament["status"] != "completed"
    unplayed = sum(1 for game in games if game["result"] is None)
    is_knockout = tournament["format"] == "knockout"
    last_round = games[-1]["round_name"] if games else None
    can_manage = running and can_manage_tournament(group, tournament)
    ready = can_manage and unplayed == 0
    return {
        **tournament,
        "rounds": rounds,
        "running": running,
        "unplayed": unplayed,
        "can_manage": can_manage,
        "can_pair": ready and (tournament["format"] == "swiss" or (is_knockout and last_round != "Final")),
        "can_finish": ready and (not is_knockout or last_round == "Final"),
        "standings": [] if is_knockout else get_standings(db, tournament["id"]),
        "recordable": {
            game["id"]
            for game in games
            if running
            and can_record_game(group, tournament, game)
            and (tournament["format"] == "round_robin" or game["round_name"] == last_round)
        },
    }


def can_manage_tournament(group, tournament) -> bool:
    return is_group_admin(group) or tournament["created_by"] == g.user["id"]


def can_record_game(group, tournament, game) -> bool:
    return can_manage_tournament(group, tournament) or g.user["id"] in {game["white_user_id"], game["black_user_id"]}


def active_tournament(db, group, tournament_id: int):
    tournament = db.execute(
        "SELECT * FROM tournaments WHERE id = ? AND group_id = ?", (tournament_id, group["id"])
    ).fetchone()
    if tournament is None:
        raise ValueError(tr("Tournament not found."))
    if tournament["status"] == "completed":
        raise ValueError(tr("This tournament is already over."))
    return tournament


def managed_tournament(db, group):
    tournament = active_tournament(db, group, int(request.form["tournament_id"]))
    if not can_manage_tournament(group, tournament):
        raise ValueError(tr("Only the organizer or an admin can do that."))
    return tournament


def create_tournament(db, group, members) -> str:
    name = request.form["name"].strip()[:80]
    tournament_format = request.form.get("format", "round_robin")
    selected = set(request.form.getlist("participant_ids", type=int))
    if not name or tournament_format not in FORMATS:
        raise ValueError(tr("Give the tournament a name and a format."))
    if len(selected) < 2 or not selected <= {member["id"] for member in members}:
        raise ValueError(tr("Pick at least two players from this group."))
    seeded = [row["id"] for row in get_group_leaderboard(db, group["id"]) if row["id"] in selected]
    tournament_id = db.insert_and_get_id(
        "INSERT INTO tournaments (group_id, name, format, status, is_rated, created_by) VALUES (?, ?, ?, 'active', ?, ?)",
        (group["id"], name, tournament_format, int(request.form.get("is_rated") == "1"), g.user["id"]),
    )
    db.executemany(
        "INSERT INTO tournament_entries (tournament_id, user_id) VALUES (?, ?)",
        [(tournament_id, user_id) for user_id in seeded],
    )
    create_first_games(db, tournament_id, tournament_format, seeded)
    return tr("Tournament created.")


def record_game(db, group, members) -> str:
    game = db.execute("SELECT * FROM tournament_games WHERE id = ?", (int(request.form["game_id"]),)).fetchone()
    if game is None:
        raise ValueError(tr("Tournament not found."))
    tournament = active_tournament(db, group, game["tournament_id"])
    if not can_record_game(group, tournament, game):
        raise ValueError(tr("Only the two players or the organizer can enter this result."))
    result = request.form["result"]
    played_at = request.form.get("played_at") or datetime.now().strftime("%Y-%m-%d")
    if result not in {"white", "black", "draw"} or not is_iso_date(played_at):
        raise ValueError(tr("Choose a result and a valid date."))
    if tournament["format"] != "round_robin":
        last_round = get_games(db, tournament["id"])[-1]["round_name"]
        if game["round_name"] != last_round:
            raise ValueError(tr("The next round is already paired, so this result is final."))
    db.execute(
        "UPDATE tournament_games SET result = ?, played_at = ? WHERE id = ?",
        (result, played_at, game["id"]),
    )
    if not tournament["is_rated"]:
        return tr("Tournament game updated.")
    status = rate_game(db, group, game, result, played_at, reporter_id=g.user["id"])
    follow_up = "Ratings were recalculated." if status == "confirmed" else "Waiting for confirmation."
    return f"{tr('Tournament game updated.')} {tr(follow_up)}"


def start_next_round(db, group, members) -> str:
    pair_next_round(db, managed_tournament(db, group))
    return tr("Next round is ready.")


def finish_tournament(db, group, members) -> str:
    tournament = managed_tournament(db, group)
    db.execute(
        "UPDATE tournaments SET status = 'completed', winner_user_id = ? WHERE id = ?",
        (tournament_winner(db, tournament), tournament["id"]),
    )
    return tr("Tournament marked as completed.")
