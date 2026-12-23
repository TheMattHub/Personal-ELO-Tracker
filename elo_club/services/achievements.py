from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from ..definitions import (
    ACHIEVEMENT_AVATAR_CHOICES,
    ACHIEVEMENT_BACKFILL_KEY,
    ACHIEVEMENT_CATEGORIES,
    ACHIEVEMENT_DEFINITIONS,
    TIER_NAMES,
    achievement_avatar_code,
    achievement_definitions_by_key,
)
from ..presentation import (
    achievement_reward_asset,
    avatar_asset,
    match_side_player_ids,
    row_value,
    tr,
)

# Numbers that only say yes or no, so "0 / 1" would not help anyone.
YES_OR_NO_METRICS = {
    "two_color_mastery",
    "is_top_creditor",
    "coffee_chain_links",
    "survived_standard_loss_streak",
    "comeback_after_loss_streak",
}


def get_unlocked_achievements_for_user(db, user_id: int, group_id: int | None = None):
    group_filter = "AND ua.group_id = ?" if group_id is not None else ""
    params = (user_id, group_id) if group_id is not None else (user_id,)
    rows = db.execute(
        f"""
        SELECT ua.*, g.name AS group_name
        FROM user_achievements ua
        LEFT JOIN groups_workspace g ON g.id = ua.group_id
        WHERE ua.user_id = ?
          {group_filter}
        ORDER BY ua.unlocked_at DESC, ua.id DESC
        """,
        params,
    ).fetchall()
    results = []
    for row in rows:
        definition = achievement_definitions_by_key.get(row["achievement_key"])
        if definition is None:
            continue
        item = dict(row)
        item["name"] = definition["name"]
        item["description"] = definition["description"]
        item["reward_title"] = definition["reward_title"]
        item["reward_avatar_icon"] = definition["reward_avatar_icon"]
        results.append(item)
    return results


def get_unlocked_reward_choices(db, user_id: int, group_id: int | None = None) -> tuple[list[str], list[dict[str, str]]]:
    unlocked = get_unlocked_achievements_for_user(db, user_id, group_id)
    titles = []
    seen_titles = set()
    icons: list[dict[str, str]] = []
    seen_icons = set()
    for item in unlocked:
        reward_title = item.get("reward_title")
        reward_icon = item.get("reward_avatar_icon")
        if reward_title and reward_title not in seen_titles:
            seen_titles.add(reward_title)
            titles.append(reward_title)
        achievement_key = item["achievement_key"]
        achievement_code = achievement_avatar_code(achievement_key)
        if achievement_code not in seen_icons:
            seen_icons.add(achievement_code)
            icons.append(
                {
                    "code": achievement_code,
                    "label": item["name"],
                    "asset": achievement_reward_asset(achievement_key, reward_icon),
                }
            )
        if reward_icon and reward_icon not in seen_icons:
            seen_icons.add(reward_icon)
            label = next((label for code, label in ACHIEVEMENT_AVATAR_CHOICES if code == reward_icon), reward_icon.title())
            icons.append({"code": reward_icon, "label": label, "asset": avatar_asset(reward_icon)})
    return titles, icons


def get_locked_avatar_choices(unlocked_codes: set[str]) -> list[dict[str, str]]:
    """Avatars that are still to be won, each with the easiest way to get it."""
    choices = []
    for code, label in ACHIEVEMENT_AVATAR_CHOICES:
        if code in unlocked_codes:
            continue
        ways = [item for item in ACHIEVEMENT_DEFINITIONS if item["reward_avatar_icon"] == code]
        easiest = min(ways, key=lambda item: item["tier"])
        choices.append({"label": label, "asset": avatar_asset(code), "rule": achievement_rule(easiest)})
    return choices


def achievement_rule(definition: dict) -> str:
    return tr(definition["rule"], count=definition["threshold"])


def _highest_levels(definitions) -> list[dict]:
    """Keep only the best level of every family."""
    best: dict[str, dict] = {}
    for definition in definitions:
        current = best.get(definition["family"])
        if current is None or definition["level"] > current["level"]:
            best[definition["family"]] = definition
    return list(best.values())


def get_pending_achievement_unlocks(db, user_id: int) -> list[dict]:
    """New achievements to celebrate: best first, then newest, one per family."""
    rows = db.execute(
        "SELECT achievement_key FROM user_achievements WHERE user_id = ? AND is_seen = 0 ORDER BY id DESC",
        (user_id,),
    ).fetchall()
    known = [achievement_definitions_by_key[row["achievement_key"]] for row in rows if row["achievement_key"] in achievement_definitions_by_key]
    return sorted(_highest_levels(known), key=lambda item: -item["tier"])


def get_group_achievement_icons_by_user(db, group_id: int, allowed_keys: set[str] | None = None) -> dict[int, list[dict[str, str]]]:
    """Medals per player, only the best of each family."""
    rows = db.execute(
        "SELECT user_id, achievement_key FROM user_achievements WHERE group_id = ? ORDER BY unlocked_at, id",
        (group_id,),
    ).fetchall()
    earned: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        definition = achievement_definitions_by_key.get(row["achievement_key"])
        if definition and (allowed_keys is None or definition["key"] in allowed_keys):
            earned[row["user_id"]].append(definition)
    return {
        user_id: [
            {"key": item["key"], "name": tr(item["name"]), "asset": achievement_reward_asset(item["key"])}
            for item in _highest_levels(definitions)
        ]
        for user_id, definitions in earned.items()
    }


def get_trophy_shelf(db, user_id: int, group_id: int | None = None, *, show_locked: bool) -> dict:
    """Everything the trophy shelf shows: one medal per family, by category.

    With ``group_id`` it covers that group only, because a profile must not tell one
    group what somebody did in another. Without it, it covers all of the player's groups.
    ``show_locked`` adds what is still to be won, for the player's own eyes.
    """
    group_filter = "AND group_id = ?" if group_id is not None else ""
    dates = {
        row["achievement_key"]: row["unlocked_at"][:10]
        for row in db.execute(
            f"SELECT achievement_key, unlocked_at FROM user_achievements WHERE user_id = ? {group_filter}",
            (user_id, group_id) if group_id is not None else (user_id,),
        ).fetchall()
    }
    metrics: dict[str, int] = defaultdict(int)
    if show_locked:
        group_ids = [group_id] if group_id is not None else [
            row["group_id"]
            for row in db.execute("SELECT group_id FROM memberships WHERE user_id = ? AND is_active = 1", (user_id,)).fetchall()
        ]
        for each_group in group_ids:
            for metric, value in build_user_achievement_stats(db, each_group).get(user_id, {}).items():
                if metric not in {"user_id", "name"}:
                    metrics[metric] = max(metrics[metric], value)
    owners: dict[str, int] = {}
    if group_id is not None:
        owners = {
            row["achievement_key"]: row["total"]
            for row in db.execute(
                """
                SELECT ua.achievement_key, COUNT(*) AS total
                FROM user_achievements ua
                JOIN memberships m ON m.user_id = ua.user_id AND m.group_id = ua.group_id AND m.is_active = 1
                WHERE ua.group_id = ?
                GROUP BY ua.achievement_key
                """,
                (group_id,),
            ).fetchall()
        }

    families: dict[str, list[dict]] = {}
    for definition in ACHIEVEMENT_DEFINITIONS:
        families.setdefault(definition["family"], []).append(definition)

    categories = []
    for code, name, blurb in ACHIEVEMENT_CATEGORIES:
        medals = []
        in_category = [levels for levels in families.values() if levels[0]["category"] == code]
        for levels in in_category:
            earned = [item for item in levels if item["key"] in dates]
            if not earned and not show_locked:
                continue
            medals.append(_shelf_medal(levels, earned, dates, metrics if show_locked else None, owners))
        medals.sort(key=lambda medal: not medal["is_earned"])
        categories.append(
            {
                "code": code,
                "name": name,
                "blurb": blurb,
                "medals": medals,
                "earned": sum(medal["is_earned"] for medal in medals),
                "total": len(in_category),
            }
        )
    earned_medals = [medal for category in categories for medal in category["medals"] if medal["is_earned"]]
    return {
        "categories": categories,
        "earned": len(earned_medals),
        "total": len(families),
        "best": sorted(earned_medals, key=lambda medal: -medal["shown"]["tier"])[:3],
    }


def _shelf_medal(levels: list[dict], earned: list[dict], dates: dict, metrics: dict | None, owners: dict) -> dict:
    shown = earned[-1] if earned else levels[0]
    is_secret = not earned and shown["category"] == "oops"
    upcoming = next((item for item in levels if item["level"] > (earned[-1]["level"] if earned else 0)), None)
    progress = None
    if metrics is not None and upcoming and not is_secret and upcoming["metric"] not in YES_OR_NO_METRICS:
        value = min(int(metrics[upcoming["metric"]]), upcoming["threshold"])
        progress = {"value": value, "goal": upcoming["threshold"], "percent": round(100 * value / upcoming["threshold"])}
    return {
        "shown": shown,
        "asset": achievement_reward_asset(shown["key"]),
        "tier_name": TIER_NAMES[shown["tier"]],
        "is_earned": bool(earned),
        "is_secret": is_secret,
        "date": dates.get(shown["key"]),
        "owners": owners.get(shown["key"], 0),
        "upcoming": upcoming if metrics is not None and not is_secret else None,
        "upcoming_rule": achievement_rule(upcoming) if upcoming else None,
        "progress": progress,
        "levels": [
            {"name": item["name"], "rule": achievement_rule(item), "tier": item["tier"], "is_earned": item in earned}
            for item in levels
        ],
    }


def empty_achievement_stats(user_id: int, name: str = "") -> dict:
    return {
        "user_id": user_id,
        "name": name,
        "total_games": 0,
        "standard_games": 0,
        "standard_wins": 0,
        "standard_losses": 0,
        "standard_draws": 0,
        "white_standard_wins": 0,
        "black_standard_wins": 0,
        "team_games": 0,
        "team_wins": 0,
        "best_upset_gap": 0,
        "worst_upset_loss_gap": 0,
        "max_standard_win_streak": 0,
        "max_standard_loss_streak": 0,
        "survived_standard_loss_streak": 0,
        "comeback_after_loss_streak": 0,
        "max_standard_losses_vs_same_opponent": 0,
        "unique_openings": set(),
        "opponents_beaten": set(),
        "max_games_in_a_day": 0,
        "coffee_credited": 0,
        "coffee_owed": 0,
        "is_top_creditor": 0,
        "coffee_chain_links": 0,
        "peak_standard_rating": 0,
        "season_podiums": 0,
        "seasons_won": 0,
        "challenges_sent": 0,
        "suggestion_challenges_sent": 0,
        "challenge_matches_completed": 0,
        "challenge_match_wins": 0,
        "_current_standard_streak": 0,
        "_current_standard_loss_streak": 0,
        "_awaiting_loss_streak_survival": 0,
        "_losses_by_opponent": defaultdict(int),
        "_games_by_day": defaultdict(int),
    }


def build_user_achievement_stats(db, group_id: int) -> dict[int, dict]:
    member_rows = db.execute(
        """
        SELECT DISTINCT u.id, u.name
        FROM users u
        LEFT JOIN memberships m ON m.user_id = u.id AND m.group_id = ? AND m.is_active = 1
        LEFT JOIN matches mt ON mt.group_id = ? AND mt.deleted_at IS NULL AND mt.confirmation_status = 'confirmed'
             AND (mt.white_user_id = u.id OR mt.black_user_id = u.id OR mt.white_partner_user_id = u.id OR mt.black_partner_user_id = u.id)
        WHERE m.id IS NOT NULL OR mt.id IS NOT NULL
        """,
        (group_id, group_id),
    ).fetchall()
    stats_by_user = {row["id"]: empty_achievement_stats(row["id"], row["name"]) for row in member_rows}
    group_row = db.execute("SELECT starting_rating FROM groups_workspace WHERE id = ?", (group_id,)).fetchone()
    starting_rating = group_row["starting_rating"] if group_row else 1200

    rating_rows = db.execute(
        """
        SELECT rh.match_id, rh.user_id, rh.ladder_type, rh.rating_before, rh.rating_after
        FROM rating_history rh
        JOIN matches m ON m.id = rh.match_id
        WHERE rh.group_id = ? AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
        ORDER BY m.played_at, m.id, rh.id
        """,
        (group_id,),
    ).fetchall()
    rating_before = {
        (row["match_id"], row["user_id"], row["ladder_type"]): row["rating_before"]
        for row in rating_rows
    }
    for row in rating_rows:
        if row["ladder_type"] == "standard":
            stats = stats_by_user.setdefault(row["user_id"], empty_achievement_stats(row["user_id"]))
            stats["peak_standard_rating"] = max(stats["peak_standard_rating"], row["rating_after"])

    match_rows = db.execute(
        """
        SELECT *
        FROM matches
        WHERE group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        ORDER BY played_at, id
        """,
        (group_id,),
    ).fetchall()
    for match in match_rows:
        for user_id in match_side_player_ids(match, "white") + match_side_player_ids(match, "black"):
            stats = stats_by_user.setdefault(user_id, empty_achievement_stats(user_id))
            stats["_games_by_day"][match["played_at"][:10]] += 1
        if match["game_type"] == "standard":
            participants = [match["white_user_id"], match["black_user_id"]]
            for user_id in participants:
                stats_by_user.setdefault(user_id, empty_achievement_stats(user_id))
                if stats_by_user[user_id]["_awaiting_loss_streak_survival"]:
                    stats_by_user[user_id]["survived_standard_loss_streak"] = 1
                    stats_by_user[user_id]["_awaiting_loss_streak_survival"] = 0
                stats_by_user[user_id]["total_games"] += 1
                stats_by_user[user_id]["standard_games"] += 1
            if match["opening_name"] or match["opening_code"]:
                opening_key = (match["opening_name"] or match["opening_code"] or "").strip().lower()
                if opening_key:
                    for user_id in participants:
                        stats_by_user[user_id]["unique_openings"].add(opening_key)
            if match["result"] == "draw":
                for user_id in participants:
                    stats_by_user[user_id]["standard_draws"] += 1
                    stats_by_user[user_id]["_current_standard_streak"] = 0
                    stats_by_user[user_id]["_current_standard_loss_streak"] = 0
            else:
                winner_id = match["white_user_id"] if match["result"] == "white" else match["black_user_id"]
                loser_id = match["black_user_id"] if match["result"] == "white" else match["white_user_id"]
                winner_stats = stats_by_user[winner_id]
                loser_stats = stats_by_user[loser_id]
                if winner_stats["_current_standard_loss_streak"] >= 2:
                    winner_stats["comeback_after_loss_streak"] = 1
                winner_stats["standard_wins"] += 1
                winner_stats["opponents_beaten"].add(loser_id)
                winner_stats["_current_standard_streak"] += 1
                winner_stats["_current_standard_loss_streak"] = 0
                winner_stats["max_standard_win_streak"] = max(
                    winner_stats["max_standard_win_streak"], winner_stats["_current_standard_streak"]
                )
                if winner_id == match["white_user_id"]:
                    winner_stats["white_standard_wins"] += 1
                else:
                    winner_stats["black_standard_wins"] += 1
                loser_stats["standard_losses"] += 1
                loser_stats["_current_standard_streak"] = 0
                loser_stats["_current_standard_loss_streak"] += 1
                loser_stats["max_standard_loss_streak"] = max(
                    loser_stats["max_standard_loss_streak"], loser_stats["_current_standard_loss_streak"]
                )
                if loser_stats["_current_standard_loss_streak"] >= 3:
                    loser_stats["_awaiting_loss_streak_survival"] = 1
                opponent_losses = loser_stats["_losses_by_opponent"]
                opponent_losses[winner_id] += 1
                loser_stats["max_standard_losses_vs_same_opponent"] = max(
                    loser_stats["max_standard_losses_vs_same_opponent"], opponent_losses[winner_id]
                )
                winner_before = rating_before.get((match["id"], winner_id, "standard"), starting_rating)
                loser_before = rating_before.get((match["id"], loser_id, "standard"), starting_rating)
                winner_stats["best_upset_gap"] = max(winner_stats["best_upset_gap"], max(0, loser_before - winner_before))
                loser_stats["worst_upset_loss_gap"] = max(
                    loser_stats["worst_upset_loss_gap"], max(0, loser_before - winner_before)
                )
        else:
            white_ids = match_side_player_ids(match, "white")
            black_ids = match_side_player_ids(match, "black")
            for user_id in white_ids + black_ids:
                stats_by_user.setdefault(user_id, empty_achievement_stats(user_id))
                stats_by_user[user_id]["total_games"] += 1
                stats_by_user[user_id]["team_games"] += 1
            if match["result"] == "white":
                for user_id in white_ids:
                    stats_by_user[user_id]["team_wins"] += 1
            elif match["result"] == "black":
                for user_id in black_ids:
                    stats_by_user[user_id]["team_wins"] += 1

    coffee_rows = db.execute(
        """
        SELECT creditor_user_id AS user_id, SUM(amount) AS total
        FROM coffee_ledger
        WHERE group_id = ?
        GROUP BY creditor_user_id
        """,
        (group_id,),
    ).fetchall()
    for row in coffee_rows:
        stats_by_user.setdefault(row["user_id"], empty_achievement_stats(row["user_id"]))
        stats_by_user[row["user_id"]]["coffee_credited"] = row["total"] or 0

    coffee_debt_rows = db.execute(
        """
        SELECT debtor_user_id AS user_id, SUM(amount) AS total
        FROM coffee_ledger
        WHERE group_id = ?
        GROUP BY debtor_user_id
        """,
        (group_id,),
    ).fetchall()
    for row in coffee_debt_rows:
        stats_by_user.setdefault(row["user_id"], empty_achievement_stats(row["user_id"]))
        stats_by_user[row["user_id"]]["coffee_owed"] = row["total"] or 0

    open_balance_rows = db.execute(
        """
        SELECT u.id AS user_id,
               SUM(CASE WHEN c.creditor_user_id = u.id AND c.is_settled = 0 THEN c.amount ELSE 0 END) AS open_credit,
               SUM(CASE WHEN c.debtor_user_id = u.id AND c.is_settled = 0 THEN c.amount ELSE 0 END) AS open_debt
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        LEFT JOIN coffee_ledger c ON c.group_id = m.group_id
        WHERE m.group_id = ? AND m.is_active = 1
        GROUP BY u.id
        """,
        (group_id,),
    ).fetchall()
    top_positive_balance = max(
        (
            (row["open_credit"] or 0) - (row["open_debt"] or 0)
            for row in open_balance_rows
        ),
        default=0,
    )
    for row in open_balance_rows:
        stats_by_user.setdefault(row["user_id"], empty_achievement_stats(row["user_id"]))
        open_credit = int(row["open_credit"] or 0)
        open_debt = int(row["open_debt"] or 0)
        net_open = open_credit - open_debt
        stats_by_user[row["user_id"]]["coffee_chain_links"] = int(open_credit > 0 and open_debt > 0)
        stats_by_user[row["user_id"]]["is_top_creditor"] = int(top_positive_balance > 0 and net_open == top_positive_balance)

    challenge_rows = db.execute(
        """
        SELECT *
        FROM challenges
        WHERE group_id = ?
        """,
        (group_id,),
    ).fetchall()
    for challenge in challenge_rows:
        stats_by_user.setdefault(challenge["challenger_user_id"], empty_achievement_stats(challenge["challenger_user_id"]))
        stats_by_user[challenge["challenger_user_id"]]["challenges_sent"] += 1
        if row_value(challenge, "source") == "suggestion":
            stats_by_user[challenge["challenger_user_id"]]["suggestion_challenges_sent"] += 1
        if challenge["status"] != "completed" or not challenge["match_id"]:
            continue
        match = db.execute(
            "SELECT * FROM matches WHERE id = ? AND group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'",
            (challenge["match_id"], group_id),
        ).fetchone()
        if match is None:
            continue
        participants = [challenge["challenger_user_id"], challenge["challenged_user_id"]]
        for user_id in participants:
            stats_by_user.setdefault(user_id, empty_achievement_stats(user_id))
            stats_by_user[user_id]["challenge_matches_completed"] += 1
        if match["result"] == "draw":
            continue
        winner_id = match["white_user_id"] if match["result"] == "white" else match["black_user_id"]
        if winner_id in participants:
            stats_by_user[winner_id]["challenge_match_wins"] += 1

    closed_seasons = db.execute(
        "SELECT id FROM seasons WHERE group_id = ? AND is_active = 0 ORDER BY start_date, id",
        (group_id,),
    ).fetchall()
    for season in closed_seasons:
        final_rows = db.execute(
            """
            WITH final_rankings AS (
                SELECT rh.user_id, rh.rating_after,
                       ROW_NUMBER() OVER (
                           PARTITION BY rh.user_id
                           ORDER BY m.played_at DESC, m.id DESC, rh.id DESC
                       ) AS rn
                FROM rating_history rh
                JOIN matches m ON m.id = rh.match_id
                WHERE rh.group_id = ? AND rh.season_id = ? AND rh.ladder_type = 'standard'
                  AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
            )
            SELECT user_id, rating_after
            FROM final_rankings
            WHERE rn = 1
            ORDER BY rating_after DESC, user_id ASC
            """,
            (group_id, season["id"]),
        ).fetchall()
        if not final_rows:
            continue
        for position, row in enumerate(final_rows[:3], start=1):
            stats_by_user.setdefault(row["user_id"], empty_achievement_stats(row["user_id"]))
            stats_by_user[row["user_id"]]["season_podiums"] += 1
            if position == 1:
                stats_by_user[row["user_id"]]["seasons_won"] += 1

    for stats in stats_by_user.values():
        stats["peak_standard_rating"] = stats["peak_standard_rating"] or starting_rating
        stats["unique_openings"] = len(stats["unique_openings"])
        stats["opponents_beaten"] = len(stats["opponents_beaten"])
        stats["max_games_in_a_day"] = max(stats.pop("_games_by_day").values(), default=0)
        stats["two_color_mastery"] = int(
            stats["white_standard_wins"] >= 3 and stats["black_standard_wins"] >= 3
        )
        stats.pop("_current_standard_streak", None)
        stats.pop("_current_standard_loss_streak", None)
        stats.pop("_awaiting_loss_streak_survival", None)
        stats.pop("_losses_by_opponent", None)
    return stats_by_user


def evaluate_group_achievements(
    db,
    group_id: int,
    *,
    source_match_id: int | None = None,
    mark_seen: bool = False,
) -> list[int]:
    stats_by_user = build_user_achievement_stats(db, group_id)
    already_unlocked = {
        (row["user_id"], row["achievement_key"])
        for row in db.execute(
            """
            SELECT user_id, achievement_key FROM user_achievements
            WHERE user_id IN (SELECT user_id FROM memberships WHERE group_id = ?)
            """,
            (group_id,),
        ).fetchall()
    }
    unlocked_ids: list[int] = []
    for user_id, stats in stats_by_user.items():
        for definition in ACHIEVEMENT_DEFINITIONS:
            if (user_id, definition["key"]) in already_unlocked:
                continue
            if stats.get(definition["metric"], 0) < definition["threshold"]:
                continue
            unlocked_ids.append(
                db.insert_and_get_id(
                    """
                    INSERT INTO user_achievements (user_id, group_id, achievement_key, source_match_id, is_seen)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, group_id, definition["key"], source_match_id, int(mark_seen)),
                )
            )
    return unlocked_ids


def backfill_achievements_once(db) -> None:
    already_ran = db.execute("SELECT value FROM app_meta WHERE key = ?", (ACHIEVEMENT_BACKFILL_KEY,)).fetchone()
    if already_ran:
        return
    group_rows = db.execute("SELECT id FROM groups_workspace ORDER BY id").fetchall()
    for row in group_rows:
        evaluate_group_achievements(db, row["id"], mark_seen=True)
    db.execute(
        """
        INSERT INTO app_meta (key, value, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
        """,
        (ACHIEVEMENT_BACKFILL_KEY, datetime.now(timezone.utc).isoformat()),
    )
    db.commit()
