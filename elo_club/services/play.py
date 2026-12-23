"""Games on the in-app board: invitations, moves, clocks and results.

The server is the referee. A phone only sends what its player wants to do and shows
the state it gets back. A finished game becomes a normal match, so ratings, coffees
and achievements follow by themselves.
"""

from __future__ import annotations

import random
import time
from datetime import datetime

from ..definitions import BOARD_MODES, TIME_CONTROL_PRESETS
from ..elo import calculate_elo_change
from ..presentation import build_time_control_label, tr
from .bots import BOTS_BY_KEY
from .chess_rules import IllegalMove, Position, ending
from .chess_variants import VARIANTS, replay, shuffled_start
from .matches import apply_saved_match, complete_challenge_for_match, save_match_record
from .members import get_match_eligible_group_members
from .openings import find_opening
from .stats import get_active_season

COLORS = ("white", "black")
# The suits of Italian cards, for the pieces on the 3D board.
SUITS = ("coppe", "spade", "denari", "bastoni")
# Offered in the start form. "none" is a game without clocks.
CLOCK_CHOICES = ("60|0", "180|2", "300|0", "600|0", "900|10", "none")
MODES_BY_ID = {mode["id"]: mode for mode in BOARD_MODES}
ABANDONED_MS = 3 * 24 * 60 * 60 * 1000
INVITATION_IS_FRESH = "lg.created_at > datetime('now', '-1 day')"

GAME_SQL = """
    SELECT lg.*, gw.slug, gw.name AS group_name,
           w.name AS white_name, w.avatar_color AS white_avatar_color, w.avatar_icon AS white_avatar_icon,
           b.name AS black_name, b.avatar_color AS black_avatar_color, b.avatar_icon AS black_avatar_icon,
           c.name AS creator_name, c.avatar_color AS creator_avatar_color, c.avatar_icon AS creator_avatar_icon,
           i.name AS invited_name
    FROM live_games lg
    JOIN groups_workspace gw ON gw.id = lg.group_id
    JOIN users c ON c.id = lg.created_by
    LEFT JOIN users w ON w.id = lg.white_user_id
    LEFT JOIN users b ON b.id = lg.black_user_id
    LEFT JOIN users i ON i.id = lg.invited_user_id
"""


class PlayError(ValueError):
    """Something the player cannot do now. The message is translated and safe to show."""


class Outdated(Exception):
    """The game moved on while this request was on its way."""


def now_ms() -> int:
    return int(time.time() * 1000)


def other_color(color: str) -> str:
    return "black" if color == "white" else "white"


def positions_of(game) -> list[Position]:
    return replay(game["moves"].split(), game["variant"], game["start_fen"])


def color_to_move(game) -> str:
    return COLORS[len(game["moves"].split()) % 2]


# --- Reading ---------------------------------------------------------------


def get_game(db, group_id: int, game_id: int):
    game = db.execute(f"{GAME_SQL} WHERE lg.id = ? AND lg.group_id = ?", (game_id, group_id)).fetchone()
    return _seat_bot(game) if game else None


def bot_color(game) -> str | None:
    """Where the computer sits, or None when two people play."""
    if not game["bot"]:
        return None
    return "black" if game["white_user_id"] else "white"


def _seat_bot(game):
    """Give the computer's empty seat a name and a face, so that it is shown like a person."""
    bot, color = BOTS_BY_KEY.get(game["bot"]), bot_color(game)
    if bot:
        game[f"{color}_name"], game[f"{color}_avatar_color"] = bot.name, bot.color
        game[f"{color}_avatar_icon"] = f"bot-{bot.key}"
    return game


def seat_of(game, user_id: int) -> str | None:
    """``white``, ``black``, ``both`` for whoever holds a shared phone, or None for spectators."""
    if game["mode"] == "shared":
        return "both" if game["created_by"] == user_id else None
    return next((color for color in COLORS if game[f"{color}_user_id"] == user_id), None)


def running_color(game) -> str | None:
    """Whose clock is ticking. Clocks start once both players have made a move.

    The computer has none: it thinks on the player's phone, so closing the page would beat it.
    """
    started = game["status"] == "playing" and game["base_seconds"] and len(game["moves"].split()) >= 2
    color = color_to_move(game)
    return color if started and color != bot_color(game) else None


def clock_ms(game, color: str, now: int) -> int:
    left = game[f"{color}_ms"]
    return max(0, left - (now - game["turn_started_ms"])) if running_color(game) == color else left


def out_of_time(game, now: int) -> bool:
    running = running_color(game)
    return running is not None and clock_ms(game, running, now) == 0


def is_abandoned(game, now: int) -> bool:
    return game["status"] == "playing" and not game["base_seconds"] and now - game["turn_started_ms"] > ABANDONED_MS


def game_state(db, game) -> dict:
    """What every phone shows. It is the same for all viewers, because it is broadcast to them."""
    now = now_ms()
    state = {
        "id": game["id"],
        "version": game["version"],
        "status": game["status"],
        "variant": game["variant"],
        "start": game["start_fen"],
        "rated": bool(game["rated"]),
        "moves": game["moves"].split(),
        "clock": None,
        "draw_offer": game["draw_offer"],
        "result": game["result"],
        "reason": game["end_reason"],
        "rematch_id": game["rematch_id"],
        "suits": {color: game[f"{color}_suit"] for color in COLORS},
        "rating": None,
        "pending": False,
        "helped": bool(game["helped"]),
    }
    if game["base_seconds"]:
        state["clock"] = {color: clock_ms(game, color, now) for color in COLORS} | {"running": running_color(game)}
    if game["match_id"]:
        rows = db.execute(
            "SELECT user_id, rating_after, delta FROM rating_history WHERE match_id = ?", (game["match_id"],)
        ).fetchall()
        by_user = {row["user_id"]: {"after": round(row["rating_after"]), "delta": round(row["delta"], 1)} for row in rows}
        if by_user:
            state["rating"] = {color: by_user.get(game[f"{color}_user_id"]) for color in COLORS}
        else:
            match = db.execute(
                "SELECT confirmation_status FROM matches WHERE id = ? AND deleted_at IS NULL", (game["match_id"],)
            ).fetchone()
            state["pending"] = bool(match) and match["confirmation_status"] == "pending"
    return state


def lobby(db, group_id: int, user_id: int) -> dict:
    """The group's games, sorted by what this person can do with them."""
    games = db.execute(
        f"""{GAME_SQL}
        WHERE lg.group_id = ? AND (lg.status = 'playing' OR (lg.status = 'waiting' AND {INVITATION_IS_FRESH}))
        ORDER BY lg.id DESC LIMIT 60""",
        (group_id,),
    ).fetchall()
    # Practice against the computer only interests whoever practised.
    recent = db.execute(
        f"""{GAME_SQL}
        WHERE lg.group_id = ? AND lg.status = 'finished' AND (lg.bot IS NULL OR lg.created_by = ?)
        ORDER BY lg.id DESC LIMIT 8""",
        (group_id, user_id),
    ).fetchall()
    for game in [*games, *recent]:
        _seat_bot(game)
    now = now_ms()
    lists = {"invitations": [], "mine": [], "watch": [], "recent": recent, "expired": []}
    for game in games:
        if out_of_time(game, now):
            lists["expired"].append(game)
        elif game["status"] == "waiting" and game["created_by"] != user_id:
            if game["invited_user_id"] in (None, user_id):
                lists["invitations"].append(game)
        elif seat_of(game, user_id):
            lists["mine"].append(game)
        elif game["status"] == "playing":
            lists["watch"].append(game)
    return lists


def waiting_for_user(db, user_id: int) -> list:
    """Invitations sent to someone and games where a person waits for their move, in every group."""
    games = db.execute(
        f"""{GAME_SQL}
        JOIN memberships m ON m.group_id = lg.group_id AND m.user_id = ? AND m.is_active = 1
        WHERE (lg.status = 'waiting' AND lg.invited_user_id = ? AND {INVITATION_IS_FRESH})
           OR (lg.status = 'playing' AND lg.mode = 'online' AND lg.bot IS NULL AND ? IN (lg.white_user_id, lg.black_user_id))
        ORDER BY lg.status DESC, lg.id DESC LIMIT 20""",
        (user_id, user_id, user_id),
    ).fetchall()
    now = now_ms()
    return [
        game for game in games
        if game["status"] == "waiting" or (seat_of(game, user_id) == color_to_move(game) and not out_of_time(game, now))
    ]


# --- Starting --------------------------------------------------------------


def parse_clock(value: str) -> tuple[int | None, int]:
    if value == "none":
        return None, 0
    preset = next((item for item in TIME_CONTROL_PRESETS if item["value"] == value), None)
    if preset is None:
        raise PlayError(tr("Choose a clock from the list."))
    return preset["base_seconds"], preset["increment_seconds"]


def rating_stakes(rating: float, opponent_rating: float, k_factor: int) -> dict[str, float]:
    """What a win, a draw and a loss would do to a player's rating."""
    scores = {"win": 1.0, "draw": 0.5, "loss": 0.0}
    return {name: round(calculate_elo_change(rating, opponent_rating, score, k_factor), 1) for name, score in scores.items()}


def _check_variant(variant: str) -> None:
    if variant not in VARIANTS:
        raise PlayError(tr("Choose a mode from the list."))


def create_game(db, group, user_id: int, *, mode: str, opponent_id: int | None, color: str, clock: str,
                variant: str = "standard", rated: bool = True) -> int:
    """Start a game on this phone, or invite someone to play from theirs."""
    base_seconds, increment_seconds = parse_clock(clock)
    if mode not in {"online", "shared"}:
        raise PlayError(tr("Choose one phone or two."))
    _check_variant(variant)
    if opponent_id is None and mode == "shared":
        raise PlayError(tr("Choose who sits across the board."))
    if opponent_id is not None:
        members = {member["id"]: member for member in get_match_eligible_group_members(db, group["id"])}
        if opponent_id == user_id or opponent_id not in members:
            raise PlayError(tr("Choose another member of this club."))
        if mode == "online" and members[opponent_id]["is_placeholder"]:
            raise PlayError(tr("This player has no account yet. Play on one phone instead."))
    if color not in COLORS:
        color = random.choice(COLORS)
    return _insert_game(db, group["id"], user_id, mode, opponent_id, color, base_seconds, increment_seconds, variant, rated)


def create_bot_game(db, group, user_id: int, *, bot: str, color: str, clock: str, variant: str = "standard") -> int:
    """Start a game against the computer. It never counts for the ELO."""
    base_seconds, increment_seconds = parse_clock(clock)
    if bot not in BOTS_BY_KEY:
        raise PlayError(tr("Choose who sits across the board."))
    if color not in COLORS:
        color = random.choice(COLORS)
    _check_variant(variant)
    return _insert_game(db, group["id"], user_id, "online", None, color, base_seconds, increment_seconds, variant, rated=False, bot=bot)


def _insert_game(
    db, group_id, user_id, mode, opponent_id, color, base_seconds, increment_seconds,
    variant="standard", rated=True, bot=None,
) -> int:
    if bot:
        # Games that never got going would only fill the list.
        db.execute(
            """
            UPDATE live_games SET status = 'cancelled', version = version + 1
            WHERE group_id = ? AND created_by = ? AND status = 'playing' AND bot IS NOT NULL AND instr(moves, ' ') = 0
            """,
            (group_id, user_id),
        )
    elif mode == "online":
        # A new invitation to the same person replaces the old one.
        db.execute(
            """
            UPDATE live_games SET status = 'cancelled', version = version + 1
            WHERE group_id = ? AND created_by = ? AND status = 'waiting' AND invited_user_id IS ?
            """,
            (group_id, user_id, opponent_id),
        )
    seats = {color: user_id, other_color(color): opponent_id if mode == "shared" else None}
    milliseconds = base_seconds * 1000 if base_seconds else None
    return db.insert_and_get_id(
        """
        INSERT INTO live_games (group_id, mode, status, created_by, invited_user_id, white_user_id, black_user_id,
                                base_seconds, increment_seconds, white_ms, black_ms, turn_started_ms,
                                variant, start_fen, rated, bot)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (group_id, mode, "playing" if mode == "shared" or bot else "waiting", user_id, opponent_id, seats["white"],
         seats["black"], base_seconds, increment_seconds, milliseconds, milliseconds, now_ms(), variant,
         shuffled_start() if variant == "chess960" else None, int(rated), bot),
    )


# --- Playing ---------------------------------------------------------------


def _update(db, game, **changes) -> None:
    """Save ``changes`` unless another request changed the game first."""
    columns = ", ".join(f"{column} = ?" for column in changes)
    saved = db.execute(
        f"UPDATE live_games SET {columns}, version = version + 1 WHERE id = ? AND version = ? RETURNING id",
        (*changes.values(), game["id"], game["version"]),
    ).fetchall()
    if not saved:
        raise Outdated


def act(db, group, game, user_id: int, action: str, form) -> int | None:
    """Carry out what a player asked for. Returns the id of a rematch, if that is what they wanted."""
    actions = {
        "accept": _accept, "decline": _decline, "cancel": _cancel, "move": _move, "undo": _undo,
        "resign": _resign, "draw": _draw, "no-draw": _refuse_draw, "flag": _flag, "rematch": _rematch, "suit": _suit,
        "hint": _hint,
    }
    return actions[action](db, group, game, user_id, form)


def _require(condition, message: str = "That is not possible in this game.") -> None:
    if not condition:
        raise PlayError(tr(message))


def _playing_seat(game, user_id: int) -> str:
    _require(game["status"] == "playing", "This game is over.")
    seat = seat_of(game, user_id)
    _require(seat, "Only the players can do that.")
    return seat


def _accept(db, group, game, user_id, form) -> None:
    _require(game["status"] == "waiting", "This invitation is no longer open.")
    _require(game["created_by"] != user_id and game["invited_user_id"] in (None, user_id), "This invitation is not for you.")
    empty = "white" if game["white_user_id"] is None else "black"
    _update(db, game, status="playing", turn_started_ms=now_ms(), **{f"{empty}_user_id": user_id})


def _decline(db, group, game, user_id, form) -> None:
    _require(game["status"] == "waiting" and game["invited_user_id"] == user_id, "This invitation is no longer open.")
    _update(db, game, status="cancelled", end_reason="declined")


def _cancel(db, group, game, user_id, form) -> None:
    """End without a result: before both have moved, when nobody moves for days, or by an admin."""
    if game["status"] == "waiting":
        _require(game["created_by"] == user_id, "Only the players can do that.")
    else:
        _require(game["status"] == "playing", "This game is over.")
        early = len(game["moves"].split()) < 2 or is_abandoned(game, now_ms())
        _require(
            (seat_of(game, user_id) and early) or group["membership_role"] in {"owner", "admin"},
            "The game is on. Resign or offer a draw instead.",
        )
    _update(db, game, status="cancelled")


def _move(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    moves = game["moves"].split()
    if form.get("ply") != str(len(moves)):
        raise Outdated
    color = color_to_move(game)
    # The computer thinks on the player's own phone, which sends its moves too.
    _require(seat in (color, "both") or color == bot_color(game), "Patience. It is not your turn.")
    now = now_ms()
    if out_of_time(game, now):
        return _end_on_time(db, group, game)

    positions = positions_of(game)
    position = positions[-1].copy()
    uci = form.get("move", "")
    try:
        notation = position.play(uci)
    except IllegalMove:
        raise PlayError(tr("That move is not allowed.")) from None
    changes = {
        "moves": " ".join([*moves, uci]),
        "notation": f"{game['notation']} {notation}".strip(),
        "turn_started_ms": now,
        "draw_offer": game["draw_offer"] if game["draw_offer"] == color else None,
    }
    if running_color(game):
        changes[f"{color}_ms"] = clock_ms(game, color, now) + game["increment_seconds"] * 1000
    end = ending([*positions, position])
    if end is None:
        return _update(db, game, **changes)
    reason, result = end
    return _finish(db, group, game, result, reason, **changes)


def _undo(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    moves = game["moves"].split()
    bot = bot_color(game)
    # Against the computer, its answer goes too, so that it is the player's turn again.
    count = 2 if bot and color_to_move(game) != bot else 1
    _require((seat == "both" or bot) and len(moves) >= count and not out_of_time(game, now_ms()))
    _update(
        db, game, moves=" ".join(moves[:-count]), notation=" ".join(game["notation"].split()[:-count]),
        turn_started_ms=now_ms(), helped=game["helped"] + 1, **_stopped_clocks(game),
    )


def _hint(db, group, game, user_id, form) -> None:
    """The phone finds the hint itself. The server only remembers that there was one."""
    _playing_seat(game, user_id)
    _require(game["bot"])
    if not game["helped"]:
        _update(db, game, helped=1)


def _stopped_clocks(game) -> dict:
    running = running_color(game)
    return {f"{running}_ms": clock_ms(game, running, now_ms())} if running else {}


def _resign(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    loser = form.get("color") if seat == "both" else seat
    _require(loser in COLORS)
    if out_of_time(game, now_ms()):
        return _end_on_time(db, group, game)
    return _finish(db, group, game, other_color(loser), "resignation", **_stopped_clocks(game))


def _draw(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    if out_of_time(game, now_ms()):
        return _end_on_time(db, group, game)
    # The computer has already said yes: its phone only asks when it would.
    if seat == "both" or game["bot"] or game["draw_offer"] == other_color(seat):
        return _finish(db, group, game, "draw", "agreement", **_stopped_clocks(game))
    if game["draw_offer"] is None:
        _update(db, game, draw_offer=seat)
    return None


def _refuse_draw(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    if seat != "both" and game["draw_offer"] == other_color(seat):
        _update(db, game, draw_offer=None)


def _flag(db, group, game, user_id, form) -> None:
    """Anyone watching may point at the clock. The server checks it."""
    if out_of_time(game, now_ms()):
        _end_on_time(db, group, game)


def _end_on_time(db, group, game) -> None:
    loser = running_color(game)
    winner = other_color(loser)
    can_win = positions_of(game)[-1].can_win(winner == "white")
    _finish(db, group, game, winner if can_win else "draw", "time" if can_win else "time_material", **{f"{loser}_ms": 0})


def _suit(db, group, game, user_id, form) -> None:
    """Pick the suit of one's pieces. A move made at the same moment must not be lost, so no version check."""
    seat = seat_of(game, user_id)
    color = form.get("color") if seat == "both" else seat
    _require(color in COLORS and form.get("suit") in SUITS and game["status"] != "cancelled")
    db.execute(
        f"UPDATE live_games SET {color}_suit = ?, version = version + 1 WHERE id = ?", (form["suit"], game["id"])
    )


def _rematch(db, group, game, user_id, form) -> int:
    seat = seat_of(game, user_id)
    _require(seat and game["status"] == "finished", "Only the players can do that.")
    existing = get_game(db, group["id"], game["rematch_id"]) if game["rematch_id"] else None
    if existing and existing["status"] != "cancelled":
        if existing["status"] == "waiting" and existing["created_by"] != user_id:
            _accept(db, group, existing, user_id, form)
        return existing["id"]
    was_white = game["white_user_id"] == user_id
    opponent_id = game["black_user_id"] if was_white else game["white_user_id"]
    if not game["bot"]:
        eligible = {member["id"] for member in get_match_eligible_group_members(db, group["id"])}
        _require(opponent_id in eligible, "Choose another member of this club.")
    rematch_id = _insert_game(
        db, group["id"], user_id, game["mode"], opponent_id, "black" if was_white else "white",
        game["base_seconds"], game["increment_seconds"], game["variant"], bool(game["rated"]), game["bot"],
    )
    # Everyone keeps their suit, on the other side of the board.
    db.execute(
        "UPDATE live_games SET white_suit = ?, black_suit = ? WHERE id = ?",
        (game["black_suit"], game["white_suit"], rematch_id),
    )
    _update(db, game, rematch_id=rematch_id)
    return rematch_id


# --- Results ---------------------------------------------------------------


def _score_text(result: str) -> str:
    return {"white": "1-0", "black": "0-1", "draw": "1/2-1/2"}[result]


def _numbered_moves(notation: list[str], result: str) -> str:
    rounds = [f"{index // 2 + 1}. {' '.join(notation[index:index + 2])}" for index in range(0, len(notation), 2)]
    return " ".join([*rounds, _score_text(result)])


def _finish(db, group, game, result: str, reason: str, **changes) -> None:
    """Close the game. If it counts, log it as a match."""
    _update(db, game, **{**changes, "status": "finished", "result": result, "end_reason": reason, "draw_offer": None})
    if not game["rated"]:
        return
    notation = changes.get("notation", game["notation"]).split()
    is_standard = game["variant"] == "standard"
    opening_code, opening_name = find_opening(notation) if is_standard else (None, None)
    season = get_active_season(db, group["id"])
    base_seconds = game["base_seconds"]
    increment_seconds = game["increment_seconds"] if base_seconds else None
    preset = next(
        (item for item in TIME_CONTROL_PRESETS if item["value"] == f"{base_seconds}|{increment_seconds}"), None
    )
    payload = {
        "game_type": "standard",
        "white_user_id": game["white_user_id"],
        "black_user_id": game["black_user_id"],
        "white_partner_user_id": None,
        "black_partner_user_id": None,
        "white_instruction_clarity": None,
        "black_instruction_clarity": None,
        "result": result,
        "played_at": datetime.now().strftime("%Y-%m-%d"),
        "time_control_label": build_time_control_label(
            base_seconds, increment_seconds, preset["label"] if preset else None
        ),
        "time_control_base_seconds": base_seconds,
        "time_control_increment_seconds": increment_seconds,
        "season_id": season["id"] if season else None,
        "opening_name": opening_name,
        "opening_code": opening_code,
        "pgn_text": _numbered_moves(notation, result),
        "notes": "" if is_standard else tr(MODES_BY_ID[game["variant"]]["name"]),
        "challenge_id": None,
    }
    reporter_id, confirmed_by = _signatures(db, game, result)
    match_id, _ = save_match_record(db, group, payload, reporter_id=reporter_id)
    db.execute(
        "UPDATE matches SET confirmation_status = ?, confirmed_by = ? WHERE id = ?",
        ("confirmed" if confirmed_by else "pending", confirmed_by, match_id),
    )
    db.execute("UPDATE live_games SET match_id = ? WHERE id = ?", (match_id, game["id"]))
    complete_challenge_for_match(db, group["id"], match_id, payload)
    apply_saved_match(db, group["id"], match_id)


def _signatures(db, game, result: str) -> tuple[int, int | None]:
    """Who reports the match, and who has confirmed it.

    Two phones prove that both played. The winner reports, because a reporter may delete
    the match, and the loser must not. One phone follows the rule for typed-in results.
    """
    if game["mode"] == "online":
        winner = "white" if result == "draw" else result
        return game[f"{winner}_user_id"], game[f"{other_color(winner)}_user_id"]
    is_admin = db.execute(
        "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1 AND role IN ('owner', 'admin')",
        (game["group_id"], game["created_by"]),
    ).fetchone()
    return game["created_by"], game["created_by"] if is_admin else None
