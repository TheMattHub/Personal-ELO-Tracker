"""Pairings and standings for the three tournament formats."""

from __future__ import annotations

from ..presentation import tr
from .matches import apply_saved_match, complete_challenge_for_match, save_match_record
from .stats import get_active_season

FORMATS = {"round_robin", "knockout", "swiss"}
MATCH_PAYLOAD_FIELDS = (
    "season_id", "white_partner_user_id", "black_partner_user_id", "white_instruction_clarity", "black_instruction_clarity",
    "time_control_label", "time_control_base_seconds", "time_control_increment_seconds",
    "opening_name", "opening_code", "pgn_text", "notes", "challenge_id",
)  # fmt: skip
KNOCKOUT_ROUNDS = {2: "Final", 4: "Semifinal", 8: "Quarterfinal"}


def round_robin_rounds(player_ids: list[int]) -> list[list[tuple[int, int]]]:
    """Circle method: everyone meets once, nobody plays twice in a round."""
    players: list[int | None] = list(player_ids)
    if len(players) % 2:
        players.append(None)
    rounds = []
    for number in range(len(players) - 1):
        half = len(players) // 2
        pairs = []
        for index in range(half):
            left, right = players[index], players[-1 - index]
            if left is not None and right is not None:
                pairs.append((left, right) if (number + index) % 2 == 0 else (right, left))
        rounds.append(pairs)
        players = [players[0], players[-1], *players[1:-1]]
    return rounds


def knockout_round_name(player_count: int) -> str:
    size = 2
    while size < player_count:
        size *= 2
    return KNOCKOUT_ROUNDS.get(size, f"Round of {size}")


def first_knockout_round(seeded_ids: list[int]) -> list[tuple[int, int]]:
    """Top seeds sit out when the field is not a power of two; best meets worst otherwise."""
    size = 2
    while size < len(seeded_ids):
        size *= 2
    playing = seeded_ids[size - len(seeded_ids):]
    return [(playing[index], playing[-1 - index]) for index in range(len(playing) // 2)]


def create_first_games(db, tournament_id: int, tournament_format: str, seeded_ids: list[int]) -> None:
    if tournament_format == "knockout":
        rounds = [(knockout_round_name(len(seeded_ids)), first_knockout_round(seeded_ids))]
    elif tournament_format == "swiss":
        half = len(seeded_ids) // 2
        rounds = [("Round 1", list(zip(seeded_ids[:half], seeded_ids[half:])))]
    else:
        rounds = [(f"Round {n}", pairs) for n, pairs in enumerate(round_robin_rounds(seeded_ids), start=1)]
    for round_name, pairs in rounds:
        add_games(db, tournament_id, round_name, pairs)


def add_games(db, tournament_id: int, round_name: str, pairs) -> None:
    db.executemany(
        "INSERT INTO tournament_games (tournament_id, white_user_id, black_user_id, round_name) VALUES (?, ?, ?, ?)",
        [(tournament_id, white_id, black_id, round_name) for white_id, black_id in pairs],
    )


def get_games(db, tournament_id: int):
    return db.execute(
        """
        SELECT tg.*, w.name AS white_name, b.name AS black_name
        FROM tournament_games tg
        JOIN users w ON w.id = tg.white_user_id
        JOIN users b ON b.id = tg.black_user_id
        WHERE tg.tournament_id = ?
        ORDER BY tg.id
        """,
        (tournament_id,),
    ).fetchall()


def rate_game(db, group, game, result: str, played_at: str, *, reporter_id: int) -> str:
    """Store a tournament result as a normal match, or correct the one it already has.

    Returns the confirmation status: a player's own report waits for the opponent, as always.
    """
    season = get_active_season(db, group["id"])
    payload = dict.fromkeys(MATCH_PAYLOAD_FIELDS)
    payload.update(
        game_type="standard",
        white_user_id=game["white_user_id"],
        black_user_id=game["black_user_id"],
        result=result,
        played_at=played_at,
        season_id=season["id"] if season else None,
    )
    if game["match_id"]:
        # Keep an opening or a note that someone added to the match since.
        match = db.execute("SELECT * FROM matches WHERE id = ?", (game["match_id"],)).fetchone()
        payload = {**dict(match), "result": result, "played_at": played_at}
        # Whoever corrects a result now vouches for it, so they cannot also confirm it.
        db.execute("UPDATE matches SET reported_by = ? WHERE id = ?", (reporter_id, match["id"]))
    match_id, status = save_match_record(db, group, payload, reporter_id=reporter_id, match_id=game["match_id"])
    if not game["match_id"]:
        db.execute("UPDATE tournament_games SET match_id = ? WHERE id = ?", (match_id, game["id"]))
        complete_challenge_for_match(db, group["id"], match_id, payload)
    apply_saved_match(db, group["id"], match_id)
    return status


def get_standings(db, tournament_id: int):
    return db.execute(
        """
        SELECT u.id AS user_id, u.name, COALESCE(SUM(points), 0) AS total_points
        FROM tournament_entries te
        JOIN users u ON u.id = te.user_id
        LEFT JOIN (
            SELECT white_user_id AS player_id,
                   CASE result WHEN 'white' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
            FROM tournament_games WHERE tournament_id = ?
            UNION ALL
            SELECT black_user_id AS player_id,
                   CASE result WHEN 'black' THEN 1 WHEN 'draw' THEN 0.5 ELSE 0 END AS points
            FROM tournament_games WHERE tournament_id = ?
        ) score ON score.player_id = te.user_id
        WHERE te.tournament_id = ?
        GROUP BY u.id, u.name
        ORDER BY total_points DESC, lower(u.name)
        """,
        (tournament_id, tournament_id, tournament_id),
    ).fetchall()


def winner_of(game) -> int | None:
    return {"white": game["white_user_id"], "black": game["black_user_id"]}.get(game["result"])


def swiss_pairings(standings, games) -> list[tuple[int, int]]:
    """Pair neighbours in the standings, avoiding rematches while possible."""
    played = {frozenset((game["white_user_id"], game["black_user_id"])) for game in games}
    whites: dict[int, int] = {}
    for game in games:
        whites[game["white_user_id"]] = whites.get(game["white_user_id"], 0) + 1
        whites[game["black_user_id"]] = whites.get(game["black_user_id"], 0) - 1
    remaining = [row["user_id"] for row in standings]
    if len(remaining) % 2:
        # The lowest player who already played most sits out, so byes rotate.
        appearances = {user_id: 0 for user_id in remaining}
        for game in games:
            appearances[game["white_user_id"]] += 1
            appearances[game["black_user_id"]] += 1
        resting = max(reversed(remaining), key=lambda user_id: appearances[user_id])
        remaining.remove(resting)
    pairs = []
    while remaining:
        left = remaining.pop(0)
        fresh = (index for index, other in enumerate(remaining) if frozenset((left, other)) not in played)
        right = remaining.pop(next(fresh, 0))
        pairs.append((left, right) if whites.get(left, 0) <= whites.get(right, 0) else (right, left))
    return pairs


def pair_next_round(db, tournament) -> None:
    """Create the next round. Raises ValueError with a reason when it is not time yet."""
    games = get_games(db, tournament["id"])
    if any(game["result"] is None for game in games):
        raise ValueError(tr("Finish the current round first."))
    if tournament["format"] == "swiss":
        round_number = len({game["round_name"] for game in games}) + 1
        pairs = swiss_pairings(get_standings(db, tournament["id"]), games)
        add_games(db, tournament["id"], f"Round {round_number}", pairs)
        return
    if tournament["format"] != "knockout":
        raise ValueError(tr("All rounds of this tournament already exist."))

    last_round = [game for game in games if game["round_name"] == games[-1]["round_name"]]
    if any(winner_of(game) is None for game in last_round):
        raise ValueError(tr("A knockout game needs a winner. Replay the draw and save the new result."))
    survivors = [winner_of(game) for game in last_round]
    if len(last_round) == len(games):
        # Players who sat out the first round join now.
        started = {player for game in games for player in (game["white_user_id"], game["black_user_id"])}
        entries = db.execute(
            "SELECT user_id FROM tournament_entries WHERE tournament_id = ? ORDER BY id", (tournament["id"],)
        ).fetchall()
        survivors = [row["user_id"] for row in entries if row["user_id"] not in started] + survivors
    if len(survivors) < 2:
        raise ValueError(tr("The final has been played. Finish the tournament to crown the winner."))
    pairs = [(survivors[index], survivors[-1 - index]) for index in range(len(survivors) // 2)]
    add_games(db, tournament["id"], knockout_round_name(len(survivors)), pairs)


def tournament_winner(db, tournament) -> int:
    """Raises ValueError with a reason when there is no winner yet."""
    games = get_games(db, tournament["id"])
    if any(game["result"] is None for game in games):
        raise ValueError(tr("Enter all results before finishing the tournament."))
    if tournament["format"] == "knockout":
        final = games[-1] if games else None
        if final is None or final["round_name"] != "Final" or winner_of(final) is None:
            raise ValueError(tr("Play the final first."))
        return winner_of(final)
    return get_standings(db, tournament["id"])[0]["user_id"]
