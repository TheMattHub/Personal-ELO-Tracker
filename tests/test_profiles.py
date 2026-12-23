"""Profiles, pictures and achievements."""

import io
import re
import runpy
import unittest

from elo_club.db import export_data_snapshot, get_db, import_data_snapshot
from elo_club.definitions import (
    ACHIEVEMENT_AVATAR_CHOICES,
    ACHIEVEMENT_DEFINITIONS,
    BASE_AVATAR_CHOICES,
    achievement_definitions_by_key,
)
from elo_club.locales import CATALOGUES
from elo_club.services.achievements import (
    evaluate_group_achievements,
    get_pending_achievement_unlocks,
    get_trophy_shelf,
)
from tests.test_foundations import ROOT, ClubTestCase

JPEG = b"\xff\xd8\xff"
PROFILE = {"name": "Owner", "tagline": "", "favorite_opening": "", "avatar_color": "#123456", "bio": ""}


class ProfileTestCase(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.owner, _ = self.register("Owner")
        self.create_group(self.owner)
        self.friend = self.join("Friend")

    def play(self, result="white", played_at="2026-05-01", group="club"):
        self.owner.post(
            f"/groups/{group}/matches",
            data={
                "game_type": "standard", "white_user_id": self.user_id("Owner"), "black_user_id": self.user_id("Friend"),
                "result": result, "played_at": played_at, "season_id": "", "opening_name": "", "opening_code": "",
                "pgn_text": "", "notes": "", "challenge_id": "",
            },
        )
        # Whoever did not report it confirms it, when the club asks for that.
        with self.app.app_context():
            db = get_db()
            db.execute("UPDATE matches SET confirmation_status = 'confirmed'")
            evaluate_group_achievements(db, 1)
            db.commit()

    def keys(self, name):
        return {row["achievement_key"] for row in self.query("SELECT achievement_key FROM user_achievements WHERE user_id = ?", (self.user_id(name),))}


class PictureTests(ProfileTestCase):
    def upload(self, data):
        return self.owner.post("/account", data={**PROFILE, "avatar_upload": (io.BytesIO(data), "avatar.jpg")}, follow_redirects=True)

    def picture_address(self, page):
        return re.search(r"/avatars/\d+\.jpg\?v=\w+", page.get_data(as_text=True)).group()

    def test_a_new_picture_gets_a_new_address(self):
        first = self.picture_address(self.upload(JPEG + b"one"))
        second = self.picture_address(self.upload(JPEG + b"two"))
        self.assertNotEqual(first, second)
        self.assertIn("immutable", self.owner.get(second).headers["Cache-Control"])
        self.assertIn("no-cache", self.owner.get(first).headers["Cache-Control"])

    def test_a_photo_can_be_deleted(self):
        self.upload(JPEG + b"one")
        self.owner.post("/account", data={**PROFILE, "avatar_icon": "uploaded", "remove_photo": "1"})
        user = self.query("SELECT * FROM users WHERE id = ?", (self.user_id("Owner"),))[0]
        self.assertEqual((user["avatar_icon"], user["avatar_upload_data"], user["avatar_version"]), ("initials", None, None))


class AchievementTests(ProfileTestCase):
    def test_new_metrics_count_days_and_opponents(self):
        for _ in range(3):
            self.play()
        self.assertLessEqual({"first_win", "streak_3", "day_3"}, self.keys("Owner"))
        self.assertLessEqual({"loss_first", "loss_streak_3", "day_3"}, self.keys("Friend"))
        self.assertNotIn("beaten_3", self.keys("Owner"))

    def test_celebration_shows_only_the_best_of_each_family(self):
        with self.app.app_context():
            db = get_db()
            for key in ("streak_3", "streak_5", "first_win"):
                db.execute("INSERT INTO user_achievements (user_id, group_id, achievement_key) VALUES (1, 1, ?)", (key,))
            self.assertEqual([item["key"] for item in get_pending_achievement_unlocks(db, 1)], ["streak_5", "first_win"])

    def test_only_earned_achievements_can_be_worn(self):
        self.play()
        self.owner.post("/account/wear", data={"achievement_key": "first_win", "as": "title"})
        self.owner.post("/account/wear", data={"achievement_key": "first_win", "as": "picture"})
        self.assertEqual(self.owner.post("/account/wear", data={"achievement_key": "wins_75"}).status_code, 404)
        self.assertEqual(self.owner.post("/account/wear", data={"achievement_key": "nonsense"}).status_code, 404)
        user = self.query("SELECT * FROM users WHERE id = 1")[0]
        self.assertEqual((user["selected_title"], user["avatar_icon"]), ("On the Board", "achievement:first_win"))
        self.assertEqual(self.query("SELECT 1 FROM user_achievements WHERE user_id = 1 AND is_seen = 0"), [])

    def test_shelf_keeps_failures_secret_and_others_goals_private(self):
        self.play()
        page = self.owner.get("/groups/club/members/1").get_data(as_text=True)
        self.assertIn("Getting Ideas", page)
        self.assertNotIn("Banana Peel", page)
        other = self.owner.get(f"/groups/club/members/{self.user_id('Friend')}").get_data(as_text=True)
        self.assertIn("Welcome to the Club", other)
        self.assertNotIn("Generous Host", other)
        self.assertNotIn("Hot Hand", other)

    def test_shelf_shows_progress_to_the_next_level(self):
        self.play()
        with self.app.test_request_context():
            shelf = get_trophy_shelf(get_db(), 1, 1, show_locked=True)
        wins = next(medal for medal in shelf["categories"][0]["medals"] if medal["shown"]["family"] == "wins")
        self.assertEqual(wins["upcoming"]["key"], "wins_10")
        self.assertEqual(wins["progress"], {"value": 1, "goal": 10, "percent": 10})

    def test_old_titles_are_renamed_on_import(self):
        with self.app.app_context():
            db = get_db()
            db.execute("UPDATE users SET selected_title = 'First Loss' WHERE id = 1")
            import_data_snapshot(db, export_data_snapshot(db))
            title = db.execute("SELECT selected_title FROM users WHERE id = 1").fetchone()["selected_title"]
        self.assertEqual(title, "Welcome to the Club")


class DefinitionTests(unittest.TestCase):
    def test_everything_is_translated(self):
        for language, messages in CATALOGUES.items():
            for item in ACHIEVEMENT_DEFINITIONS:
                for text in (item["name"], item["rule"], item["reward_title"]):
                    self.assertIn(text, messages, language)

    def test_keys_are_unique_and_icons_are_up_to_date(self):
        self.assertEqual(len(achievement_definitions_by_key), len(ACHIEVEMENT_DEFINITIONS))
        script = runpy.run_path(str(ROOT / "scripts" / "draw_icons.py"))
        drawings = script["drawings"]()
        expected = {f"avatar-{code}.svg" for code, _ in BASE_AVATAR_CHOICES + ACHIEVEMENT_AVATAR_CHOICES if code != "initials"}
        self.assertLessEqual(expected, set(drawings))
        for name, content in drawings.items():
            self.assertEqual((script["ICONS"] / name).read_text(encoding="utf-8"), content, f"run scripts/draw_icons.py: {name}")


if __name__ == "__main__":
    unittest.main()
