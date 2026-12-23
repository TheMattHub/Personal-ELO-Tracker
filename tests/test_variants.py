"""The modes of the board: their rules on the server, and that the browser plays by the same ones."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from elo_club.services.chess_rules import IllegalMove, ending
from elo_club.services.chess_variants import VARIANTS, replay, shuffled_start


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


class VariantRulesTests(unittest.TestCase):
    def finish(self, variant, moves, fen=None):
        """Play checked moves and return how the game ended."""
        positions = [VARIANTS[variant](fen)]
        for uci in moves.split():
            self.assertIsNone(ending(positions), uci)
            position = positions[-1].copy()
            position.play(uci)
            positions.append(position)
        return ending(positions)

    def moves(self, variant, fen):
        position = VARIANTS[variant](fen)
        return {position.text(move) for move in position.legal_moves()}

    def test_move_counts_match_published_values(self):
        # From the tests of Fairy-Stockfish and python-chess.
        for variant, fen, depth, expected in (
            ("atomic", None, 3, 8902),
            ("atomic", "rn2kb1r/1pp1p2p/p2q1pp1/3P4/2P3b1/4PN2/PP3PPP/R2QKB1R b KQkq - 0 1", 2, 1238),
            ("antichess", None, 3, 8067),
            ("crazyhouse", None, 3, 8902),
            ("horde", None, 4, 23310),
            ("racingkings", None, 3, 11264),
            ("chess960", "bqnb1rkr/pp3ppp/3ppn2/2p5/5P2/P2P4/NPP1P1PP/BQ1BNRKR w HFhf - 2 9".replace("HFhf", "KQkq"), 3, 12189),
        ):
            self.assertEqual(count_positions(VARIANTS[variant](fen), depth), expected, variant)

    def test_king_of_the_hill(self):
        self.assertEqual(self.finish("kingofthehill", "e2e4 e7e5 e1e2 e8e7 e2d3 a7a6 d3c4 a6a5 c4d5"), ("hill", "white"))

    def test_third_check_wins(self):
        self.assertEqual(self.finish("threecheck", "e2e4 e7e5 f1c4 b8c6 c4f7 e8f7 d1h5 g7g6 h5f3"), ("three_checks", "white"))

    def test_atomic(self):
        # The knight takes the queen, and the king next to her goes up too.
        self.assertEqual(self.finish("atomic", "g1f3 f7f6 f3d4 b8c6 d4e6 a7a6 e6d8"), ("explosion", "white"))
        self.assertEqual(self.finish("atomic", "f3f7", "4k3/5p2/8/8/8/5Q2/8/4K3 w - - 0 1"), ("explosion", "white"))
        kings = "8/8/8/3kK3/3r4/8/8/8 w - - 0 1"
        self.assertNotIn("e5d4", self.moves("atomic", kings), "a king cannot take")
        self.assertFalse(VARIANTS["atomic"]("8/8/8/3kK2r/8/8/8/8 w - - 0 1").in_check(), "kings that touch are safe")
        self.assertNotIn("a2b1", self.moves("atomic", "7k/8/8/8/8/8/B7/Kn6 w - - 0 1"), "nobody blows up their own king")

    def test_crazyhouse(self):
        positions = replay("e2e4 d7d5 e4d5 d8d5 b1c3 d5a5".split(), "crazyhouse")
        self.assertEqual(positions[-1].pockets, ("p", "p"))
        position = positions[-1].copy()
        self.assertEqual(position.play("P@d6"), "P@d6")
        self.assertEqual(position.pockets, ("", "p"))
        with self.assertRaises(IllegalMove):
            position.play("P@e8")
        # A promoted queen is worth a pawn again once it is taken.
        position = VARIANTS["crazyhouse"]("1r5k/P7/8/8/8/8/8/K7 w - - 0 1")
        for move in ("a7a8q", "b8a8"):
            position.play(move)
        self.assertEqual(position.pockets, ("", "p"))
        # A drop can stop a mate.
        self.assertIsNone(ending(replay("e2e4 e7e5 d1h5 b8c6 f1c4 a7a6".split(), "crazyhouse")))

    def test_antichess(self):
        self.assertEqual(self.moves("antichess", "7k/8/8/3p4/4P3/8/8/7K w - - 0 1"), {"e4d5"})
        self.assertEqual(self.finish("antichess", "a1a2", "8/8/8/8/8/1p6/8/R7 w - - 0 1"), None)
        self.assertEqual(self.finish("antichess", "a1a2 b3a2", "8/8/8/8/8/1p6/8/R7 w - - 0 1"), ("all_gone", "white"))
        self.assertIn("a7a8k", self.moves("antichess", "7n/P7/8/8/8/8/8/8 w - - 0 1"))

    def test_duck(self):
        position = VARIANTS["duck"]()
        for bad in ("e2e4", "e2e4@", "e2e4@e4", "e2e4@d7", "e2e4@z9", "@d5"):
            with self.assertRaises(IllegalMove):
                position.play(bad)
        self.assertEqual(position.play("e2e4@e5"), "e4@e5")
        self.assertNotIn("e7e5", {position.text(move) for move in position.legal_moves()})
        with self.assertRaises(IllegalMove):
            position.play("d7d5@e5")
        # The square the piece came from is free.
        self.assertEqual(position.play("d7d5@d7"), "d5@d7")
        self.assertEqual(self.finish("duck", "f1b5@h5 a7a6@h4 b5e8", "4k3/p7/8/8/8/8/8/4KB2 w - - 0 1"), ("king_taken", "white"))

    def test_chess960(self):
        for _ in range(50):
            back = shuffled_start().split("/")[0]
            self.assertEqual(sorted(back), sorted("rnbqkbnr"))
            self.assertNotEqual(back.index("b") % 2, back.rindex("b") % 2)
            self.assertTrue(back.index("r") < back.index("k") < back.rindex("r"))
        position = VARIANTS["chess960"]("4k3/8/8/8/8/8/8/5KR1 w K - 0 1")
        self.assertEqual(position.play("f1g1"), "O-O")
        self.assertEqual("".join(position.board[:8]), "     RK ")

    def test_horde(self):
        self.assertIn("a1a2", self.moves("horde", "4k3/8/8/8/8/8/8/P7 w - - 0 1"))
        self.assertIn("a1a3", self.moves("horde", "4k3/8/8/8/8/8/8/P7 w - - 0 1"))
        self.assertEqual(self.finish("horde", "b2b3 a4b3", "4k3/8/8/8/p7/8/1P6/8 w - - 0 1"), ("horde_eaten", "black"))

    def test_racing_kings(self):
        self.assertEqual(self.finish("racingkings", "a7a8", "8/K7/8/8/8/8/k7/8 w - - 0 1"), ("race", "white"))
        self.assertEqual(self.finish("racingkings", "a7a8 h7h8", "8/K6k/8/8/8/8/8/8 w - - 0 1"), ("race_tied", "draw"))
        self.assertEqual(self.finish("racingkings", "a7a8 h7h6", "8/K6k/8/8/8/8/8/8 w - - 0 1"), ("race", "white"))
        self.assertNotIn("a1h1", self.moves("racingkings", "8/8/8/7k/8/8/K7/R7 w - - 0 1"), "no checks")

    @unittest.skipUnless(shutil.which("node"), "Node plays the browser's part")
    def test_the_browser_plays_by_the_same_rules(self):
        script = Path(__file__).parent / "play_random_games.mjs"
        starts = json.dumps([shuffled_start() for _ in range(6)])
        output = subprocess.run(
            ["node", script, "6", "90"], input=starts, capture_output=True, text=True, check=True
        ).stdout
        games = json.loads(output)
        self.assertEqual({game["variant"] for game in games}, set(VARIANTS))
        for game in games:
            positions = [VARIANTS[game["variant"]](game["start"])]
            for legal, uci, notation, end in game["turns"]:
                position = positions[-1].copy()
                context = (game["variant"], game["start"], [turn[1] for turn in game["turns"]], uci)
                self.assertEqual(sorted(position.text(move) for move in position.legal_moves()), legal.split(), context)
                self.assertEqual(position.play(uci), notation, context)
                positions.append(position)
                self.assertEqual(ending(positions), tuple(end) if end else None, context)


if __name__ == "__main__":
    unittest.main()
