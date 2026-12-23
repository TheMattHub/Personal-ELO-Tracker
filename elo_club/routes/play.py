from __future__ import annotations

import segno
from flask import abort, current_app, flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..definitions import BOARD_MODES, TIME_CONTROL_PRESETS
from ..invites import share_base_url
from ..routing import Routes
from ..services.bots import BOTS, bot_for_page, crowns
from ..services.demo import is_demo_club
from ..services.members import get_match_eligible_group_members
from ..services.play import (
    CLOCK_CHOICES,
    CLOCK_INCREMENT,
    CLOCK_MINUTES,
    COLORS,
    MODES_BY_ID,
    Outdated,
    PlayError,
    act,
    bot_color,
    create_bot_game,
    create_game,
    create_team_game,
    game_state,
    get_game,
    lobby,
    other_color,
    rating_stakes,
    role_of,
    seat_of,
    waiting_for_user,
)
from ..services.stats import get_ladder_leaderboard

routes = Routes()

ACTIONS = "accept,decline,cancel,move,undo,resign,draw,'no-draw',flag,rematch,suit,hint,sit,stand,call"

def game_or_404(group, game_id: int):
    game = get_game(get_db(), group["id"], game_id)
    if game is None:
        abort(404)
    return game


@routes.route("/groups/<slug>/play", methods=("GET", "POST"))
@login_required
def group_play(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    if request.method == "POST":
        def person(field: str) -> int | None:
            value = request.form.get(field, "")
            return int(value) if value.isdecimal() else None

        clock = request.form.get("clock", "")
        if clock == "own":
            clock = f"own|{request.form.get('minutes', '')}|{request.form.get('increment', '')}"
        chosen = {
            "color": request.form.get("color", ""),
            "clock": clock,
            "variant": request.form.get("variant", "standard"),
        }
        try:
            if request.form.get("mode") == "computer":
                game_id = create_bot_game(db, group, g.user["id"], bot=request.form.get("bot", ""), **chosen)
            elif request.form.get("mode") == "team":
                game_id = create_team_game(
                    db, group, g.user["id"],
                    mode=request.form.get("phones", ""),
                    role=request.form.get("role", ""),
                    others={chair: person(f"team_{chair}") for chair in ("partner", "mente", "braccio")},
                    rated=request.form.get("rated", "1") == "1",
                    **chosen,
                )
            else:
                game_id = create_game(
                    db, group, g.user["id"],
                    mode=request.form.get("mode", ""),
                    opponent_id=person("opponent"),
                    rated=request.form.get("rated", "1") == "1",
                    **chosen,
                )
        except PlayError as error:
            flash(str(error), "danger")
            return redirect(url_for("group_play", slug=slug))
        db.commit()
        return redirect(url_for("play_game", slug=slug, game_id=game_id))

    opponents = [member for member in get_match_eligible_group_members(db, group["id"]) if member["id"] != g.user["id"]]
    chosen_opponent = request.args.get("opponent", "")
    # Alone in the club, or in a demo where the others are made up: the computer always has time.
    nobody_else = all(member["is_placeholder"] for member in opponents) and (is_demo_club(group) or not opponents)
    mode = request.args.get("mode")
    if mode not in {"online", "shared", "computer", "team"}:
        mode = "online" if not nobody_else else "shared" if chosen_opponent else "computer"
    presets = {preset["value"]: preset for preset in TIME_CONTROL_PRESETS}
    return render_template(
        "play/lobby.html",
        group=group,
        lists=lobby(db, group["id"], g.user["id"]),
        opponents=opponents,
        clocks=[presets.get(value) for value in CLOCK_CHOICES],
        clock_minutes=CLOCK_MINUTES,
        clock_increment=CLOCK_INCREMENT,
        chosen_opponent=chosen_opponent,
        board_modes=BOARD_MODES,
        modes=MODES_BY_ID,
        mode=mode,
        bots=BOTS,
        crowns=crowns(db, group["id"]),
    )


@routes.get("/groups/<slug>/play/lists")
@login_required
def play_lists(slug: str):
    """The game lists of the lobby, which it refreshes by itself."""
    group = group_membership_or_404(slug)
    lists = lobby(get_db(), group["id"], g.user["id"])
    return render_template("play/_lists.html", group=group, modes=MODES_BY_ID, lists=lists)


@routes.get("/groups/<slug>/play/<int:game_id>")
@login_required
def play_game(slug: str, game_id: int):
    group = group_membership_or_404(slug)
    db = get_db()
    game = game_or_404(group, game_id)
    ladder = get_ladder_leaderboard(db, group["id"], "braccio_mente" if game["team"] else "standard")
    ratings = {row["id"]: row["rating"] for row in ladder}
    side_ratings = {}
    for color in COLORS:
        team = [game[f"{color}_user_id"], game[f"{color}_partner_user_id"]] if game["team"] else [game[f"{color}_user_id"]]
        if all(player in ratings for player in team):
            side_ratings[color] = sum(ratings[player] for player in team) / len(team)
    seat = seat_of(game, g.user["id"])
    stakes = None
    if seat in ("white", "black") and game["status"] == "playing" and game["rated"]:
        if len(side_ratings) == 2:
            stakes = rating_stakes(side_ratings[seat], side_ratings[other_color(seat)], group["default_k_factor"])
    link = share_base_url() + url_for("play_game", slug=slug, game_id=game_id)
    return render_template(
        "play/game.html",
        group=group,
        game=game,
        state=game_state(db, game),
        seat=seat,
        role=role_of(game, g.user["id"]),
        board_mode=MODES_BY_ID[game["variant"]],
        ratings=side_ratings,
        stakes=stakes,
        link=link,
        bot=bot_for_page(game["bot"]) if game["bot"] else None,
        bot_color=bot_color(game),
        qr=segno.make(link, error="m").svg_data_uri(scale=5, border=2) if game["status"] == "waiting" else None,
        # The hosted app pushes changes; see cloudflare/front/src/live-game.js.
        live=current_app.config["HOSTED"],
    )


@routes.get("/groups/<slug>/play/<int:game_id>/state")
@login_required
def play_state(slug: str, game_id: int):
    game = game_or_404(group_membership_or_404(slug), game_id)
    if request.args.get("v") == str(game["version"]):
        return "", 204
    return _state_response(game)


@routes.post(f"/groups/<slug>/play/<int:game_id>/<any({ACTIONS}):action>")
@login_required
def play_action(slug: str, game_id: int, action: str):
    """The board asks for JSON. The lobby's plain forms get a redirect."""
    group = group_membership_or_404(slug)
    db = get_db()
    game = game_or_404(group, game_id)
    wants_json = request.headers.get("Accept") == "application/json"
    message, status, rematch_id = None, 200, None
    try:
        rematch_id = act(db, group, game, g.user["id"], action, request.form)
        # Backups and snapshot files can wait until the game has a result.
        if action in {"move", "suit", "hint"} and get_game(db, group["id"], game_id)["status"] == "playing":
            db.after_commit = None
        db.commit()
    except Outdated:
        status = 409
    except PlayError as error:
        message, status = str(error), 409
    if wants_json:
        return _state_response(get_game(db, group["id"], game_id), status, message)
    if message:
        flash(message, "warning")
    if action in {"decline", "cancel"} or message:
        return redirect(url_for("group_play", slug=slug))
    return redirect(url_for("play_game", slug=slug, game_id=rematch_id or game_id))


def _state_response(game, status: int = 200, message: str | None = None):
    state = game_state(get_db(), game)
    if message:
        state["message"] = message
    return state, status, {"Cache-Control": "no-store"}


@routes.get("/play/nudge")
def play_nudge():
    """The bar that says someone is waiting, refreshed by static/play/nudge.js."""
    return render_template("play/_nudge_bar.html", waiting=waiting_for_user(get_db(), g.user["id"]) if g.user else [])
