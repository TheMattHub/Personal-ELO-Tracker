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
from ..presentation import clock_name, tr
from .bots import BOTS_BY_KEY
from .chess_rules import IllegalMove, Position, ending
from .chess_variants import DROP, VARIANTS, replay, shuffled_start
from .matches import apply_saved_match, complete_challenge_for_match, save_match_record
from .members import get_match_eligible_group_members
from .openings import find_opening
from .stats import get_active_season

COLORS = ("white", "black")
# The chairs of Braccio Mente: each side's Mente, who names a piece, and its Braccio, who moves it.
CHAIRS = ("white", "white_partner", "black", "black_partner")
# The suits of Italian cards, for the pieces on the 3D board.
SUITS = ("coppe", "spade", "denari", "bastoni")
# Offered in the start form. "none" is a game without clocks.
CLOCK_CHOICES = ("60|0", "180|2", "300|0", "300|3", "600|0", "900|10", "none")
# What people may type themselves: minutes each, and seconds added per move.
CLOCK_MINUTES = (1, 180)
CLOCK_INCREMENT = (0, 60)
MODES_BY_ID = {mode["id"]: mode for mode in BOARD_MODES}
ABANDONED_MS = 3 * 24 * 60 * 60 * 1000
INVITATION_IS_FRESH = "lg.created_at > datetime('now', '-1 day')"

GAME_SQL = """
    SELECT lg.*, gw.slug, gw.name AS group_name,
           w.name AS white_name, w.avatar_color AS white_avatar_color, w.avatar_icon AS white_avatar_icon,
           b.name AS black_name, b.avatar_color AS black_avatar_color, b.avatar_icon AS black_avatar_icon,
           c.name AS creator_name, c.avatar_color AS creator_avatar_color, c.avatar_icon AS creator_avatar_icon,
           wp.name AS white_partner_name, wp.avatar_color AS white_partner_avatar_color,
           wp.avatar_icon AS white_partner_avatar_icon,
           bp.name AS black_partner_name, bp.avatar_color AS black_partner_avatar_color,
           bp.avatar_icon AS black_partner_avatar_icon,
           i.name AS invited_name
    FROM live_games lg
    JOIN groups_workspace gw ON gw.id = lg.group_id
    JOIN users c ON c.id = lg.created_by
    LEFT JOIN users w ON w.id = lg.white_user_id
    LEFT JOIN users b ON b.id = lg.black_user_id
    LEFT JOIN users wp ON wp.id = lg.white_partner_user_id
    LEFT JOIN users bp ON bp.id = lg.black_partner_user_id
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
    return next((color for color in COLORS if user_id in (game[f"{color}_user_id"], game[f"{color}_partner_user_id"])), None)


def role_of(game, user_id: int) -> str | None:
    """In Braccio Mente: ``mente``, ``braccio``, or ``both`` for whoever holds a shared phone."""
    seat = seat_of(game, user_id)
    if not game["team"] or seat in (None, "both"):
        return seat and "both"
    return "mente" if game[f"{seat}_user_id"] == user_id else "braccio"


def player_to_act(game) -> int | None:
    """Whose turn it is. In Braccio Mente that is the Mente, until a piece has been called."""
    partner = "_partner" if game["team"] and game["called"] else ""
    return game[f"{color_to_move(game)}{partner}_user_id"]


def side_name(game, color: str) -> str | None:
    names = [game[f"{color}_name"], game[f"{color}_partner_name"]]
    return " + ".join(filter(None, names)) or None


def empty_chairs(game) -> list[str]:
    return [chair for chair in CHAIRS if game[f"{chair}_user_id"] is None]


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
        "team": bool(game["team"]),
        "called": game["called"],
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
            state["rating"] = {chair: by_user.get(game[f"{chair}_user_id"]) for chair in CHAIRS}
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
        elif game["status"] == "waiting" and game["created_by"] != user_id and not seat_of(game, user_id):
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
           OR (lg.status = 'playing' AND lg.mode = 'online' AND lg.bot IS NULL 
               AND ? IN (lg.white_user_id, lg.black_user_id, lg.white_partner_user_id, lg.black_partner_user_id))
        ORDER BY lg.status DESC, lg.id DESC LIMIT 20""",
        (user_id, user_id, user_id),
    ).fetchall()
    now = now_ms()
    return [
        game for game in games
        if game["status"] == "waiting" or (player_to_act(game) == user_id and not out_of_time(game, now))
    ]


# --- Starting --------------------------------------------------------------


def parse_clock(value: str) -> tuple[int | None, int]:
    """Read "none", a preset such as "300|3", or "own|12|5" for 12 minutes and 5 seconds per move."""
    if value == "none":
        return None, 0
    if value.startswith("own|"):
        return _own_clock(*value.removeprefix("own|").rpartition("|")[::2])
    preset = next((item for item in TIME_CONTROL_PRESETS if item["value"] == value), None)
    if preset is None:
        raise PlayError(tr("Choose a clock from the list."))
    return preset["base_seconds"], preset["increment_seconds"]


def _own_clock(minutes: str, increment: str) -> tuple[int, int]:
    def within(text: str, limits: tuple[int, int]) -> bool:
        return text.isascii() and text.isdigit() and len(text) <= 3 and limits[0] <= int(text) <= limits[1]

    if not within(minutes, CLOCK_MINUTES) or not within(increment, CLOCK_INCREMENT):
        raise PlayError(tr(
            "A clock runs from {low} to {high} minutes, with up to {increment} seconds per move.",
            low=CLOCK_MINUTES[0], high=CLOCK_MINUTES[1], increment=CLOCK_INCREMENT[1],
        ))
    return int(minutes) * 60, int(increment)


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
    seats = {color: user_id, other_color(color): opponent_id if mode == "shared" else None}
    return _insert_game(
        db, group["id"], user_id, mode, seats, base_seconds, increment_seconds, variant, rated, opponent_id=opponent_id
    )


def create_team_game(db, group, user_id: int, *, mode: str, role: str, others: dict[str, int | None], color: str,
                     clock: str, variant: str = "standard", rated: bool = True) -> int:
    """Braccio Mente. On four phones, everybody else picks a chair at the table. On one phone,
    ``others`` says who sits where: ``partner``, ``mente`` and ``braccio``, the last two across the board."""
    base_seconds, increment_seconds = parse_clock(clock)
    if mode not in {"online", "shared"}:
        raise PlayError(tr("Choose one phone or four."))
    _check_variant(variant)
    if color not in COLORS:
        color = random.choice(COLORS)
    if role not in ("mente", "braccio"):
        role = random.choice(("mente", "braccio"))
    mine, partners = (color, f"{color}_partner") if role == "mente" else (f"{color}_partner", color)
    seats = {mine: user_id}
    if mode == "shared":
        members = {member["id"] for member in get_match_eligible_group_members(db, group["id"])}
        people = {user_id, *others.values()}
        if len(people) != 4 or not people <= members:
            raise PlayError(tr("Braccio Mente needs four different players."))
        theirs = other_color(color)
        seats |= {partners: others["partner"], theirs: others["mente"], f"{theirs}_partner": others["braccio"]}
    return _insert_game(
        db, group["id"], user_id, mode, seats, base_seconds, increment_seconds, variant, rated, team=True
    )


def create_bot_game(db, group, user_id: int, *, bot: str, color: str, clock: str, variant: str = "standard") -> int:
    """Start a game against the computer. It never counts for the ELO."""
    base_seconds, increment_seconds = parse_clock(clock)
    if bot not in BOTS_BY_KEY:
        raise PlayError(tr("Choose who sits across the board."))
    if color not in COLORS:
        color = random.choice(COLORS)
    _check_variant(variant)
    return _insert_game(
        db, group["id"], user_id, "online", {color: user_id}, base_seconds, increment_seconds, variant, rated=False, bot=bot
    )


def _insert_game(
    db, group_id, user_id, mode, seats, base_seconds, increment_seconds, variant, rated,
    *, opponent_id=None, bot=None, team=False,
) -> int:
    """``seats`` maps chairs to people. A game on several phones waits until its other chairs are taken."""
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
            WHERE group_id = ? AND created_by = ? AND status = 'waiting' AND invited_user_id IS ? AND team = ?
            """,
            (group_id, user_id, opponent_id, int(team)),
        )
    milliseconds = base_seconds * 1000 if base_seconds else None
    return db.insert_and_get_id(
        """
        INSERT INTO live_games (group_id, mode, status, created_by, invited_user_id, white_user_id, black_user_id,
                                white_partner_user_id, black_partner_user_id, team,
                                base_seconds, increment_seconds, white_ms, black_ms, turn_started_ms,
                                variant, start_fen, rated, bot)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (group_id, mode, "playing" if mode == "shared" or bot else "waiting", user_id, opponent_id, seats.get("white"),
         seats.get("black"), seats.get("white_partner"), seats.get("black_partner"), int(team), base_seconds, increment_seconds, milliseconds, milliseconds, now_ms(), variant,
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
        "hint": _hint, "sit": _sit, "stand": _stand, "call": _call,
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


def _sit(db, group, game, user_id, form) -> None:
    """Take a chair for Braccio Mente, or move to another one. The game starts when all four are taken."""
    chair = form.get("chair")
    _require(game["status"] == "waiting" and game["team"], "This invitation is no longer open.")
    _require(chair in empty_chairs(game), "Somebody is already sitting there.")
    left = {f"{old}_user_id": None for old in CHAIRS if game[f"{old}_user_id"] == user_id}
    is_full = not left and len(empty_chairs(game)) == 1
    start = {"status": "playing", "turn_started_ms": now_ms()} if is_full else {}
    _update(db, game, **left, **{f"{chair}_user_id": user_id}, **start)


def _stand(db, group, game, user_id, form) -> None:
    _require(game["status"] == "waiting" and game["team"] and game["created_by"] != user_id)
    left = {f"{chair}_user_id": None for chair in CHAIRS if game[f"{chair}_user_id"] == user_id}
    if left:
        _update(db, game, **left)


def _accept(db, group, game, user_id, form) -> None:
    _require(not game["team"], "Pick a chair at the table.")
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


def _piece_of(position: Position, move: tuple) -> str:
    """The letter of the piece that a move uses. Dropped pieces come from the pocket."""
    return move[2] if move[0] == DROP else position.board[move[0]].lower()


def _call(db, group, game, user_id, form) -> None:
    """The Mente names a piece. Only pieces that can move may be named."""
    seat = _playing_seat(game, user_id)
    if form.get("ply") != str(len(game["moves"].split())) or game["called"]:
        raise Outdated
    _require(game["team"] and seat in (color_to_move(game), "both"), "Patience. It is not your turn.")
    _require(role_of(game, user_id) in ("mente", "both"), "Only the Mente calls the pieces.")
    if out_of_time(game, now_ms()):
        return _end_on_time(db, group, game)
    position = positions_of(game)[-1]
    piece = form.get("piece")
    _require(piece in {_piece_of(position, move) for move in position.legal_moves()}, "That piece cannot move.")
    return _update(db, game, called=piece)


def _move(db, group, game, user_id, form) -> None:
    seat = _playing_seat(game, user_id)
    moves = game["moves"].split()
    if form.get("ply") != str(len(moves)):
        raise Outdated
    color = color_to_move(game)
    # The computer thinks on the player's own phone, which sends its moves too.
    _require(seat in (color, "both") or color == bot_color(game), "Patience. It is not your turn.")
    if game["team"]:
        _require(role_of(game, user_id) in ("braccio", "both"), "Hands off. The Braccio moves the pieces.")
        _require(game["called"], "Wait for the Mente to call a piece.")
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
    if game["team"]:
        _require(_piece_of(positions[-1], positions[-1].parse(uci)) == game["called"], "The Mente called another piece.")
    changes = {
        "moves": " ".join([*moves, uci]),
        "notation": f"{game['notation']} {notation}".strip(),
        "turn_started_ms": now,
        "called": None,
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
    if seat == "both" and game["called"]:
        return _update(db, game, called=None)
    moves = game["moves"].split()
    bot = bot_color(game)
    # Against the computer, its answer goes too, so that it is the player's turn again.
    count = 2 if bot and color_to_move(game) != bot else 1
    _require((seat == "both" or bot) and len(moves) >= count and not out_of_time(game, now_ms()))
    return _update(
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
        if existing["team"]:
            chair = _next_chair(game, user_id)
            if existing["status"] == "waiting" and not seat_of(existing, user_id) and chair in empty_chairs(existing):
                _sit(db, group, existing, user_id, {"chair": chair})
        elif existing["status"] == "waiting" and existing["created_by"] != user_id:
            _accept(db, group, existing, user_id, form)
        return existing["id"]
    seats = {_next_chair(game, game[f"{chair}_user_id"]): game[f"{chair}_user_id"] for chair in CHAIRS if game[f"{chair}_user_id"]}
    opponent_id = None
    if not game["bot"]:
        eligible = {member["id"] for member in get_match_eligible_group_members(db, group["id"])}
        _require(set(seats.values()) <= eligible, "Choose another member of this club.")
    if game["mode"] == "online" and not game["bot"]:
        # The others sit down when they want a rematch too.
        if not game["team"]:
            opponent_id = next(person for person in seats.values() if person != user_id)
        seats = {chair: person for chair, person in seats.items() if person == user_id}
    rematch_id = _insert_game(
        db, group["id"], user_id, game["mode"], seats, game["base_seconds"], game["increment_seconds"],
        game["variant"], bool(game["rated"]), opponent_id=opponent_id, bot=game["bot"], team=bool(game["team"]),
    )
    # Everyone keeps their suit, on the other side of the board.
    db.execute(
        "UPDATE live_games SET white_suit = ?, black_suit = ? WHERE id = ?",
        (game["black_suit"], game["white_suit"], rematch_id),
    )
    _update(db, game, rematch_id=rematch_id)
    return rematch_id


def _next_chair(game, person_id: int) -> str:
    """For a rematch: the other colour. In Braccio Mente, partners also trade brain for arm."""
    chair = next(chair for chair in CHAIRS if game[f"{chair}_user_id"] == person_id)
    color = other_color(chair.removesuffix("_partner"))
    return f"{color}_partner" if game["team"] and not chair.endswith("_partner") else color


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
    payload = {
        "game_type": "one_arm_one_brain" if game["team"] else "standard",
        "white_user_id": game["white_user_id"],
        "black_user_id": game["black_user_id"],
        "white_partner_user_id": game["white_partner_user_id"],
        "black_partner_user_id": game["black_partner_user_id"],
        "white_instruction_clarity": None,
        "black_instruction_clarity": None,
        "result": result,
        "played_at": datetime.now().strftime("%Y-%m-%d"),
        "time_control_label": clock_name(base_seconds, increment_seconds or 0) if base_seconds else None,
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
