from __future__ import annotations

TIME_CONTROL_PRESETS = [
    {"value": "60|0", "label": "Bullet 1+0", "base_seconds": 60, "increment_seconds": 0},
    {"value": "120|1", "label": "Bullet 2+1", "base_seconds": 120, "increment_seconds": 1},
    {"value": "180|0", "label": "Blitz 3+0", "base_seconds": 180, "increment_seconds": 0},
    {"value": "180|2", "label": "Blitz 3+2", "base_seconds": 180, "increment_seconds": 2},
    {"value": "300|0", "label": "Blitz 5+0", "base_seconds": 300, "increment_seconds": 0},
    {"value": "300|3", "label": "Blitz 5+3", "base_seconds": 300, "increment_seconds": 3},
    {"value": "600|0", "label": "Rapid 10+0", "base_seconds": 600, "increment_seconds": 0},
    {"value": "600|5", "label": "Rapid 10+5", "base_seconds": 600, "increment_seconds": 5},
    {"value": "900|10", "label": "Rapid 15+10", "base_seconds": 900, "increment_seconds": 10},
    {"value": "1200|0", "label": "Rapid 20+0", "base_seconds": 1200, "increment_seconds": 0},
    {"value": "1800|0", "label": "Classical 30+0", "base_seconds": 1800, "increment_seconds": 0},
]

# The modes of the in-app board, in the order in which they are offered. Their rules are in
# services/chess_variants.py and static/play/rules.js.
BOARD_MODES = [
    {
        "id": "standard",
        "icon": "♟️",
        "name": "Classic",
        "pitch": "The one your grandfather cheated at.",
        "rules": [],
    },
    {
        "id": "kingofthehill",
        "icon": "⛰️",
        "name": "King of the Hill",
        "pitch": "Walk your king to the middle and win.",
        "rules": [
            "The first king on one of the four middle squares wins.",
            "Checkmate still works. So does walking into one.",
        ],
    },
    {
        "id": "atomic",
        "icon": "💥",
        "name": "Atomic",
        "pitch": "Every capture explodes. Stand back.",
        "rules": [
            "Whoever takes blows up, with the victim and every piece around it. Pawns next to it survive.",
            "Blow up the other king to win. You may not blow up your own.",
            "Kings cannot take, so a king next to the other king is safe from check.",
        ],
    },
    {
        "id": "duck",
        "icon": "🦆",
        "name": "Duck chess",
        "pitch": "There is a rubber duck on the board. It blocks everything.",
        "rules": [
            "After your move, put the duck on any empty square. It has to move every time.",
            "Nothing goes through the duck. Knights jump over it.",
            "There is no check. Take the king to win, and mind your own.",
            "Whoever cannot move wins.",
        ],
    },
    {
        "id": "crazyhouse",
        "icon": "🪂",
        "name": "Crazyhouse",
        "pitch": "Pieces you take work for you now.",
        "rules": [
            "Taken pieces change sides and wait next to your name.",
            "Instead of moving, tap one and drop it on an empty square.",
            "Pawns cannot land on the first or the last row.",
        ],
    },
    {
        "id": "threecheck",
        "icon": "⚡",
        "name": "Three-check",
        "pitch": "Give check three times and win.",
        "rules": [
            "The third check wins on the spot.",
            "Everything else is normal chess, only ruder.",
        ],
    },
    {
        "id": "antichess",
        "icon": "🙃",
        "name": "Antichess",
        "pitch": "Lose everything first. Finally, your kind of game.",
        "rules": [
            "If you can take, you must.",
            "You win when you have no pieces or no moves left.",
            "The king is just another piece. No check, no castling, and pawns may become kings.",
        ],
    },
    {
        "id": "chess960",
        "icon": "🎲",
        "name": "Chess960",
        "pitch": "The back row is shuffled. Your openings are worthless.",
        "rules": [
            "Both sides get the same random back row.",
            "To castle, move the king onto its own rook. They end up where they always do.",
        ],
    },
    {
        "id": "horde",
        "icon": "🐜",
        "name": "Horde",
        "pitch": "36 pawns against an army.",
        "rules": [
            "White has 36 pawns and no king. White wins by checkmate.",
            "Black wins by eating every last one.",
        ],
    },
    {
        "id": "racingkings",
        "icon": "🏁",
        "name": "Racing Kings",
        "pitch": "First king to the far side wins. No pushing.",
        "rules": [
            "Bring your king to the last row before the other one.",
            "Giving check is not allowed.",
            "If White arrives first, Black gets one move to draw.",
        ],
    },
]

TREAT_UNIT_VALUES = {
    "coffee": 1,
    "pizza": 10,
    "cake": 50,
}

ACHIEVEMENT_BACKFILL_KEY = "achievement_backfill_v2026_12_23"

BASE_AVATAR_CHOICES = [
    ("initials", "Initials"),
    ("king", "King"),
    ("queen", "Queen"),
    ("rook", "Rook"),
    ("bishop", "Bishop"),
    ("knight", "Knight"),
    ("pawn", "Pawn"),
    ("card-king", "Card King"),
    ("card-queen", "Card Queen"),
    ("card-jack", "Card Jack"),
    ("card-ace", "Card Ace"),
    ("card-jolly", "Card Jolly"),
    ("crown", "Crown"),
    ("trophy", "Trophy"),
    ("clock", "Clock"),
    ("coffee", "Coffee"),
    ("bolt", "Lightning"),
    ("snail", "Snail"),
    ("gambit", "Gambit"),
]

# Readable behind white initials and behind every drawn avatar.
AVATAR_COLORS = ["#b5472f", "#c77718", "#8a6d1f", "#1f6b4a", "#1d7a80", "#215d75", "#3c57a3", "#6f3a72", "#a8386b", "#4a4038"]

TAGLINE_IDEAS = [
    "Blunders with confidence.",
    "Here for the snacks.",
    "Never resigns. Should.",
    "Castles into trouble.",
    "One coffee away from genius.",
    "Sacrifices queens by accident.",
    "Your favorite easy win. Until today.",
    "Knows three openings. Forgets two.",
    "Pre-moves in real life.",
    "Undefeated in the shower.",
]

OPENING_IDEAS = [
    "Bongcloud Attack", "Caro-Kann Defense", "Catalan Opening", "Dutch Defense", "English Opening", "Evans Gambit",
    "French Defense", "Italian Game", "King's Gambit", "King's Indian Defense", "London System", "Nimzo-Indian Defense",
    "Pirc Defense", "Queen's Gambit", "Ruy Lopez", "Scandinavian Defense", "Scotch Game", "Sicilian Defense", "Vienna Game",
]

ACHIEVEMENT_AVATAR_CHOICES = [
    ("laurel", "Laurel"),
    ("comet", "Comet"),
    ("phoenix", "Phoenix"),
    ("dragon", "Dragon"),
    ("mask", "Mask"),
    ("orbit", "Orbit"),
    ("fortress", "Fortress"),
    ("hourglass", "Hourglass"),
]

ACHIEVEMENT_CATEGORIES = [
    ("glory", "Glory", "Wins, streaks and people you have annoyed."),
    ("club", "Club life", "Turning up is half the game."),
    ("treats", "Coffee economics", "What chess is really about."),
    ("oops", "Glorious failures", "You will know them when they happen."),
]

BRONZE, SILVER, GOLD, DIAMOND = 1, 2, 3, 4
TIER_NAMES = {BRONZE: "Bronze", SILVER: "Silver", GOLD: "Gold", DIAMOND: "Diamond"}

# One medal per family, in shelf order. Each level is
# (key, threshold, tier, name, rule) and may end with overrides: ``metric``, ``title``
# (when the title to wear differs from the name) or ``icon`` (an avatar it also unlocks).
# Keys are stored in the database: rename freely, but never change or reuse a key.
# After a change here, run scripts/draw_icons.py and bump ACHIEVEMENT_BACKFILL_KEY.
ACHIEVEMENT_FAMILIES = [
    ("wins", "glory", "standard_wins", [
        ("first_win", 1, BRONZE, "First Blood", "Win your first 1v1 game.", {"title": "On the Board"}),
        ("wins_10", 10, SILVER, "Getting Ideas", "Win {count} 1v1 games."),
        ("wins_30", 30, GOLD, "Local Menace", "Win {count} 1v1 games."),
        ("wins_75", 75, DIAMOND, "Please Stop", "Win {count} 1v1 games."),
    ]),
    ("streak", "glory", "max_standard_win_streak", [
        ("streak_3", 3, BRONZE, "Hot Hand", "Win {count} 1v1 games in a row."),
        ("streak_5", 5, SILVER, "Untouchable", "Win {count} 1v1 games in a row.", {"icon": "comet"}),
        ("streak_8", 8, GOLD, "Avalanche", "Win {count} 1v1 games in a row.", {"icon": "phoenix"}),
    ]),
    ("giant", "glory", "best_upset_gap", [
        ("giant_100", 100, BRONZE, "Underdog Hunter", "Beat someone rated {count} or more above you."),
        ("giant_180", 180, SILVER, "Dragon Slayer", "Beat someone rated {count} or more above you.", {"icon": "dragon"}),
        ("giant_250", 250, GOLD, "Kingbreaker", "Beat someone rated {count} or more above you.", {"icon": "fortress"}),
    ]),
    ("peak", "glory", "peak_standard_rating", [
        ("peak_1400", 1400, SILVER, "1400 Club", "Reach a rating of {count}."),
        ("peak_1600", 1600, GOLD, "Master of Lunch", "Reach a rating of {count}.", {"icon": "laurel"}),
        ("peak_1800", 1800, DIAMOND, "Suspiciously Good", "Reach a rating of {count}."),
    ]),
    ("locals", "glory", "opponents_beaten", [
        ("beaten_3", 3, BRONZE, "Making Friends", "Beat {count} different people."),
        ("beaten_6", 6, SILVER, "Hit List", "Beat {count} different people."),
        ("beaten_10", 10, GOLD, "Nobody Is Safe", "Beat {count} different people."),
    ]),
    ("two_colors", "glory", "two_color_mastery", [
        ("two_colors_3", 1, SILVER, "Two-Color Threat", "Win 3 games as White and 3 as Black.", {"icon": "mask"}),
    ]),
    ("season", "glory", "seasons_won", [
        ("season_podium", 1, SILVER, "Podium Finisher", "Finish a season in the top 3.", {"metric": "season_podiums"}),
        ("season_champion", 1, GOLD, "Season Champion", "Win a season.", {"icon": "laurel"}),
        ("season_dynasty", 3, DIAMOND, "Dynasty Builder", "Win {count} seasons.", {"icon": "fortress"}),
    ]),
    ("games", "club", "total_games", [
        ("games_10", 10, BRONZE, "Regular", "Play {count} games."),
        ("games_25", 25, SILVER, "Table Fixture", "Play {count} games.", {"icon": "orbit"}),
        ("games_50", 50, GOLD, "Lunchroom Legend", "Play {count} games.", {"icon": "laurel"}),
        ("games_100", 100, DIAMOND, "Part of the Furniture", "Play {count} games."),
    ]),
    ("day", "club", "max_games_in_a_day", [
        ("day_3", 3, BRONZE, "Extended Lunch", "Play {count} games in one day."),
        ("day_5", 5, SILVER, "Lunch Is Over", "Play {count} games in one day."),
        ("day_8", 8, GOLD, "What Job?", "Play {count} games in one day."),
    ]),
    ("draws", "club", "standard_draws", [
        ("draws_5", 5, BRONZE, "Peacekeeper", "Draw {count} games."),
        ("draws_15", 15, SILVER, "Professional Fence-Sitter", "Draw {count} games."),
    ]),
    ("openings", "club", "unique_openings", [
        ("openings_5", 5, BRONZE, "Bookworm", "Play {count} different openings."),
        ("openings_12", 12, GOLD, "Opening Collector", "Play {count} different openings.", {"icon": "hourglass"}),
    ]),
    ("team", "club", "team_wins", [
        ("team_wins_3", 3, SILVER, "Mind Meld", "Win {count} One Arm, One Brain games."),
        ("team_wins_10", 10, GOLD, "Telepath Supreme", "Win {count} One Arm, One Brain games.", {"icon": "orbit"}),
    ]),
    ("callout", "club", "challenges_sent", [
        ("challenge_callout_1", 1, BRONZE, "Glove Dropper", "Challenge someone."),
        ("challenge_callout_10", 10, SILVER, "Fighting Words", "Send {count} challenges."),
    ]),
    ("suggestion", "club", "suggestion_challenges_sent", [
        ("suggestion_spark_1", 1, BRONZE, "Pairing Whisperer", "Challenge an opponent the app suggested."),
    ]),
    ("duel", "club", "challenge_matches_completed", [
        ("challenge_completed_3", 3, SILVER, "Duel Finisher", "Play {count} challenge games.", {"icon": "bolt"}),
        ("challenge_completed_10", 10, GOLD, "Pistols at Noon", "Play {count} challenge games."),
    ]),
    ("gauntlet", "club", "challenge_match_wins", [
        ("challenge_wins_3", 3, SILVER, "Gauntlet Keeper", "Win {count} challenge games.", {"icon": "crown"}),
        ("challenge_wins_10", 10, GOLD, "Think Before You Ask", "Win {count} challenge games."),
    ]),
    ("credit", "treats", "coffee_credited", [
        ("coffee_credit_1", 1, BRONZE, "Victory Sip", "Win your first coffee."),
        ("coffee_5", 5, BRONZE, "Caffeine Collector", "Win {count} coffees."),
        ("coffee_credit_10", 10, SILVER, "Paid in Pizza", "Win {count} coffees. That is a whole pizza."),
        ("coffee_15", 15, GOLD, "Coffee Baron", "Win {count} coffees."),
        ("coffee_credit_50", 50, DIAMOND, "Let Them Owe Cake", "Win {count} coffees. That is a whole cake."),
    ]),
    ("creditor", "treats", "is_top_creditor", [
        ("coffee_top_creditor", 1, GOLD, "The Bank", "Be owed more coffee than anyone else."),
    ]),
    ("debt", "treats", "coffee_owed", [
        ("coffee_debt_1", 1, BRONZE, "Next One Is on Me", "Lose your first coffee."),
        ("coffee_debt_10", 10, SILVER, "Pizza Mortgage", "Lose {count} coffees. That is a whole pizza."),
        ("coffee_debt_50", 50, DIAMOND, "Cake Bankruptcy", "Lose {count} coffees. That is a whole cake."),
    ]),
    ("chain", "treats", "coffee_chain_links", [
        ("coffee_chain_link", 1, SILVER, "Espresso Pyramid Scheme", "Owe coffee while someone else owes you."),
    ]),
    ("losses", "oops", "standard_losses", [
        ("loss_first", 1, BRONZE, "Welcome to the Club", "Lose your first 1v1 game."),
        ("losses_10", 10, SILVER, "Generous Host", "Lose {count} 1v1 games."),
        ("losses_30", 30, GOLD, "Here for the Company", "Lose {count} 1v1 games."),
    ]),
    ("loss_streak", "oops", "max_standard_loss_streak", [
        ("loss_streak_3", 3, BRONZE, "Trust the Process", "Lose {count} 1v1 games in a row."),
        ("loss_streak_6", 6, GOLD, "The Process Is Lying", "Lose {count} 1v1 games in a row."),
    ]),
    ("survived", "oops", "survived_standard_loss_streak", [
        ("loss_streak_survived", 1, SILVER, "Glutton for Checkmate", "Come back for more after losing 3 in a row."),
    ]),
    ("comeback", "oops", "comeback_after_loss_streak", [
        ("comeback_after_losses", 1, GOLD, "Plot Twist", "Win right after losing at least 2 in a row."),
    ]),
    ("upset", "oops", "worst_upset_loss_gap", [
        ("upset_victim_100", 100, BRONZE, "Banana Peel", "Lose to someone rated {count} or more below you."),
        ("upset_victim_200", 200, GOLD, "We Do Not Speak of It", "Lose to someone rated {count} or more below you."),
    ]),
    ("rematch", "oops", "max_standard_losses_vs_same_opponent", [
        ("rematch_punished_3", 3, BRONZE, "Favorite Snack", "Lose {count} times to the same person."),
        ("rematch_punished_7", 7, SILVER, "Paying Rent", "Lose {count} times to the same person."),
    ]),
]


def _achievement_definitions() -> list[dict]:
    """The families as a flat list, one entry per level."""
    definitions = []
    for family, category, metric, levels in ACHIEVEMENT_FAMILIES:
        for level, (key, threshold, tier, name, rule, *rest) in enumerate(levels, start=1):
            extra = rest[0] if rest else {}
            definitions.append(
                {
                    "key": key,
                    "family": family,
                    "category": category,
                    "level": level,
                    "levels": len(levels),
                    "tier": tier,
                    "name": name,
                    "rule": rule,
                    "description": rule.format(count=threshold),
                    "reward_title": extra.get("title", name),
                    "reward_avatar_icon": extra.get("icon"),
                    "threshold": threshold,
                    "metric": extra.get("metric", metric),
                }
            )
    return definitions


ACHIEVEMENT_DEFINITIONS = _achievement_definitions()

# Titles are stored on the player as text, so a renamed one has to be carried over.
RENAMED_TITLES = {
    "Earning Coffee Credit": "Victory Sip",
    "Coffee Earner": "Caffeine Collector",
    "Earning Pizza-Tier Credit": "Paid in Pizza",
    "Earning Cake-Tier Credit": "Let Them Owe Cake",
    "Being the Top Creditor": "The Bank",
    "Owing Coffee": "Next One Is on Me",
    "Owing a Pizza Worth of Coffee": "Pizza Mortgage",
    "Owing a Cake Worth of Coffee": "Cake Bankruptcy",
    "Debt-Chain Optimization": "Espresso Pyramid Scheme",
    "First Loss": "Welcome to the Club",
    "Repeated Losses": "Trust the Process",
    "Surviving a Losing Streak": "Glutton for Checkmate",
    "Comeback After Losses": "Plot Twist",
    "Upset by a Lower-Rated Player": "Banana Peel",
    "Frequent Rematch Punishment": "Favorite Snack",
}

achievement_definitions_by_key = {item["key"]: item for item in ACHIEVEMENT_DEFINITIONS}

coffee_achievement_keys = {item["key"] for item in ACHIEVEMENT_DEFINITIONS if item["category"] == "treats"}

reward_avatar_icon_codes = {item["reward_avatar_icon"] for item in ACHIEVEMENT_DEFINITIONS if item["reward_avatar_icon"]}

def achievement_avatar_code(achievement_key: str) -> str:
    return f"achievement:{achievement_key}"

def achievement_avatar_key(icon_name: str | None) -> str | None:
    if icon_name and icon_name.startswith("achievement:"):
        return icon_name.split(":", 1)[1]
    return None

valid_avatar_icons = {code for code, _ in BASE_AVATAR_CHOICES} | reward_avatar_icon_codes | {"uploaded"}
