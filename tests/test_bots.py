"""The computer opponents: what a game against one does, what it must not touch, and how it thinks."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from test_play import SCHOLARS_MATE, BoardTestCase

from elo_club.services.bots import BOTS

TESTS = Path(__file__).resolve().parent


class BotGameTests(BoardTestCase):
    """Alice against the kitchen. Her phone sends the computer's moves as well."""

    def practise(self, client=None, bot="toaster", **extra):
        data = {"mode": "computer", "bot": bot, "color": "white", "clock": "none", **extra}
        response = (client or self.alice).post("/groups/club/play", data=data)
        self.assertRegex(response.location, r"/play/\d+$")
        return response.location

    def test_a_win_earns_a_crown_and_nothing_else(self):
        path = self.practise()
        self.assertIn("Toasty", self.alice.get(path).text)
        state = self.play(path, SCHOLARS_MATE, self.alice, self.alice)
        self.assertEqual((state["status"], state["result"], state["reason"]), ("finished", "white", "checkmate"))
        self.assertEqual((state["rating"], state["pending"], state["helped"]), (None, False, False))
        for table in ("matches", "rating_history", "coffee_ledger", "user_achievements"):
            self.assertEqual(self.query(f"SELECT * FROM {table}"), [], table)
        for client in (self.alice, self.ben):
            self.assertIn("Beaten by Alice", client.get("/groups/club/play").text)
        self.assertEqual(self.alice.get(path).status_code, 200)
        self.assertIn(path, self.alice.get("/groups/club/play/lists").text)
        self.assertNotIn(path, self.ben.get("/groups/club/play/lists").text)

    def test_help_costs_the_crown(self):
        path = self.practise()
        self.assertEqual(self.do(self.alice, path, "undo").status_code, 409)
        self.play(path, ["e2e4", "e7e5"], self.alice, self.alice)
        state = self.do(self.alice, path, "undo").json
        self.assertEqual((state["moves"], state["helped"]), ([], True))
        self.play(path, SCHOLARS_MATE, self.alice, self.alice)
        path = self.practise()
        self.assertTrue(self.do(self.alice, path, "hint").json["helped"])
        self.play(path, SCHOLARS_MATE, self.alice, self.alice)
        self.assertNotIn("Beaten by", self.alice.get("/groups/club/play").text)
        # A hint is between a player and the computer.
        self.assertEqual(self.do(self.alice, self.started(), "hint").status_code, 409)

    def test_only_the_player_moves_for_the_computer(self):
        path = self.practise(color="black")
        for client in (self.ben, self.cleo):
            self.assertEqual(client.get(path).status_code, 200)
            self.assertEqual(self.do(client, path, "move", move="e2e4", ply=0).status_code, 409)
        self.assertEqual(self.do(self.alice, path, "move", move="e2e5", ply=0).status_code, 409)
        self.assertEqual(self.do(self.alice, path, "move", move="e2e4", ply=0).status_code, 200)

    def test_the_computer_never_loses_on_time(self):
        path = self.practise(clock="", minutes="5", increment="0")
        self.play(path, ["e2e4", "e7e5", "g1f3"], self.alice, self.alice)
        self.now += 10**9
        self.assertEqual(self.do(self.alice, path, "flag").json["status"], "playing")
        state = self.do(self.alice, path, "move", move="b8c6", ply=3).json
        self.assertEqual(state["clock"], {"white": 300_000, "black": 300_000, "running": "white"})
        self.now += 301_000
        state = self.do(self.alice, path, "flag").json
        self.assertEqual((state["result"], state["reason"]), ("black", "time"))
        self.assertEqual(self.query("SELECT * FROM matches"), [])

    def test_draw_rematch_and_reminder(self):
        path = self.practise()
        self.play(path, ["e2e4", "e7e5"], self.alice, self.alice)
        self.assertNotIn("play-nudge", self.alice.get("/play/nudge").text)
        self.assertEqual(self.do(self.alice, path, "draw").json["reason"], "agreement")
        rematch = self.do(self.alice, path, "rematch").json["rematch_id"]
        game = self.query("SELECT * FROM live_games WHERE id = ?", (rematch,))[0]
        self.assertEqual((game["bot"], game["status"], game["black_user_id"]), ("toaster", "playing", self.user_id("Alice")))
        self.assertIsNone(game["white_user_id"])

    def test_starting(self):
        response = self.alice.post("/groups/club/play", data={"mode": "computer", "bot": "dishwasher", "clock": "none"})
        self.assertTrue(response.location.endswith("/play"))
        invitation = self.start(self.alice, opponent=None)
        unused, begun = self.practise(), self.practise()
        self.play(begun, ["e2e4", "e7e5"], self.alice, self.alice)
        self.practise(bot="nonna")
        states = [self.alice.get(f"{path}/state").json["status"] for path in (invitation, unused, begun)]
        self.assertEqual(states, ["waiting", "cancelled", "playing"])

    def test_someone_alone_is_offered_the_computer(self):
        chosen = 'value="computer" checked'
        self.assertNotIn(chosen, self.alice.get("/groups/club/play").text)
        self.assertIn(chosen, self.alice.get("/groups/club/play?mode=computer").text)
        dora, _ = self.register("Dora")
        self.create_group(dora, "alone")
        self.assertIn(chosen, dora.get("/groups/alone/play").text)


class CastTests(unittest.TestCase):
    def test_every_bot_is_complete(self):
        icons = TESTS.parent / "elo_club" / "static" / "icons"
        self.assertEqual([bot.heat for bot in BOTS], list(range(1, len(BOTS) + 1)))
        for bot in BOTS:
            self.assertTrue((icons / f"avatar-bot-{bot.key}.svg").exists(), bot.key)

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_brain(self):
        levels = json.dumps([bot.level for bot in BOTS])
        result = subprocess.run(["node", TESTS / "brain.mjs", levels], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
