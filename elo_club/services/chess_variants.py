"""Other ways to play on the same board. Each mode is chess with a few rules replaced.

The rules follow Lichess, and chess.com for the duck. Every rule here has a twin in
static/play/rules.js; tests/test_variants.py plays random games to keep them equal.

Moves are written as in chess_rules.py, with three additions: ``N@f3`` drops a piece from
the pocket, ``e1h1`` castles in Chess960 (the king onto its rook), and ``e2e4@d5`` moves a
piece and then puts the duck on d5.
"""

from __future__ import annotations

import random

from .chess_rules import DIAGONAL, STRAIGHT, IllegalMove, Position, _step, parse_square, square_name

DUCK = "*"
DROP = -1
HILL = {27, 28, 35, 36}


def neighbours(square: int) -> list[int]:
    return [near for step in STRAIGHT + DIAGONAL if (near := _step(square, *step)) is not None]


def side(white: bool) -> str:
    return "white" if white else "black"


class KingOfTheHill(Position):
    """A king that reaches one of the four middle squares wins."""

    def goal(self):
        for white in (True, False):
            if self.king(white) in HILL:
                return "hill", side(white)
        return None

    def is_dead(self) -> bool:
        return False

    def can_win(self, white: bool) -> bool:
        return True


class ThreeCheck(Position):
    """The third check wins."""

    def __init__(self, fen: str | None = None) -> None:
        super().__init__(fen)
        self.checks = (0, 0)  # Given by White, given by Black.

    def key(self) -> tuple:
        return *super().key(), self.checks

    def apply(self, move: tuple) -> str:
        taken = super().apply(move)
        if self.in_check():
            by_white, by_black = self.checks
            self.checks = (by_white, by_black + 1) if self.white_to_move else (by_white + 1, by_black)
        return taken

    def goal(self):
        if max(self.checks) >= 3:
            return "three_checks", side(self.checks[0] >= 3)
        return None

    def is_dead(self) -> bool:
        return not self.can_win(True) and not self.can_win(False)

    def can_win(self, white: bool) -> bool:
        return any(piece.isalpha() and piece not in "Kk" and piece.isupper() == white for piece in self.board)


class Atomic(Position):
    """Whatever takes explodes, together with its victim and every piece around it except pawns."""

    def is_attacked(self, square: int, by_white: bool) -> bool:
        # Nobody dares to blow up their own king, so kings that touch are safe.
        king = self.king(by_white)
        return king not in neighbours(square) and super().is_attacked(square, by_white)

    def _candidate_moves(self):
        for move in super()._candidate_moves():
            if self.board[move[0]] not in "Kk" or self.board[move[1]] == " ":
                yield move

    def is_safe_for(self, white: bool) -> bool:
        if self.king(white) is None:
            return False
        return self.king(not white) is None or not self.in_check(white)

    def apply(self, move: tuple) -> str:
        taken = super().apply(move)
        if taken != " ":
            blast = [move[1], *(near for near in neighbours(move[1]) if self.board[near] not in "Pp")]
            for square in blast:
                self.board[square] = " "
            self.end_castling(*blast)
        return taken

    def goal(self):
        for white in (True, False):
            if self.king(white) is None:
                return "explosion", side(not white)
        return None

    def can_win(self, white: bool) -> bool:
        mine, theirs = (
            [piece.lower() for piece in self.board if piece.isalpha() and piece not in "Kk" and piece.isupper() == color]
            for color in (white, not white)
        )
        # Something of the other side has to stand next to their king, or be cornered with two pieces.
        return bool(mine) and (bool(theirs) or len(mine) > 1 or mine[0] in "pq")

    def is_dead(self) -> bool:
        return not self.can_win(True) and not self.can_win(False)


class Crazyhouse(Position):
    """Pieces you take change sides. Drop them back on the board instead of moving."""

    def __init__(self, fen: str | None = None) -> None:
        super().__init__(fen)
        self.pockets = ("", "")  # White's and Black's, as letters such as "nppq".
        self.promoted = frozenset()  # Squares of pieces that turn back into pawns when taken.

    def key(self) -> tuple:
        return *super().key(), self.pockets, self.promoted

    def text(self, move: tuple) -> str:
        return f"{move[2].upper()}@{square_name(move[1])}" if move[0] == DROP else super().text(move)

    def parse(self, uci: str) -> tuple:
        return (DROP, parse_square(uci[2:]), uci[0].lower()) if uci[1] == "@" else super().parse(uci)

    def _candidate_moves(self):
        yield from super()._candidate_moves()
        for kind in dict.fromkeys(self.pockets[0 if self.white_to_move else 1]):
            for square, piece in enumerate(self.board):
                if piece == " " and (kind != "p" or square // 8 not in (0, 7)):
                    yield DROP, square, kind

    def apply(self, move: tuple) -> str:
        source, target, kind = move
        white = self.white_to_move
        if source == DROP:
            self.board[target] = kind.upper() if white else kind
            self._set_pocket(white, self.pockets[0 if white else 1].replace(kind, "", 1))
            self.en_passant = None
            self.quiet_half_moves = 0
            self.white_to_move = not white
            return " "
        castles = self.is_castling(source, target)
        taken = super().apply(move)
        if taken != " ":
            gained = "p" if target in self.promoted else taken.lower()
            self._set_pocket(white, "".join(sorted(self.pockets[0 if white else 1] + gained)))
        was_promoted = source in self.promoted
        self.promoted = self.promoted - {source, target}
        if (kind or was_promoted) and not castles:
            self.promoted |= {target}
        return taken

    def _set_pocket(self, white: bool, pocket: str) -> None:
        self.pockets = (pocket, self.pockets[1]) if white else (self.pockets[0], pocket)

    def _notation(self, move: tuple, legal: list) -> str:
        if move[0] == DROP:
            return self.text(move)
        return super()._notation(move, [other for other in legal if other[0] != DROP])

    def is_dead(self) -> bool:
        return False

    def can_win(self, white: bool) -> bool:
        return True


class Antichess(Position):
    """Lose everything. Taking is compulsory, and a king is just another piece."""

    start_fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1"
    promotions = "qrbnk"

    def in_check(self, white: bool | None = None) -> bool:
        return False

    def _safe_moves(self) -> list:
        moves = list(self._candidate_moves())
        captures = [move for move in moves if self.board[move[1]] != " " or self._takes_in_passing(move)]
        return captures or moves

    def _takes_in_passing(self, move: tuple) -> bool:
        return self.board[move[0]] in "Pp" and move[1] == self.en_passant

    def goal(self):
        if not any(piece.isalpha() and piece.isupper() == self.white_to_move for piece in self.board):
            return "all_gone", side(self.white_to_move)
        return None

    def stuck(self):
        return "stuck_wins", side(self.white_to_move)

    def is_dead(self) -> bool:
        """Bishops that live on different colours can never be taken."""
        tones = {True: set(), False: set()}
        for square, piece in enumerate(self.board):
            if piece.lower() == "b":
                tones[piece.isupper()].add((square % 8 + square // 8) % 2)
            elif piece != " ":
                return False
        return not tones[True] & tones[False]

    def can_win(self, white: bool) -> bool:
        return True


class DuckChess(Position):
    """After every move the player puts the duck on another empty square. Nothing passes the duck.
    There is no check: whoever takes the king wins."""

    def is_attacked(self, square: int, by_white: bool) -> bool:
        return False

    def parse(self, uci: str) -> tuple:
        move, _, duck = uci.partition("@")
        return *super().parse(move), parse_square(duck) if duck else None

    def apply(self, move: tuple) -> str:
        taken = super().apply(move)
        if len(move) > 3 and move[3] is not None:
            if DUCK in self.board:
                self.board[self.board.index(DUCK)] = " "
            self.board[move[3]] = DUCK
            # It also guards the square a pawn just jumped over.
            if move[3] == self.en_passant:
                self.en_passant = None
        return taken

    def play(self, uci: str) -> str:
        text, _, duck = uci.partition("@")
        legal = self.legal_moves()
        move = next((move for move in legal if self.text(move) == text), None)
        if move is None:
            raise IllegalMove(uci)
        after = self.copy()
        after.apply(move)
        # The duck only stays away when the king is gone. It has to move, so its own square is taken.
        allowed = {""} if after.goal() else {square_name(square) for square, piece in enumerate(after.board) if piece == " "}
        if duck not in allowed or uci.endswith("@"):
            raise IllegalMove(uci)
        notation = self._notation(move, legal)
        self.apply(self.parse(uci))
        return f"{notation}{'@' if duck else ''}{duck}{self._mark()}"

    def goal(self):
        for white in (True, False):
            if self.king(white) is None:
                return "king_taken", side(not white)
        return None

    def stuck(self):
        return "stuck_wins", side(self.white_to_move)

    def is_dead(self) -> bool:
        return False

    def can_win(self, white: bool) -> bool:
        return True


class Chess960(Position):
    """The back row is shuffled."""

    castles_onto_rook = True


class Horde(Position):
    """White has 36 pawns and no king. Black has to eat them all."""

    start_fen = "rnbqkbnr/pppppppp/8/1PP2PP1/PPPPPPPP/PPPPPPPP/PPPPPPPP/PPPPPPPP w kq - 0 1"

    def may_step_twice(self, source: int) -> bool:
        return super().may_step_twice(source) or (self.white_to_move and source // 8 == 0)

    def goal(self):
        return None if any(piece.isupper() for piece in self.board) else ("horde_eaten", "black")

    def is_dead(self) -> bool:
        return False

    def can_win(self, white: bool) -> bool:
        return True


class RacingKings(Position):
    """The first king on the last row wins. Giving check is not allowed."""

    start_fen = "8/8/8/8/8/8/krbnNBRK/qrbnNBRQ w - - 0 1"

    def is_safe_for(self, white: bool) -> bool:
        return not self.in_check(True) and not self.in_check(False)

    def goal(self):
        white, black = ((self.king(color) // 8 == 7) for color in (True, False))
        if white and black:
            return "race_tied", "draw"
        if black:
            return "race", "black"
        if white:
            # White moved first, so Black may still catch up.
            king = self.king(False)
            can_follow = not self.white_to_move and king // 8 == 6 and any(
                source == king and target // 8 == 7 for source, target, _ in self._safe_moves()
            )
            return None if can_follow else ("race", "white")
        return None

    def is_dead(self) -> bool:
        return False

    def can_win(self, white: bool) -> bool:
        return True


# In the order in which they are offered.
VARIANTS: dict[str, type[Position]] = {
    "standard": Position,
    "kingofthehill": KingOfTheHill,
    "atomic": Atomic,
    "duck": DuckChess,
    "crazyhouse": Crazyhouse,
    "threecheck": ThreeCheck,
    "antichess": Antichess,
    "chess960": Chess960,
    "horde": Horde,
    "racingkings": RacingKings,
}


def shuffled_start() -> str:
    """One of the 960 starts: bishops on both colours, the king between the rooks."""
    squares = list(range(8))
    row = [""] * 8

    def put(piece: str, choices: list[int]) -> None:
        square = random.choice(choices)
        row[square] = piece
        squares.remove(square)

    put("b", [0, 2, 4, 6])
    put("b", [1, 3, 5, 7])
    for piece in "qnn":
        put(piece, squares)
    for piece, square in zip("rkr", squares, strict=True):
        row[square] = piece
    back = "".join(row)
    return f"{back}/pppppppp/8/8/8/8/PPPPPPPP/{back.upper()} w KQkq - 0 1"


def replay(moves: list[str], variant: str = "standard", start_fen: str | None = None) -> list[Position]:
    """Every position of a game whose moves were already checked, the start included."""
    position = VARIANTS[variant](start_fen)
    positions = [position]
    for uci in moves:
        position = position.copy()
        position.apply(position.parse(uci))
        positions.append(position)
    return positions
