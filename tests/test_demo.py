"""The public demo: one-click clubs, what visitors cannot do, and what gets deleted."""

import re
from unittest import mock

from test_foundations import PASSWORD, ClubTestCase

from elo_club import create_app
from elo_club.db import create_backup, get_db
from elo_club.schema import TRACKED_TABLES
from elo_club.services import demo


class DemoTestCase(ClubTestCase):
    config = {"DEMO": True}

    def visitor(self):
        client = self.app.test_client()
        response = client.post("/demo", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return client, response.request.path.rsplit("/", 1)[1]

    def friend(self, slug, name="Fabio"):
        client = self.app.test_client()
        return client, client.post(f"/demo/join/{self.invite_path(slug).removeprefix('/invite/')}", data={"name": name})

    def expire(self, slug):
        with self.app.app_context():
            get_db().execute("UPDATE groups_workspace SET demo_expires_at = date('now') WHERE slug = ?", (slug,))
            get_db()._commit()

    def counts(self):
        return {table: self.query(f"SELECT COUNT(*) AS total FROM {table}")[0]["total"] for table in TRACKED_TABLES}


class DemoVisitTests(DemoTestCase):
    def test_one_click_opens_a_lively_club(self):
        self.assertIn("Try the demo", self.app.test_client().get("/").text)
        client, slug = self.visitor()
        page = client.get(f"/groups/{slug}").text
        self.assertIn("Rook Skywalker", page)
        self.assertIn("This is a demo.", page)
        for path in ("matches", "stats", "members", "coffee", "winners", "seasons", "tournaments", "challenges",
                     "suggestions", "teams", "pgn", "settings", "play", "confirmations", "head-to-head"):  # fmt: skip
            self.assertEqual(client.get(f"/groups/{slug}/{path}").status_code, 200, path)
        self.assertNotIn("demo.invalid", client.get(f"/groups/{slug}/members").text + client.get("/account").text)
        # Coming back leads to the same club, not to a second one.
        client.post("/demo")
        self.assertEqual(len(self.query("SELECT id FROM groups_workspace")), 1)

    def test_every_visitor_has_their_own_club(self):
        first, first_slug = self.visitor()
        second, second_slug = self.visitor()
        self.assertNotEqual(first_slug, second_slug)
        self.assertEqual(first.get(f"/groups/{second_slug}").status_code, 302)
        mine = {row["user_id"] for row in self.query("SELECT user_id FROM memberships WHERE group_id = 1")}
        theirs = {row["user_id"] for row in self.query("SELECT user_id FROM memberships WHERE group_id = 2")}
        self.assertFalse(mine & theirs)

    def test_visitor_can_log_a_game_and_play_on_the_board(self):
        client, slug = self.visitor()
        me, rook = self.user_id("Mystery Guest"), self.user_id("Rook Skywalker")
        client.post(f"/groups/{slug}/matches", data={"game_type": "standard", "white_user_id": me, "black_user_id": rook,
                                                     "result": "white", "played_at": "2030-01-01"})  # fmt: skip
        saved = self.query("SELECT * FROM matches ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual((saved["played_at"], saved["confirmation_status"]), ("2030-01-01", "confirmed"))
        response = client.post(f"/groups/{slug}/play", data={"mode": "shared", "opponent": rook, "color": "white", "clock": "none"})
        self.assertEqual(client.get(response.location).status_code, 200)

    def test_made_up_players_accept_challenges(self):
        client, slug = self.visitor()
        client.post(f"/groups/{slug}/challenges", data={"action": "create", "challenged_user_id": self.user_id("Sir Loin")})
        self.assertEqual(self.query("SELECT status FROM challenges ORDER BY id DESC")[0]["status"], "accepted")

    def test_a_friend_joins_with_only_a_name(self):
        self.register("Owner")
        _, slug = self.visitor()
        landing = self.app.test_client().get(self.invite_path(slug)).text
        self.assertIn('name="name"', landing)
        self.assertNotIn('type="email"', landing)
        friend, response = self.friend(slug)
        self.assertEqual(response.location, f"/groups/{slug}")
        self.assertIn("Fabio", friend.get(f"/groups/{slug}/members").text)
        # The normal registration page would ask for an email address.
        other = self.app.test_client()
        other.get(self.invite_path(slug))
        self.assertEqual(other.get("/register").location, self.invite_path(slug))

    def test_a_club_only_takes_so_many_people(self):
        _, slug = self.visitor()
        with mock.patch("elo_club.routes.demo.MAX_MEMBERS", 7):
            _, response = self.friend(slug)
        self.assertEqual(response.location, self.invite_path(slug))
        self.assertEqual(self.query("SELECT 1 FROM users WHERE name = 'Fabio'"), [])


class DemoSafetyTests(DemoTestCase):
    config = {"DEMO": True, "SETUP_CODE": "gambit"}

    def owner(self):
        client, _ = self.register("Owner", setup_code="gambit")
        return client

    def test_visitors_never_run_the_site(self):
        client, _ = self.visitor()
        self.app = self.make_app()
        self.assertEqual(self.query("SELECT 1 FROM users WHERE is_site_admin = 1"), [])
        self.assertEqual(client.get("/system/data").status_code, 302)
        # The owner can still set the site up after the first visitors came.
        self.assertIn("Create account", self.app.test_client().get("/").text)
        self.owner()
        self.assertEqual(self.query("SELECT name FROM users WHERE is_site_admin = 1")[0]["name"], "Owner")
        self.assertNotIn("Create account", self.app.test_client().get("/").text)

    def test_nobody_else_can_register(self):
        self.owner()
        self.register("Stranger")
        self.assertEqual(self.query("SELECT 1 FROM users WHERE name = 'Stranger'"), [])

    def test_typed_addresses_are_neither_stored_nor_looked_up(self):
        self.owner()
        client, slug = self.visitor()
        client.post(f"/groups/{slug}/matches", data={
            "game_type": "standard", "white_user_id": self.user_id("Mystery Guest"), "black_use_guest": "1",
            "black_guest_name": "Zoe", "black_guest_email": "owner@example.com", "result": "white", "played_at": "2030-01-01",
        })  # fmt: skip
        guest = self.query("SELECT * FROM users WHERE name = 'Zoe'")[0]
        self.assertTrue(guest["email"].endswith("@demo.invalid"))
        self.assertEqual(guest["is_guest"], 1)

    def test_visitors_cannot_upload_pictures(self):
        client, _ = self.visitor()
        self.assertNotIn("avatar_upload", client.get("/account").text)
        self.assertEqual(client.post("/account", data={"name": "x" * 70_000}).status_code, 413)

    def test_guests_stay_out_of_real_clubs(self):
        self.create_group(self.owner(), "real")
        client, _ = self.visitor()
        client.post("/groups/join", data=dict(zip(("slug", "invite_code"), self.invite_path("real").split("/")[2:])))
        self.assertEqual(len(self.query("SELECT 1 FROM memberships m JOIN groups_workspace g ON g.id = m.group_id WHERE g.slug = 'real'")), 1)

    def test_one_address_gets_a_few_clubs_a_day(self):
        for _ in range(demo.NEW_CLUBS_PER_ADDRESS):
            self.visitor()
        client = self.app.test_client()
        self.assertIn("All demo tables are taken", client.post("/demo", follow_redirects=True).text)
        elsewhere = client.post("/demo", environ_base={"REMOTE_ADDR": "198.51.100.7"})
        self.assertEqual(elsewhere.status_code, 302)
        self.assertEqual(len(self.query("SELECT id FROM groups_workspace")), demo.NEW_CLUBS_PER_ADDRESS + 1)

    def test_the_whole_demo_has_a_daily_limit(self):
        with mock.patch.object(demo, "NEW_CLUBS_PER_DAY", 1):
            self.visitor()
            response = self.app.test_client().post("/demo", environ_base={"REMOTE_ADDR": "198.51.100.7"}, follow_redirects=True)
        self.assertIn("All demo tables are taken", response.text)

    def test_heavy_use_is_stopped_but_not_for_the_owner(self):
        owner = self.owner()
        client, slug = self.visitor()
        with mock.patch.object(demo, "WRITES_PER_ADDRESS", 10):
            response = client.post(f"/groups/{slug}/challenges", data={"action": "accept", "challenge_id": 1})
            self.assertEqual(response.status_code, 429)
            self.assertIn("opens again tomorrow", response.text)
            self.assertEqual(client.get(f"/groups/{slug}").status_code, 200)
            self.assertEqual(owner.post("/language", data={"language": "it"}).status_code, 302)

    def test_a_second_club_goes_with_the_first(self):
        client, slug = self.visitor()
        with self.app.app_context():
            get_db().execute("UPDATE groups_workspace SET demo_expires_at = '2031-01-01' WHERE slug = ?", (slug,))
            get_db()._commit()
        for name in ("two", "three", "four"):
            self.create_group_named(client, name)
        dates = self.query("SELECT demo_expires_at AS day FROM groups_workspace")
        self.assertEqual([row["day"] for row in dates], ["2031-01-01"] * 3)

    def create_group_named(self, client, name):
        client.post("/groups/create", data={"name": name})


class DemoCleanUpTests(DemoTestCase):
    def test_clubs_last_thirty_days_and_leave_nothing_behind(self):
        owner, _ = self.register("Owner")
        self.create_group(owner, "real")
        before = self.counts()

        client, slug = self.visitor()
        day = self.query("SELECT demo_expires_at, date('now', '+30 days') AS expected FROM groups_workspace WHERE slug = ?", (slug,))[0]
        self.assertEqual(day["demo_expires_at"], day["expected"])
        friend, _ = self.friend(slug)
        me, rook = self.user_id("Mystery Guest"), self.user_id("Rook Skywalker")
        # A finished game on the board with a rematch, and a match with an extra player.
        board = client.post(f"/groups/{slug}/play", data={"mode": "shared", "opponent": rook, "color": "white", "clock": "none"}).location
        client.post(f"{board}/resign", data={"color": "black"})
        client.post(f"{board}/rematch")
        client.post(f"/groups/{slug}/matches", data={"game_type": "standard", "white_user_id": me, "black_use_guest": "1",
                                                     "black_guest_name": "Zoe", "result": "white", "played_at": "2030-01-01"})  # fmt: skip
        owner.post(owner.get(self.invite_path(slug)).location)
        self.assertEqual(len(self.query("SELECT 1 FROM live_games")), 2)
        self.assertIn("Zoe", owner.get(f"/groups/{slug}/members").text)

        tidy = self.app.test_client()
        self.assertEqual(tidy.post("/demo/tidy").json, {"deleted": 0})
        self.expire(slug)
        self.assertEqual(tidy.post("/demo/tidy").json, {"deleted": 1})
        self.assertEqual(self.counts(), before)
        self.assertEqual(owner.get("/groups/real").status_code, 200)
        for gone in (client, friend):
            self.assertIn("Try the demo", gone.get("/").text)

    def test_every_foreign_key_has_an_index(self):
        """Without one, each deleted row makes SQLite read a whole table."""
        for table in TRACKED_TABLES:
            indexed = {
                self.query(f"PRAGMA index_info({index['name']})")[0]["name"]
                for index in self.query(f"PRAGMA index_list({table})")
            }
            used = {key["from"] for key in self.query(f"PRAGMA foreign_key_list({table})")}
            self.assertEqual(used - indexed, set(), table)

    def test_ending_the_demo_deletes_the_club_at_once(self):
        _, other_slug = self.visitor()
        before = self.counts()
        client, _ = self.visitor()
        self.assertIn("Demo over", client.post("/demo/end", follow_redirects=True).text)
        self.assertEqual(self.counts(), before)
        self.assertEqual(self.query("SELECT slug FROM groups_workspace")[0]["slug"], other_slug)

    def test_a_friend_who_leaves_does_not_end_the_club(self):
        _, slug = self.visitor()
        friend, _ = self.friend(slug)
        friend.post("/demo/end")
        self.assertEqual(len(self.query("SELECT 1 FROM groups_workspace")), 1)

    def test_visitors_are_not_copied_into_backups(self):
        self.visitor()
        self.assertEqual(self.query("SELECT 1 FROM backups"), [])
        with self.app.app_context():
            create_backup(get_db(), "import")
            get_db().execute("UPDATE backups SET day = date('now', '-30 days')")
            get_db().commit()
        self.app.test_client().post("/demo/tidy")
        self.assertEqual(self.query("SELECT 1 FROM backups"), [])


class WithoutDemoTests(ClubTestCase):
    def test_a_normal_install_has_no_demo_and_deletes_nothing(self):
        client, _ = self.register("Owner")
        self.create_group(client)
        with self.app.app_context():
            # Even with a date, which a file exported from a demo could carry.
            get_db().execute("UPDATE groups_workspace SET demo_expires_at = '2020-01-01'")
            get_db()._commit()
        self.app = create_app({**self.app.config, "SECRET_KEY": None})
        for path in ("/demo", "/demo/tidy", "/demo/end", "/demo/join/club/x"):
            self.assertEqual(client.post(path).status_code, 404, path)
        self.assertEqual(len(self.query("SELECT 1 FROM groups_workspace")), 1)
        self.assertIsNone(re.search("demo", self.app.test_client().get("/").text, re.IGNORECASE))
        self.assertTrue(client.post("/login", data={"email": "owner@example.com", "password": PASSWORD}))
