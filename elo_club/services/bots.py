"""The computer opponents: a kitchen full of appliances that play chess.

They think in the player's browser, in ``static/play/brain.js``, and the server checks their
moves like anyone's. A phone could therefore play badly on their behalf, so games against
them never touch the ELO, the coffees or the medals of people. They only earn a crown.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..presentation import tr


@dataclass(frozen=True)
class Bot:
    key: str
    name: str
    color: str
    # From 1 to 6 chillies.
    heat: int
    # How it thinks. The names are explained at the top of static/play/brain.js.
    level: dict[str, Any]
    # The least time it takes to answer, in milliseconds. Nobody likes an instant reply.
    pause: int
    tagline: str
    # What it says: at the start, after taking something, after losing something, and at the end.
    hello: str
    takes: str
    ouch: str
    wins: str
    loses: str


# From the easiest to the hardest. scripts/bot_ladder.mjs plays them against each other.
BOTS = [
    Bot(
        "toaster", "Toasty", "#c77718", 1,
        {"depth": 1, "noise": 170, "blunder": 0.3},
        900,
        "Pops up a move whenever it feels like it.",
        "Ready when the bread is.",
        "Crunch! Was that yours?",
        "Hey, I was still warming up.",
        "I won? Quick, somebody take a picture.",
        "Burnt again. Well played.",
    ),
    Bot(
        "microwave", "Ding", "#3c57a3", 2,
        {"depth": 1, "noise": 85, "blunder": 0.1, "style": {"greed": 2}},
        1500,
        "Eats everything in reach. Regrets it later.",
        "Three seconds on full power. Let's go.",
        "Ding! Leftovers are ready.",
        "That one was still frozen in the middle.",
        "Ding! You are done.",
        "Error. Please close the door and try again.",
    ),
    Bot(
        "blender", "Whizz", "#1f6b4a", 3,
        {"depth": 2, "noise": 75, "blunder": 0.05, "style": {"attack": 1.2}},
        800,
        "Comes straight for your king. No lid.",
        "WHIRRR! Where is your king?",
        "Into the smoothie it goes!",
        "Just a splash. Keep blending!",
        "Smooth. Would you like a straw?",
        "Somebody pulled my plug!",
    ),
    Bot(
        "fridge", "Frosty", "#1d7a80", 4,
        {"depth": 3, "noise": 55, "blunder": 0.02, "style": {"trades": 1.2}},
        1200,
        "Cold, patient, and has seen every midnight snack.",
        "Take your time. I have been running since 1998.",
        "That belongs on my shelf now.",
        "You left the door open. How rude.",
        "Chilled to perfection.",
        "You warmed me up. That never happens.",
    ),
    Bot(
        "moka", "Moka", "#b5472f", 5,
        {"depth": 4, "noise": 22, "ms": 1500},
        700,
        "Small, strong, and boiling with ideas.",
        "One minute on the stove and you are finished.",
        "Bitter, isn't it?",
        "Careful, I am hot!",
        "Served. No sugar.",
        "You drank me in one gulp. Respect.",
    ),
    Bot(
        "nonna", "Nonna 3000", "#6f3a72", 6,
        {"depth": 40, "nodes": 600_000, "ms": 1800},
        900,
        "Unbeaten since 1962. Thinks you look thin.",
        "Sit down. Have you eaten?",
        "Thank you, dear. That goes in the sauce.",
        "I let you have that one.",
        "Now finish your plate.",
        "Bravo! Now you may have the secret recipe.",
    ),
]  # fmt: skip
BOTS_BY_KEY = {bot.key: bot for bot in BOTS}


def bot_for_page(key: str) -> dict:
    """What static/play/bot.js needs to play and to talk."""
    bot = BOTS_BY_KEY[key]
    lines = {name: tr(getattr(bot, name)) for name in ("hello", "takes", "ouch", "wins", "loses")}
    return {"key": bot.key, "name": bot.name, "heat": bot.heat, "level": bot.level, "pause": bot.pause, "lines": lines}


def crowns(db, group_id: int) -> dict[str, list]:
    """Who has beaten each bot without take-backs or hints, first winner first."""
    rows = db.execute(
        """
        SELECT lg.bot, u.id, u.name, u.avatar_color, u.avatar_icon, MIN(lg.id) AS first_win
        FROM live_games lg
        JOIN users u ON u.id = lg.created_by
        WHERE lg.group_id = ? AND lg.bot IS NOT NULL AND lg.status = 'finished' AND lg.helped = 0
          AND ((lg.result = 'white' AND lg.white_user_id = u.id) OR (lg.result = 'black' AND lg.black_user_id = u.id))
        GROUP BY lg.bot, u.id
        ORDER BY first_win
        """,
        (group_id,),
    ).fetchall()
    winners: dict[str, list] = {bot.key: [] for bot in BOTS}
    for row in rows:
        winners.setdefault(row["bot"], []).append(row)
    return winners
