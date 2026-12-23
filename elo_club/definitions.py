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

TREAT_UNIT_VALUES = {
    "coffee": 1,
    "pizza": 10,
    "cake": 50,
}

ACHIEVEMENT_BACKFILL_KEY = "achievement_backfill_v2026_04_28"

FORMER_EMPLOYEE_AVATAR_ICON = "former-employee-tombstone"

FORMER_EMPLOYEE_TITLE = "Former Employee"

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

ACHIEVEMENT_DEFINITIONS = [
    {"key": "first_win", "name": "First Blood", "description": "Win your first standard 1v1 game.", "reward_title": "On the Board", "reward_avatar_icon": None, "threshold": 1, "metric": "standard_wins"},
    {"key": "loss_first", "name": "First Loss", "description": "Lose your first standard 1v1 game.", "reward_title": "First Loss", "reward_avatar_icon": None, "threshold": 1, "metric": "standard_losses"},
    {"key": "loss_streak_3", "name": "Repeated Losses", "description": "Lose 3 standard matches in a row.", "reward_title": "Repeated Losses", "reward_avatar_icon": None, "threshold": 3, "metric": "max_standard_loss_streak"},
    {"key": "loss_streak_survived", "name": "Surviving a Losing Streak", "description": "Play another standard match after a 3-match losing streak.", "reward_title": "Surviving a Losing Streak", "reward_avatar_icon": None, "threshold": 1, "metric": "survived_standard_loss_streak"},
    {"key": "comeback_after_losses", "name": "Comeback After Losses", "description": "Win a standard match right after losing at least 2 in a row.", "reward_title": "Comeback After Losses", "reward_avatar_icon": None, "threshold": 1, "metric": "comeback_after_loss_streak"},
    {"key": "upset_victim_100", "name": "Upset by a Lower-Rated Player", "description": "Lose a standard match to someone rated 100 ELO points or more below you.", "reward_title": "Upset by a Lower-Rated Player", "reward_avatar_icon": None, "threshold": 100, "metric": "worst_upset_loss_gap"},
    {"key": "games_10", "name": "Regular", "description": "Play 10 confirmed matches in the club.", "reward_title": "Regular", "reward_avatar_icon": None, "threshold": 10, "metric": "total_games"},
    {"key": "games_25", "name": "Table Fixture", "description": "Play 25 confirmed matches in the club.", "reward_title": "Table Fixture", "reward_avatar_icon": "orbit", "threshold": 25, "metric": "total_games"},
    {"key": "games_50", "name": "Lunchroom Legend", "description": "Play 50 confirmed matches in the club.", "reward_title": "Lunchroom Legend", "reward_avatar_icon": "laurel", "threshold": 50, "metric": "total_games"},
    {"key": "streak_3", "name": "Hot Hand", "description": "Reach a 3-game standard win streak.", "reward_title": "Hot Hand", "reward_avatar_icon": None, "threshold": 3, "metric": "max_standard_win_streak"},
    {"key": "streak_5", "name": "Untouchable", "description": "Reach a 5-game standard win streak.", "reward_title": "Untouchable", "reward_avatar_icon": "comet", "threshold": 5, "metric": "max_standard_win_streak"},
    {"key": "streak_8", "name": "Avalanche", "description": "Reach an 8-game standard win streak.", "reward_title": "Avalanche", "reward_avatar_icon": "phoenix", "threshold": 8, "metric": "max_standard_win_streak"},
    {"key": "giant_100", "name": "Underdog Hunter", "description": "Win a standard match while trailing by 100 ELO points or more.", "reward_title": "Underdog Hunter", "reward_avatar_icon": None, "threshold": 100, "metric": "best_upset_gap"},
    {"key": "giant_180", "name": "Dragon Slayer", "description": "Win a standard match while trailing by 180 ELO points or more.", "reward_title": "Dragon Slayer", "reward_avatar_icon": "dragon", "threshold": 180, "metric": "best_upset_gap"},
    {"key": "giant_250", "name": "Kingbreaker", "description": "Win a standard match while trailing by 250 ELO points or more.", "reward_title": "Kingbreaker", "reward_avatar_icon": "fortress", "threshold": 250, "metric": "best_upset_gap"},
    {"key": "draws_5", "name": "Peacekeeper", "description": "Record 5 standard draws.", "reward_title": "Peacekeeper", "reward_avatar_icon": None, "threshold": 5, "metric": "standard_draws"},
    {"key": "two_colors_3", "name": "Two-Color Threat", "description": "Win at least 3 standard games as White and 3 as Black.", "reward_title": "Two-Color Threat", "reward_avatar_icon": "mask", "threshold": 1, "metric": "two_color_mastery"},
    {"key": "openings_5", "name": "Bookworm", "description": "Win or lose with 5 distinct tagged openings.", "reward_title": "Bookworm", "reward_avatar_icon": None, "threshold": 5, "metric": "unique_openings"},
    {"key": "openings_12", "name": "Opening Collector", "description": "Log 12 distinct tagged openings.", "reward_title": "Opening Collector", "reward_avatar_icon": "hourglass", "threshold": 12, "metric": "unique_openings"},
    {"key": "coffee_5", "name": "Coffee Earner", "description": "Earn 5 credited coffees.", "reward_title": "Coffee Earner", "reward_avatar_icon": None, "threshold": 5, "metric": "coffee_credited"},
    {"key": "coffee_15", "name": "Coffee Baron", "description": "Earn 15 credited coffees.", "reward_title": "Coffee Baron", "reward_avatar_icon": None, "threshold": 15, "metric": "coffee_credited"},
    {"key": "coffee_debt_1", "name": "Owing Coffee", "description": "Owe your first coffee.", "reward_title": "Owing Coffee", "reward_avatar_icon": None, "threshold": 1, "metric": "coffee_owed"},
    {"key": "coffee_debt_10", "name": "Owing a Pizza Worth of Coffee", "description": "Owe 10 coffees in total.", "reward_title": "Owing a Pizza Worth of Coffee", "reward_avatar_icon": None, "threshold": 10, "metric": "coffee_owed"},
    {"key": "coffee_debt_50", "name": "Owing a Cake Worth of Coffee", "description": "Owe 50 coffees in total.", "reward_title": "Owing a Cake Worth of Coffee", "reward_avatar_icon": None, "threshold": 50, "metric": "coffee_owed"},
    {"key": "coffee_credit_1", "name": "Earning Coffee Credit", "description": "Earn your first coffee credit.", "reward_title": "Earning Coffee Credit", "reward_avatar_icon": None, "threshold": 1, "metric": "coffee_credited"},
    {"key": "coffee_credit_10", "name": "Earning Pizza-Tier Credit", "description": "Earn 10 coffee credits.", "reward_title": "Earning Pizza-Tier Credit", "reward_avatar_icon": None, "threshold": 10, "metric": "coffee_credited"},
    {"key": "coffee_credit_50", "name": "Earning Cake-Tier Credit", "description": "Earn 50 coffee credits.", "reward_title": "Earning Cake-Tier Credit", "reward_avatar_icon": None, "threshold": 50, "metric": "coffee_credited"},
    {"key": "coffee_top_creditor", "name": "Being the Top Creditor", "description": "Hold the largest open positive balance in the group.", "reward_title": "Being the Top Creditor", "reward_avatar_icon": None, "threshold": 1, "metric": "is_top_creditor"},
    {"key": "coffee_chain_link", "name": "Debt-Chain Optimization", "description": "Be owed coffees while also owing someone else at the same time.", "reward_title": "Debt-Chain Optimization", "reward_avatar_icon": None, "threshold": 1, "metric": "coffee_chain_links"},
    {"key": "rematch_punished_3", "name": "Frequent Rematch Punishment", "description": "Lose 3 standard matches to the same opponent.", "reward_title": "Frequent Rematch Punishment", "reward_avatar_icon": None, "threshold": 3, "metric": "max_standard_losses_vs_same_opponent"},
    {"key": "team_wins_3", "name": "Mind Meld", "description": "Win 3 One Arm, One Brain matches.", "reward_title": "Mind Meld", "reward_avatar_icon": None, "threshold": 3, "metric": "team_wins"},
    {"key": "team_wins_10", "name": "Telepath Supreme", "description": "Win 10 One Arm, One Brain matches.", "reward_title": "Telepath Supreme", "reward_avatar_icon": "orbit", "threshold": 10, "metric": "team_wins"},
    {"key": "peak_1400", "name": "1400 Club", "description": "Reach a 1400 standard rating peak.", "reward_title": "1400 Club", "reward_avatar_icon": None, "threshold": 1400, "metric": "peak_standard_rating"},
    {"key": "peak_1600", "name": "Master of Lunch", "description": "Reach a 1600 standard rating peak.", "reward_title": "Master of Lunch", "reward_avatar_icon": "laurel", "threshold": 1600, "metric": "peak_standard_rating"},
    {"key": "season_podium", "name": "Podium Finisher", "description": "Finish in the top 3 of a closed season.", "reward_title": "Podium Finisher", "reward_avatar_icon": None, "threshold": 1, "metric": "season_podiums"},
    {"key": "season_champion", "name": "Season Champion", "description": "Win a closed season.", "reward_title": "Season Champion", "reward_avatar_icon": "laurel", "threshold": 1, "metric": "seasons_won"},
    {"key": "season_dynasty", "name": "Dynasty Builder", "description": "Win 3 closed seasons.", "reward_title": "Dynasty Builder", "reward_avatar_icon": "fortress", "threshold": 3, "metric": "seasons_won"},
    {"key": "challenge_callout_1", "name": "Glove Dropper", "description": "Send your first chess challenge.", "reward_title": "Glove Dropper", "reward_avatar_icon": None, "threshold": 1, "metric": "challenges_sent"},
    {"key": "suggestion_spark_1", "name": "Pairing Whisperer", "description": "Launch a challenge from a suggested opponent.", "reward_title": "Pairing Whisperer", "reward_avatar_icon": None, "threshold": 1, "metric": "suggestion_challenges_sent"},
    {"key": "challenge_completed_3", "name": "Duel Finisher", "description": "Complete 3 challenge matches.", "reward_title": "Duel Finisher", "reward_avatar_icon": "bolt", "threshold": 3, "metric": "challenge_matches_completed"},
    {"key": "challenge_wins_3", "name": "Gauntlet Keeper", "description": "Win 3 completed challenge matches.", "reward_title": "Gauntlet Keeper", "reward_avatar_icon": "crown", "threshold": 3, "metric": "challenge_match_wins"},
]

achievement_definitions_by_key = {item["key"]: item for item in ACHIEVEMENT_DEFINITIONS}

coffee_achievement_keys = {
    "coffee_debt_1",
    "coffee_debt_10",
    "coffee_debt_50",
    "coffee_credit_1",
    "coffee_credit_10",
    "coffee_credit_50",
    "coffee_top_creditor",
    "coffee_chain_link",
}

reward_avatar_icon_codes = {item["reward_avatar_icon"] for item in ACHIEVEMENT_DEFINITIONS if item["reward_avatar_icon"]}

def achievement_avatar_code(achievement_key: str) -> str:
    return f"achievement:{achievement_key}"

def achievement_avatar_key(icon_name: str | None) -> str | None:
    if icon_name and icon_name.startswith("achievement:"):
        return icon_name.split(":", 1)[1]
    return None

valid_avatar_icons = {code for code, _ in BASE_AVATAR_CHOICES} | reward_avatar_icon_codes | {"uploaded", FORMER_EMPLOYEE_AVATAR_ICON}
