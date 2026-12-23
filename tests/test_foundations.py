"""Access rules, data safety, invites, tournaments and translations."""

import ast
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from elo_club import create_app
from elo_club.db import export_data_snapshot, get_db, import_data_snapshot
from elo_club.definitions import ACHIEVEMENT_DEFINITIONS, BOARD_MODES
from elo_club.elo import recalculate_group_ratings
from elo_club.locales import CATALOGUES
from elo_club.services.bots import BOTS
from elo_club.services.tournaments import (
    first_knockout_round,
    round_robin_rounds,
    swiss_pairings,
)

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "password123"


class ClubTestCase(unittest.TestCase):
    config = {}

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="elo-test-", ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.app = self.make_app()

    def make_app(self, **config):
        return create_app(
            {
                "TESTING": True,
                "DATABASE": f"{self.folder.name}/club.sqlite3",
                "MAIL_OUTBOX": f"{self.folder.name}/outbox.log",
                "SMTP_HOST": "",
                "MAIL_SENDER": "",
                **self.config,
                **config,
            }
        )

    def query(self, sql, params=()):
        with self.app.app_context():
            return get_db().execute(sql, params).fetchall()

    def register(self, name, client=None, **extra):
        client = client or self.app.test_client()
        email = f"{name.lower()}@example.com"
        response = client.post(
            "/register", data={"name": name, "email": email, "password": PASSWORD, **extra}, follow_redirects=True
        )
        return client, response

    def create_group(self, client, slug="club"):
        client.post(
            "/groups/create",
            data={"name": slug.title(), "slug": slug, "description": "", "company_domain": "",
                  "starting_rating": "1200", "default_k_factor": "24"},
        )
        return self.query("SELECT * FROM groups_workspace WHERE slug = ?", (slug,))[0]

    def invite_path(self, slug="club"):
        code = self.query("SELECT invite_code FROM groups_workspace WHERE slug = ?", (slug,))[0]["invite_code"]
        return f"/invite/{slug}/{code}"

    def join(self, name, slug="club"):
        client = self.app.test_client()
        client.get(self.invite_path(slug))
        self.register(name, client)
        return client

    def user_id(self, name):
        return self.query("SELECT id FROM users WHERE name = ?", (name,))[0]["id"]


class RequestProtectionTests(ClubTestCase):
    def test_cross_site_writes_are_refused(self):
        client, _ = self.register("Owner")
        for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "null"}):
            self.assertEqual(client.post("/groups/create", data={}, headers=headers).status_code, 403)
        same = client.post("/language", data={"language": "it"}, headers={"Origin": "http://localhost"})
        self.assertEqual(same.status_code, 302)

    def test_language_switch_cannot_redirect_to_another_site(self):
        client = self.app.test_client()
        for target in ("//evil.example", "/\\evil.example", "https://evil.example", "/\t/evil.example"):
            response = client.post("/language", data={"language": "it", "next_url": target})
            self.assertEqual(response.location, "/")

    def test_pages_carry_security_headers(self):
        response = self.app.test_client().get("/")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.assertNotIn("script-src", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        for path in (ROOT / "elo_club" / "templates").rglob("*.html"):
            self.assertIsNone(re.search(r"\son\w+=", path.read_text(encoding="utf-8")), f"inline handler in {path.name}")

    def test_repeated_wrong_passwords_are_slowed_down(self):
        self.register("Owner")
        client = self.app.test_client()
        data = {"email": "owner@example.com", "password": "wrong-password"}
        for _ in range(8):
            self.assertEqual(client.post("/login", data=data).status_code, 200)
        self.assertEqual(client.post("/login", data={**data, "password": PASSWORD}).status_code, 429)

    def test_text_in_a_number_field_is_not_a_crash(self):
        client, _ = self.register("Owner")
        response = client.post("/groups/create", data={
            "name": "A", "slug": "a", "description": "", "company_domain": "", "starting_rating": "lots"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.query("SELECT * FROM groups_workspace"), [])


class AccountTests(ClubTestCase):
    def test_password_change_signs_out_other_devices(self):
        phone, _ = self.register("Owner")
        laptop = self.app.test_client()
        laptop.post("/login", data={"email": "owner@example.com", "password": PASSWORD})
        self.assertEqual(laptop.get("/account").status_code, 200)
        phone.post("/account/password", data={"current_password": PASSWORD, "new_password": "new-password"})
        self.assertEqual(phone.get("/account").status_code, 200)
        self.assertEqual(laptop.get("/account").status_code, 302)

    def test_reset_link_works_once(self):
        admin, _ = self.register("Admin")
        self.register("Bob")
        page = admin.post("/system/data", data={"action": "reset_password", "email": "bob@example.com"}).get_data(as_text=True)
        path = re.search(r"/reset/[\w-]+", page)[0]
        bob = self.app.test_client()
        self.assertEqual(bob.get(path).status_code, 200)
        bob.post(path, data={"password": "brand-new-one"})
        self.assertEqual(bob.get("/account").status_code, 200)
        self.assertEqual(self.app.test_client().get(path).location, "/login")

    def test_owning_a_group_does_not_give_access_to_everyones_data(self):
        self.register("Admin")
        client, _ = self.register("Stranger")
        self.create_group(client, "mine")
        self.assertEqual(client.get("/system/data").status_code, 302)
        self.assertEqual(client.get("/system/data/export.json").status_code, 302)
        self.assertEqual(client.post("/system/data", data={"action": "reset_password", "email": "admin@example.com"}).status_code, 302)

    def test_guest_history_needs_an_invite_to_claim(self):
        owner, _ = self.register("Owner")
        self.create_group(owner)
        owner.post("/groups/club/matches", data={
            "game_type": "standard", "white_user_id": "1", "black_use_guest": "1",
            "black_guest_email": "guest@example.com", "result": "white", "played_at": "2026-05-01"})
        self.assertEqual(self.query("SELECT is_placeholder FROM users WHERE email = 'guest@example.com'")[0]["is_placeholder"], 1)
        _, thief = self.register("Guest")
        self.assertIn(b"Someone already logged games", thief.data)
        self.join("Guest")
        self.assertEqual(self.query("SELECT is_placeholder FROM users WHERE email = 'guest@example.com'")[0]["is_placeholder"], 0)

    def test_avatar_upload_accepts_only_small_pictures(self):
        client, _ = self.register("Owner")
        form = {"name": "Owner", "tagline": "", "favorite_opening": "", "avatar_color": "red;position:fixed", "bio": ""}
        for data in (b"<svg onload=alert(1)>", b"\xff\xd8\xff" + b"x" * 400_000):
            client.post("/account", data={**form, "avatar_upload": (io.BytesIO(data), "a.jpg")})
        self.assertIsNone(self.query("SELECT avatar_upload_data FROM users")[0]["avatar_upload_data"])
        client.post("/account", data={**form, "avatar_upload": (io.BytesIO(b"\xff\xd8\xffok"), "a.jpg")})
        user = self.query("SELECT * FROM users")[0]
        self.assertEqual((user["avatar_upload_format"], user["avatar_color"]), ("image/jpeg", "#b5472f"))
        self.assertEqual(self.app.test_client().get("/avatars/1.jpg").status_code, 302)
        self.create_group(client)
        self.assertEqual(self.join("Friend").get("/avatars/1.jpg").status_code, 200)
        self.assertEqual(self.register("Stranger")[0].get("/avatars/1.jpg").status_code, 404)


class HostedTests(ClubTestCase):
    config = {"HOSTED": True, "OPEN_REGISTRATION": False, "PUBLIC_URL": "https://elo.test", "SETUP_CODE": "gambit"}

    def make_app(self, **config):
        app = super().make_app(**config)
        app.config["SESSION_COOKIE_SECURE"] = False
        return app

    def test_setup_code_guards_the_first_account(self):
        _, page = self.register("Intruder", setup_code="guess")
        self.assertIn(b"setup code is not right", page.data)
        self.register("Matteo", setup_code="gambit")
        self.assertEqual(self.query("SELECT name, is_site_admin FROM users"), [{"name": "Matteo", "is_site_admin": 1}])

    def test_missing_setup_code_keeps_a_public_site_closed(self):
        self.app = self.make_app(SETUP_CODE="")
        _, page = self.register("Intruder")
        self.assertIn(b"not set up yet", page.data)
        self.assertEqual(self.query("SELECT * FROM users"), [])

    def test_only_invited_people_can_register_and_links_use_the_public_address(self):
        owner, _ = self.register("Matteo", setup_code="gambit")
        self.create_group(owner)
        self.assertIn(b"https://elo.test/invite/club/", owner.get("/invite-friends").data)
        self.register("Stranger")
        self.assertEqual(len(self.query("SELECT * FROM users")), 1)
        friend = self.join("Friend")
        self.assertEqual(friend.get("/groups/club").status_code, 200)


class GroupTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.owner, _ = self.register("Owner")
        self.create_group(self.owner)
        self.bob = self.join("Bob")
        self.cara = self.join("Cara")

    def test_removed_member_needs_the_new_link_to_return(self):
        old_link = self.invite_path()
        self.owner.post("/groups/club/members", data={"action": "remove", "member_id": self.user_id("Bob")})
        self.assertEqual(self.bob.get(old_link).status_code, 404)
        self.bob.post("/groups/join", data=dict(zip(("slug", "invite_code"), self.invite_path().split("/")[2:])))
        self.assertEqual(self.bob.get("/groups/club").status_code, 200)

    def test_members_cannot_change_other_groups_tournaments_teams_or_debts(self):
        self.owner.post("/groups/club/tournaments", data={
            "action": "create", "name": "Cup", "format": "round_robin", "participant_ids": ["1", "2"]})
        outsider, _ = self.register("Outsider")
        self.create_group(outsider, "other")
        record = {"action": "record", "game_id": "1", "result": "black", "played_at": "2026-05-01"}
        outsider.post("/groups/other/tournaments", data=record)
        self.cara.post("/groups/club/tournaments", data=record)
        self.assertIsNone(self.query("SELECT result FROM tournament_games")[0]["result"])
        self.bob.post("/groups/club/tournaments", data=record)
        self.assertEqual(self.query("SELECT result FROM tournament_games")[0]["result"], "black")

        self.bob.post("/groups/club/teams", data={"action": "create", "name": "Mine", "color": "#112233"})
        self.assertEqual(self.query("SELECT * FROM teams"), [])
        self.owner.post("/groups/club/coffee", data={
            "action": "add", "debtor_user_id": "1", "creditor_user_id": "2", "unit": "coffee", "unit_count": "1", "reason": ""})
        self.cara.post("/groups/club/coffee", data={"action": "settle", "ledger_id": "1"})
        self.assertEqual(self.query("SELECT is_settled FROM coffee_ledger")[0]["is_settled"], 0)

    def test_pgn_import_is_limited_to_members_and_waits_for_confirmation(self):
        self.register("Outsider")
        game = '[Event "x"]\n[White "{}"]\n[Black "Owner"]\n[Result "1-0"]\n[Date "{}"]\n\n1. e4 e5 1-0'
        bundle = "\n\n".join([game.format("Bob", "2026.05.01"), game.format("Outsider", "2026.05.01"), game.format("Bob", "????.??.??")])
        for _ in range(2):
            page = self.bob.post("/groups/club/pgn", data={"pgn_bundle": bundle}, follow_redirects=True)
        self.assertIn(b"Skipped 3 games", page.data)
        self.assertEqual([row["confirmation_status"] for row in self.query("SELECT * FROM matches")], ["pending"])

    def test_emails_are_only_shown_to_admins(self):
        self.assertNotIn(b"owner@example.com", self.bob.get("/groups/club/members").data)
        self.assertNotIn(b"@example.com", self.bob.get("/groups/club/export/leaderboard.csv").data)
        self.assertIn(b"bob@example.com", self.owner.get("/groups/club/members").data)

    def test_exports_do_not_run_as_formulas(self):
        self.owner.post("/groups/club/matches", data={
            "game_type": "standard", "white_user_id": "1", "black_user_id": "2", "result": "draw",
            "played_at": "2026-05-01", "notes": '=HYPERLINK("http://evil")'})
        self.assertIn("'=HYPERLINK", self.owner.get("/groups/club/export/matches.csv").get_data(as_text=True))

    def test_typed_text_is_never_translated(self):
        self.bob.post("/account", data={
            "name": "Queen Trophy", "tagline": "Network Coffee", "favorite_opening": "", "avatar_color": "#112233", "bio": ""})
        self.owner.post("/language", data={"language": "it"})
        page = self.owner.get(f"/groups/club/members/{self.query('SELECT id FROM users WHERE name = ?', ('Queen Trophy',))[0]['id']}")
        self.assertIn(b"Queen Trophy", page.data)
        self.assertIn(b"Network Coffee", page.data)

    def test_season_champion_is_decided_by_the_final_rating(self):
        for day, winner in enumerate(["white", "black", "black"], start=1):
            self.owner.post("/groups/club/matches", data={
                "game_type": "standard", "white_user_id": "1", "black_user_id": "2", "result": winner,
                "played_at": f"2026-05-0{day}", "season_id": "1"})
        self.assertIn(b"Bob", self.owner.get("/groups/club/winners").data)
        rows = self.query("SELECT user_id, rating_after FROM rating_history ORDER BY match_id DESC, rating_after DESC LIMIT 1")
        self.assertEqual(rows[0]["user_id"], 2)


class DataTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.snapshot = json.loads((ROOT / "demo-data" / "sample-snapshot.json").read_text(encoding="utf-8"))

    def upload(self, client, snapshot):
        return client.post(
            "/system/data",
            data={"snapshot_file": (io.BytesIO(json.dumps(snapshot).encode()), "export.json")},
            follow_redirects=True,
        )

    def test_import_keeps_the_admin_and_can_be_undone(self):
        admin, _ = self.register("Admin")
        self.assertIn(b"Data imported", self.upload(admin, self.snapshot).data)
        self.assertEqual(len(self.query("SELECT * FROM matches")), 15)
        self.assertEqual(admin.get("/system/data").status_code, 200)
        backup = self.query("SELECT id FROM backups WHERE reason = 'import'")[0]["id"]
        admin.post("/system/data", data={"action": "restore_backup", "backup_id": backup})
        self.assertEqual([row["name"] for row in self.query("SELECT name FROM users")], ["Admin"])

    def test_bad_imports_change_nothing(self):
        admin, _ = self.register("Admin")
        hostile = json.loads(json.dumps(self.snapshot))
        hostile["tables"]["users"][0]["name) VALUES ('x'); --"] = 1
        for snapshot in (hostile, {"tables": {}}, [], {"tables": {"users": "x"}}):
            self.upload(admin, snapshot)
            self.assertEqual([row["name"] for row in self.query("SELECT name FROM users")], ["Admin"])

    def test_exports_leave_out_instance_secrets(self):
        self.register("Admin")
        with self.app.app_context():
            exported = export_data_snapshot(get_db())
        self.assertFalse({"instance_secrets", "backups", "password_resets"} & set(exported["tables"]))

    def test_logins_survive_a_restart_without_configuration(self):
        first = self.app.config["SECRET_KEY"]
        self.assertGreaterEqual(len(first), 64)
        self.assertEqual(self.make_app().config["SECRET_KEY"], first)

    def test_recalculation_writes_only_what_changed(self):
        with self.app.app_context():
            db = get_db()
            import_data_snapshot(db, self.snapshot)
            recalculate_group_ratings(db, 1)
            before = db.execute("SELECT * FROM rating_history ORDER BY id").fetchall()
            changes = db.connection.total_changes
            recalculate_group_ratings(db, 1)
            self.assertEqual(db.connection.total_changes, changes)
            db.execute("DELETE FROM rating_history")
            recalculate_group_ratings(db, 1)
            key = ("match_id", "user_id", "rating_before", "rating_after")
            after = db.execute("SELECT * FROM rating_history ORDER BY id").fetchall()
            self.assertEqual(sorted(tuple(r[k] for k in key) for r in before), sorted(tuple(r[k] for k in key) for r in after))


class TournamentTests(ClubTestCase):
    def test_round_robin_pairs_everyone_once(self):
        for size in range(2, 9):
            rounds = round_robin_rounds(list(range(1, size + 1)))
            games = [frozenset(pair) for pairs in rounds for pair in pairs]
            self.assertEqual(len(games), size * (size - 1) // 2)
            self.assertEqual(len(set(games)), len(games))
            for pairs in rounds:
                players = [player for pair in pairs for player in pair]
                self.assertEqual(len(players), len(set(players)))

    def test_top_seeds_get_the_byes(self):
        self.assertEqual(first_knockout_round([1, 2, 3, 4, 5]), [(4, 5)])
        self.assertEqual(first_knockout_round([1, 2, 3, 4]), [(1, 4), (2, 3)])

    def test_swiss_rotates_the_bye(self):
        standings = [{"user_id": player} for player in (1, 2, 3)]
        first = swiss_pairings(standings, [])
        played = [{"white_user_id": white, "black_user_id": black} for white, black in first]
        rested = {1, 2, 3} - set(first[0])
        self.assertLessEqual(rested, set(swiss_pairings(standings, played)[0]))

    def test_knockout_runs_to_a_champion(self):
        owner, _ = self.register("Owner")
        self.create_group(owner)
        for name in ("Bob", "Cara", "Diego", "Eve"):
            self.join(name)
        post = lambda **data: owner.post("/groups/club/tournaments", data=data, follow_redirects=True)  # noqa: E731
        post(action="create", name="Cup", format="knockout", participant_ids=["1", "2", "3", "4", "5"])
        self.assertIn(b"Finish the current round first", post(action="pair_next", tournament_id="1").data)
        for expected in ("Quarterfinal", "Semifinal", "Final"):
            open_games = self.query("SELECT * FROM tournament_games WHERE result IS NULL")
            self.assertEqual({game["round_name"] for game in open_games}, {expected})
            for game in open_games:
                post(action="record", game_id=game["id"], result="white", played_at="2026-05-01")
            if expected != "Final":
                self.assertIn(b"final first", post(action="finish", tournament_id="1").data)
                post(action="pair_next", tournament_id="1")
        self.assertEqual(self.query("SELECT COUNT(*) AS total FROM tournament_games")[0]["total"], 4)
        final = self.query("SELECT * FROM tournament_games ORDER BY id DESC")[0]
        post(action="finish", tournament_id="1")
        cup = self.query("SELECT * FROM tournaments")[0]
        self.assertEqual((cup["status"], cup["winner_user_id"]), ("completed", final["white_user_id"]))


class RetirementTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.owner, _ = self.register("Olga")
        self.create_group(self.owner)
        self.ben = self.join("Ben")
        self.cleo = self.join("Cleo")

    def act(self, client, action, name, slug="club"):
        data = {"action": action, "member_id": self.user_id(name)}
        return client.post(f"/groups/{slug}/members", data=data, follow_redirects=True)

    def play(self, white, black):
        data = {"game_type": "standard", "white_user_id": self.user_id(white), "black_user_id": self.user_id(black),
                "result": "white", "played_at": "2026-01-02"}  # fmt: skip
        self.owner.post("/groups/club/matches", data=data, follow_redirects=True)
        return len(self.query("SELECT id FROM matches"))

    def test_retired_players_keep_their_history_and_can_come_back(self):
        self.assertEqual(self.play("Ben", "Cleo"), 1)
        self.act(self.owner, "retire", "Ben")
        self.assertEqual(self.play("Ben", "Cleo"), 1)
        self.assertIn(b"Retired legends", self.owner.get("/groups/club/members").data)
        self.assertIn(b"Ben", self.owner.get("/groups/club/matches").data)
        self.act(self.owner, "unretire", "Ben")
        self.assertEqual(self.play("Ben", "Cleo"), 2)

    def test_retiring_someone_only_touches_that_club(self):
        self.create_group(self.ben, "other")
        self.act(self.owner, "retire", "Ben")
        rows = self.query(
            "SELECT m.is_retired, g.slug FROM memberships m JOIN groups_workspace g ON g.id = m.group_id WHERE m.user_id = ?",
            (self.user_id("Ben"),),
        )
        self.assertEqual({row["slug"]: row["is_retired"] for row in rows}, {"club": 1, "other": 0})

    def test_only_admins_retire_players_and_never_the_owner(self):
        self.act(self.ben, "retire", "Cleo")
        self.act(self.owner, "role", "Ben")
        self.owner.post("/groups/club/members", data={"action": "role", "member_id": self.user_id("Ben"), "role": "admin"})
        self.act(self.ben, "retire", "Olga")
        self.assertFalse(self.query("SELECT id FROM memberships WHERE is_retired = 1"))
        self.act(self.ben, "retire", "Cleo")
        self.assertTrue(self.query("SELECT id FROM memberships WHERE is_retired = 1"))

    def test_members_can_leave_but_the_owner_cannot(self):
        self.assertIn(b"You left Club", self.act(self.ben, "leave", "Ben").data)
        self.assertNotIn(b"Undefeated", self.ben.get("/groups/club/members").data)
        self.act(self.owner, "leave", "Olga")
        self.assertEqual(len(self.query("SELECT id FROM memberships WHERE is_active = 1")), 2)

    def test_old_accounts_marked_as_former_become_retired_members(self):
        with self.app.app_context():
            db = get_db()
            db.execute(
                """UPDATE users SET is_former_employee = 1, selected_title = 'Former Employee',
                   avatar_icon = 'former-employee-tombstone' WHERE name = 'Ben'"""
            )
            db.commit()
            import_data_snapshot(db, json.loads(json.dumps(export_data_snapshot(db))), keep_admin_id=1)
        user = self.query("SELECT * FROM users WHERE name = 'Ben'")[0]
        self.assertEqual((user["is_former_employee"], user["selected_title"], user["avatar_icon"]), (0, None, "initials"))
        self.assertEqual(len(self.query("SELECT id FROM memberships WHERE is_retired = 1")), 1)

    def test_admins_can_rename_the_club(self):
        data = {"name": "Knight Shift", "description": "", "company_domain": "", "starting_rating": "1200", "default_k_factor": "24"}
        self.ben.post("/groups/club/settings", data={**data, "name": "Benland"})
        self.owner.post("/groups/club/settings", data=data)
        self.assertEqual(self.query("SELECT name FROM groups_workspace")[0]["name"], "Knight Shift")


class ProjectTests(unittest.TestCase):
    def test_every_text_is_translated(self):
        used = set()
        for path in (ROOT / "elo_club").rglob("*.html"):
            for text in re.findall(r"""\bt\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", path.read_text(encoding="utf-8")):
                used.add(ast.literal_eval(text))
        for path in (ROOT / "elo_club").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and isinstance(node.args[0], ast.Constant):
                    used.add(node.args[0].value)
        for item in ACHIEVEMENT_DEFINITIONS:
            used.update({item["name"], item["rule"]})
        for mode in BOARD_MODES:
            used.update({mode["name"], mode["pitch"], *mode["rules"]})
        for bot in BOTS:
            used.update({bot.tagline, bot.hello, bot.takes, bot.ouch, bot.wins, bot.loses})
        for language, catalogue in CATALOGUES.items():
            self.assertEqual(sorted(used - catalogue.keys()), [], language)
            self.assertEqual(catalogue.keys(), CATALOGUES["it"].keys(), language)

    def test_translations_keep_their_placeholders(self):
        for language, messages in CATALOGUES.items():
            for key, text in messages.items():
                self.assertEqual(set(re.findall(r"\{\w+\}", key)), set(re.findall(r"\{\w+\}", text)), (language, key))

    def test_cloudflare_uses_the_same_packages(self):
        requirements = set((ROOT / "requirements.txt").read_text().split()) - {"gunicorn==23.0.0"}
        project = (ROOT / "cloudflare" / "app" / "pyproject.toml").read_text()
        for requirement in requirements:
            self.assertIn(f'"{requirement}"', project)


if __name__ == "__main__":
    unittest.main()
