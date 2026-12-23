"""The in-app board: rules, live games, clocks and what a result does."""

import gzip
import html
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from test_foundations import ClubTestCase

from elo_club.db import export_data_snapshot, get_db, import_data_snapshot
from elo_club.definitions import BOARD_MODES
from elo_club.services import play
from elo_club.services.chess_rules import IllegalMove, Position, ending, parse_square, square_name
from elo_club.services.chess_variants import replay
from elo_club.services.openings import OPENINGS, find_opening

JSON = {"Accept": "application/json"}
SCHOLARS_MATE = "e2e4 e7e5 d1h5 b8c6 f1c4 g8f6 h5f7".split()


def count_positions(position, depth):
    moves = position.legal_moves()
    if depth == 1:
        return len(moves)
    total = 0
    for move in moves:
        after = position.copy()
        after.apply(move)
        total += count_positions(after, depth - 1)
    return total


class RulesTests(unittest.TestCase):
    def test_move_counts_match_published_values(self):
        # https://www.chessprogramming.org/Perft_Results
        for fen, depth, expected in (
            ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
            ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 2, 2039),
            ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 4, 43238),
            ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 3, 9467),
            ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 3, 62379),
        ):
            self.assertEqual(count_positions(Position(fen), depth), expected, fen)

    def test_notation(self):
        for fen, move, expected in (
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1", "O-O"),
            ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8", "O-O-O"),
            ("4k3/8/8/8/8/8/4K3/R6R w - - 0 1", "a1d1", "Rad1"),
            ("4k3/R7/8/8/8/8/4K3/R7 w - - 0 1", "a1a4", "R1a4"),
            ("7k/8/8/3Q1Q2/8/5Q2/8/K7 w - - 0 1", "f5e4", "Qf5e4"),
            ("3r3k/4P3/8/8/8/8/8/K7 w - - 0 1", "e7d8q", "exd8=Q+"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", "exd6"),
        ):
            self.assertEqual(Position(fen).play(move), expected)
        for bad in ("e2e5", "e7e5", "", "banana", "e2e4q"):
            with self.assertRaises(IllegalMove):
                Position().play(bad)

    def test_endings(self):
        def reason(fen):
            return (ending([Position(fen)]) or [None])[0]

        self.assertEqual(ending(replay(SCHOLARS_MATE)), ("checkmate", "white"))
        self.assertEqual(reason("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), "stalemate")
        self.assertEqual(reason("7k/8/6K1/8/8/8/8/6N1 b - - 0 1"), "material")
        self.assertEqual(reason("5b1k/8/6K1/8/8/8/8/2B5 b - - 0 1"), "material")
        self.assertIsNone(reason("2b4k/8/6K1/8/8/8/8/2B5 b - - 0 1"))
        self.assertEqual(reason("7k/8/6K1/8/8/8/8/R7 b - - 100 90"), "fifty")
        shuffle = "g1f3 g8f6 f3g1 f6g8".split()
        self.assertIsNone(ending(replay(shuffle * 2)[:-1]))
        self.assertEqual(ending(replay(shuffle * 2)), ("repetition", "draw"))

    def test_openings_are_playable_lines(self):
        for line in OPENINGS:
            position = Position()
            for notation in line.split():
                move = next(
                    square_name(a) + square_name(b) + c for a, b, c in position.legal_moves()
                    if position.copy().play(square_name(a) + square_name(b) + c).rstrip("+#") == notation
                )
                position.play(move)
        self.assertEqual(find_opening("e4 e5 Nf3 Nc6 Bb5 h6".split()), ("C60", "Ruy Lopez"))
        self.assertEqual(find_opening([]), (None, None))
        self.assertEqual(parse_square("h8"), 63)


class BoardTestCase(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.alice, _ = self.register("Alice")
        self.create_group(self.alice)
        self.ben = self.join("Ben")
        self.cleo = self.join("Cleo")
        self.now = 1_800_000_000_000
        clock = mock.patch.object(play, "now_ms", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def start(self, client, opponent="Ben", **extra):
        data = {"mode": "online", "opponent": self.user_id(opponent) if opponent else "", "color": "white", "clock": "300|0"}
        response = client.post("/groups/club/play", data={**data, **extra})
        self.assertRegex(response.location, r"/play/\d+$")
        return response.location

    def do(self, client, path, action, **data):
        return client.post(f"{path}/{action}", data=data, headers=JSON)

    def play(self, path, moves, white, black):
        for ply, move in enumerate(moves):
            response = self.do(black if ply % 2 else white, path, "move", move=move, ply=ply)
            self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def started(self, **extra):
        path = self.start(self.alice, **extra)
        self.assertEqual(self.do(self.ben, path, "accept").json["status"], "playing")
        return path


class BoardTests(BoardTestCase):
    def test_checkmate_becomes_a_confirmed_match(self):
        self.ben.post("/groups/club/challenges", data={"action": "create", "challenged_user_id": self.user_id("Alice")})
        path = self.started()
        state = self.play(path, SCHOLARS_MATE, self.alice, self.ben)
        self.assertEqual((state["status"], state["result"], state["reason"]), ("finished", "white", "checkmate"))
        self.assertEqual(state["rating"]["white"], {"after": 1212, "delta": 12.0})
        match = self.query("SELECT * FROM matches")[0]
        self.assertEqual(match["confirmation_status"], "confirmed")
        self.assertEqual((match["reported_by"], match["confirmed_by"]), (self.user_id("Alice"), self.user_id("Ben")))
        self.ben.post(f"/groups/club/matches/{match['id']}/delete")
        self.assertIsNone(self.query("SELECT deleted_at FROM matches")[0]["deleted_at"], "losers cannot erase a loss")
        self.assertEqual(match["pgn_text"], "1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0")
        self.assertEqual((match["opening_name"], match["time_control_label"]), ("Wayward Queen Attack", "Blitz 5+0"))
        self.assertEqual(self.query("SELECT status FROM challenges")[0]["status"], "completed")
        debt = self.query("SELECT * FROM coffee_ledger")[0]
        self.assertEqual(debt["debtor_user_id"], self.user_id("Ben"))
        self.assertEqual(self.do(self.ben, path, "move", move="e8f7", ply=7).status_code, 409)
        self.assertEqual(len(self.query("SELECT id FROM matches")), 1)

    def test_only_the_right_player_moves(self):
        path = self.start(self.alice)
        self.assertEqual(self.do(self.alice, path, "move", move="e2e4", ply=0).status_code, 409)
        self.assertEqual(self.do(self.cleo, path, "accept").status_code, 409)
        self.assertEqual(self.do(self.alice, path, "accept").status_code, 409)
        self.do(self.ben, path, "accept")
        for client, move, ply in ((self.ben, "e7e5", 0), (self.cleo, "e2e4", 0), (self.alice, "e2e5", 0), (self.alice, "e2e4", 1)):
            response = self.do(client, path, "move", move=move, ply=ply)
            self.assertEqual((response.status_code, response.json["moves"]), (409, []))
        for action in ("resign", "draw", "cancel", "undo", "rematch"):
            self.assertEqual(self.do(self.cleo, path, action).status_code, 409, action)

    def test_other_groups_cannot_see_or_touch_a_game(self):
        path = self.started()
        dora, _ = self.register("Dora")
        self.create_group(dora, "other")
        self.assertEqual(dora.get(path + "/state").status_code, 302)
        self.assertEqual(self.do(dora, path, "move", move="e2e4", ply=0).status_code, 302)
        foreign = path.replace("/club/", "/other/")
        self.assertEqual(dora.get(foreign).status_code, 404)
        self.assertEqual(dora.get(foreign + "/state").status_code, 404)
        self.assertEqual(self.do(dora, foreign, "accept").status_code, 404)
        self.assertEqual(self.app.test_client().get(path + "/state").status_code, 302)
        response = dora.post("/groups/other/play", data={"mode": "online", "opponent": self.user_id("Ben"), "clock": "none"})
        self.assertTrue(response.location.endswith("/play"))

    def test_clock_runs_after_both_moved_and_decides_the_game(self):
        path = self.started(clock="180|2")
        self.now += 60_000
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.now += 10_000
        state = self.do(self.alice, path, "move", move="g1f3", ply=2).json
        self.assertEqual(state["clock"], {"white": 172_000, "black": 180_000, "running": "black"})
        self.assertEqual(self.do(self.alice, path, "flag").json["status"], "playing")
        self.now += 180_000
        state = self.do(self.ben, path, "move", move="b8c6", ply=3).json
        self.assertEqual((state["result"], state["reason"], len(state["moves"])), ("white", "time", 3))
        self.assertEqual(state["clock"]["black"], 0)

    def test_expired_game_is_settled_from_the_lobby(self):
        path = self.started()
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.now += 301_000
        self.assertIn(f'data-flag="{path}/flag"', self.cleo.get("/groups/club/play").text)
        self.assertEqual(self.do(self.cleo, path, "flag").json["result"], "black")
        self.assertEqual(self.query("SELECT confirmation_status FROM matches")[0]["confirmation_status"], "confirmed")

    def test_time_out_against_a_lone_king_is_a_draw(self):
        self.assertFalse(Position("7k/8/8/8/8/8/8/K6R w - - 0 1").can_win(False))
        path = self.started()
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.now += 301_000
        with mock.patch.object(Position, "can_win", return_value=False):
            state = self.do(self.ben, path, "flag").json
        self.assertEqual((state["result"], state["reason"]), ("draw", "time_material"))

    def test_draw_offers(self):
        path = self.started(clock="none")
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.assertEqual(self.do(self.alice, path, "draw").json["draw_offer"], "white")
        self.assertEqual(self.do(self.alice, path, "draw").json["status"], "playing")
        self.assertIsNone(self.do(self.ben, path, "no-draw").json["draw_offer"])
        self.do(self.alice, path, "draw")
        self.do(self.alice, path, "move", move="g1f3", ply=2)
        self.assertIsNone(self.do(self.ben, path, "move", move="b8c6", ply=3).json["draw_offer"])
        self.do(self.ben, path, "draw")
        state = self.do(self.alice, path, "draw").json
        self.assertEqual((state["result"], state["reason"]), ("draw", "agreement"))

    def test_calling_off(self):
        path = self.started(clock="none")
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.assertEqual(self.do(self.ben, path, "cancel").status_code, 409)
        self.now += play.ABANDONED_MS + 1
        self.assertEqual(self.do(self.ben, path, "cancel").json["status"], "cancelled")
        self.assertEqual(self.query("SELECT id FROM matches"), [])
        path = self.start(self.alice)
        self.assertEqual(self.do(self.ben, path, "decline").json["reason"], "declined")
        first, second = self.start(self.alice), self.start(self.alice)
        self.assertEqual(self.alice.get(first + "/state").json["status"], "cancelled")
        self.assertEqual(self.alice.get(second + "/state").json["status"], "waiting")

    def test_rematch_swaps_colours(self):
        path = self.started()
        self.play(path, ["e2e4", "e7e5"], self.alice, self.ben)
        self.do(self.ben, path, "resign")
        rematch = self.do(self.ben, path, "rematch").json["rematch_id"]
        self.assertEqual(self.do(self.alice, path, "rematch").json["rematch_id"], rematch)
        game = self.query("SELECT * FROM live_games WHERE id = ?", (rematch,))[0]
        self.assertEqual((game["status"], game["white_user_id"]), ("playing", self.user_id("Ben")))

    def test_everyone_picks_their_own_suit(self):
        path = self.start(self.alice)
        self.assertEqual(self.do(self.alice, path, "suit", suit="denari", color="black").json["suits"], {"white": "denari", "black": None})
        self.do(self.ben, path, "accept")
        self.do(self.alice, path, "move", move="e2e4", ply=0)
        state = self.do(self.ben, path, "suit", suit="coppe").json
        self.assertEqual((state["suits"], state["moves"]), ({"white": "denari", "black": "coppe"}, ["e2e4"]))
        self.assertEqual(self.do(self.cleo, path, "suit", suit="spade", color="white").status_code, 409)
        self.assertEqual(self.do(self.alice, path, "suit", suit="hearts").status_code, 409)
        self.do(self.ben, path, "resign")
        rematch = self.do(self.ben, path, "rematch").json["rematch_id"]
        state = self.alice.get(f"/groups/club/play/{rematch}/state").json
        self.assertEqual(state["suits"], {"white": "coppe", "black": "denari"})
        path = self.start(self.alice, mode="shared")
        self.assertEqual(self.do(self.alice, path, "suit", suit="spade").status_code, 409)
        self.do(self.alice, path, "suit", suit="spade", color="white")
        state = self.do(self.alice, path, "suit", suit="spade", color="black").json
        self.assertEqual(state["suits"], {"white": "spade", "black": "spade"})

    def test_one_phone_follows_the_confirmation_rule(self):
        path = self.start(self.ben, opponent="Alice", mode="shared")
        moves = SCHOLARS_MATE[:-1]
        self.play(path, moves, self.ben, self.ben)
        self.assertEqual(self.do(self.alice, path, "move", move="h5f7", ply=6).status_code, 409)
        self.assertEqual(len(self.do(self.ben, path, "undo").json["moves"]), 5)
        self.do(self.ben, path, "move", move="g8f6", ply=5)
        state = self.do(self.ben, path, "move", move="h5f7", ply=6).json
        self.assertEqual((state["result"], state["pending"], state["rating"]), ("white", True, None))
        match = self.query("SELECT * FROM matches")[0]
        self.alice.post("/groups/club/confirmations", data={"match_id": match["id"]})
        self.assertFalse(self.ben.get(path + "/state").json["pending"])
        path = self.start(self.alice, mode="shared")
        self.play(path, ["e2e4", "e7e5"], self.alice, self.alice)
        self.assertEqual(self.do(self.alice, path, "resign", color="black").json["result"], "white")
        self.assertEqual(self.query("SELECT confirmation_status FROM matches")[1]["confirmation_status"], "confirmed")

    def test_open_seat_and_reminder(self):
        path = self.start(self.alice, opponent=None)
        self.assertIn("will play anyone", self.cleo.get("/groups/club/play").text)
        self.assertNotIn("play-nudge", self.cleo.get("/play/nudge").text)
        self.do(self.cleo, path, "accept")
        self.assertEqual(self.do(self.ben, path, "accept").status_code, 409)
        self.start(self.alice)
        self.assertIn("Alice wants to play you", self.ben.get("/play/nudge").text)
        self.assertEqual(self.app.test_client().get("/play/nudge").text.strip(), "")

    def test_pages_and_unchanged_state(self):
        path = self.started()
        for client in (self.alice, self.ben, self.cleo):
            self.assertEqual(client.get(path).status_code, 200)
        version = self.alice.get(path + "/state").json["version"]
        self.assertEqual(self.alice.get(f"{path}/state?v={version}").status_code, 204)

    def test_simultaneous_changes_do_not_overwrite_each_other(self):
        path = self.started()
        game_id = int(path.rsplit("/", 1)[1])
        with self.app.app_context():
            db = get_db()
            group_id = db.execute("SELECT id FROM groups_workspace").fetchone()["id"]
            stale = play.get_game(db, group_id, game_id)
            play._update(db, stale, draw_offer="white")
            with self.assertRaises(play.Outdated):
                play._update(db, stale, status="cancelled")

    def test_every_look_of_the_3d_board_has_its_files(self):
        static = Path(self.app.static_folder) / "play"
        page = self.alice.get(self.started()).get_data(as_text=True)
        offered = re.findall(r'data-look="(\w+)"|data-picture="(\w+)"', page)
        looks: dict[str, list[str]] = {}
        for look, flavour in offered:
            if look:
                looks[look] = []
            else:
                looks[list(looks)[-1]].append(flavour)
        self.assertEqual([len(flavours) for flavours in looks.values()], [3, 3, 3, 3, 3])
        source = (static / "looks.js").read_text(encoding="utf-8")
        known = re.findall(r"^  (\w+): \{\n    (?:set|kind)|^      (\w+): \{\n", source, re.M)
        self.assertEqual([a or b for a, b in known], [name for look in looks for name in (look, *looks[look])])
        for look, flavours in looks.items():
            for name in play.SUITS if look == "carte" else [look]:
                data = gzip.decompress((static / "sets" / f"{name}.bin").read_bytes())
                header = json.loads(data[4 : 4 + int.from_bytes(data[:4], "little")])
                self.assertEqual(set(header), set("pnbrqk"))
            for flavour in flavours:
                self.assertTrue((static / "sets" / f"{look}-{flavour}.webp").exists())
        for suit in play.SUITS:
            self.assertTrue((static / "sets" / f"suit-{suit}.webp").exists())
        for address in json.loads(html.unescape(re.search(r"data-parts='([^']+)'", page)[1])).values():
            for file in address.values() if isinstance(address, dict) else [address]:
                self.assertEqual(self.alice.get(file).status_code, 200)

    def test_games_survive_an_export(self):
        path = self.started()
        self.play(path, SCHOLARS_MATE, self.alice, self.ben)
        self.do(self.ben, path, "rematch")
        with self.app.app_context():
            db = get_db()
            snapshot = export_data_snapshot(db)
            import_data_snapshot(db, snapshot)
            self.assertEqual(export_data_snapshot(db)["tables"]["live_games"], snapshot["tables"]["live_games"])
            del snapshot["tables"]["live_games"]  # An export from before the board existed.
            import_data_snapshot(db, snapshot)


class ModeTests(BoardTestCase):
    """The other ways to play. Their rules are in test_variants.py."""

    HILL = "e2e4 a7a6 e1e2 a6a5 e2e3 a5a4 e3d4".split()

    def test_a_game_for_fun_leaves_the_ladder_alone(self):
        path = self.started(variant="kingofthehill", rated="0")
        state = self.play(path, self.HILL, self.alice, self.ben)
        self.assertEqual((state["status"], state["result"], state["reason"]), ("finished", "white", "hill"))
        self.assertEqual((state["variant"], state["rated"], state["rating"]), ("kingofthehill", False, None))
        self.assertEqual(self.query("SELECT id FROM matches") + self.query("SELECT id FROM coffee_ledger"), [])

    def test_a_game_that_counts_names_its_mode(self):
        path = self.started(variant="kingofthehill", rated="1")
        state = self.play(path, self.HILL, self.alice, self.ben)
        self.assertEqual(state["rating"]["white"]["delta"], 12.0)
        match = self.query("SELECT * FROM matches")[0]
        self.assertEqual((match["notes"], match["opening_name"]), ("King of the Hill", None))

    def test_moves_of_the_modes_reach_the_server(self):
        path = self.started(variant="duck", rated="0")
        self.assertEqual(self.do(self.alice, path, "move", move="e2e4", ply=0).status_code, 409, "the duck is missing")
        self.play(path, ["e2e4@e5", "b8c6@d5"], self.alice, self.ben)
        self.assertEqual(self.alice.get(path + "/state").json["moves"], ["e2e4@e5", "b8c6@d5"])
        path = self.started(variant="crazyhouse", rated="0")
        self.play(path, ["e2e4", "d7d5", "e4d5", "d8d5", "P@e6"], self.alice, self.ben)

    def test_shuffled_games_and_rematches(self):
        path = self.started(variant="chess960", rated="0")
        with mock.patch.object(play, "shuffled_start", return_value="bbqnnrkr/pppppppp/8/8/8/8/PPPPPPPP/BBQNNRKR w KQkq - 0 1"):
            self.do(self.ben, path, "resign")
            rematch = self.do(self.ben, path, "rematch").json["rematch_id"]
        game = self.query("SELECT * FROM live_games WHERE id = ?", (rematch,))[0]
        self.assertEqual((game["variant"], game["rated"]), ("chess960", 0))
        self.assertTrue(game["start_fen"].startswith("bbqnnrkr/"), "a new shuffle for every game")

    def test_every_mode_has_its_pages(self):
        lobby = self.alice.get("/groups/club/play").get_data(as_text=True)
        for mode in BOARD_MODES:
            self.assertIn(f'value="{mode["id"]}"', lobby)
            page = self.ben.get(self.started(variant=mode["id"])).get_data(as_text=True)
            self.assertEqual("play-rules" in page, mode["id"] != "standard")
            for rule in mode["rules"]:
                self.assertIn(rule, html.unescape(page))
            self.assertIn(mode["name"] if mode["id"] != "standard" else "5+0", self.ben.get("/groups/club/play").get_data(as_text=True))

    def test_unknown_modes_are_refused(self):
        data = {"mode": "online", "opponent": "", "color": "white", "clock": "300|0", "variant": "fourdimensional"}
        self.alice.post("/groups/club/play", data=data)
        self.assertEqual(self.query("SELECT id FROM live_games"), [])


if __name__ == "__main__":
    unittest.main()
