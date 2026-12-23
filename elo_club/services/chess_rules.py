"""The rules of chess, enough to referee a game.

The browser shows moves with chess.js, but the server decides, because the result
changes ratings. Moves are written like ``e2e4`` or ``e7e8q``. Squares are numbers
from 0 (a1) to 63 (h8); pieces are FEN letters, upper case for White.
"""

from __future__ import annotations

START_BOARD = list("RNBQKBNR" + "P" * 8 + " " * 32 + "p" * 8 + "rnbqkbnr")
FILES = "abcdefgh"

KNIGHT_STEPS = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
STRAIGHT = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
SLIDES = {"b": DIAGONAL, "r": STRAIGHT, "q": STRAIGHT + DIAGONAL}

# Moving from or to one of these squares ends the castling right.
CASTLING_SQUARES = {0: "Q", 7: "K", 4: "KQ", 56: "q", 63: "k", 60: "kq"}


class IllegalMove(ValueError):
    pass


def square_name(square: int) -> str:
    return FILES[square % 8] + str(square // 8 + 1)


def parse_square(name: str) -> int:
    return FILES.index(name[0]) + 8 * (int(name[1]) - 1)


def _step(square: int, file_step: int, rank_step: int) -> int | None:
    file, rank = square % 8 + file_step, square // 8 + rank_step
    return rank * 8 + file if 0 <= file < 8 and 0 <= rank < 8 else None


class Position:
    def __init__(self) -> None:
        self.board = list(START_BOARD)
        self.white_to_move = True
        self.castling = "KQkq"
        self.en_passant: int | None = None
        self.quiet_half_moves = 0

    @classmethod
    def from_fen(cls, fen: str) -> Position:
        rows, turn, castling, en_passant, quiet = fen.split()[:5]
        position = cls()
        position.board = []
        for row in reversed(rows.split("/")):
            for char in row:
                position.board.extend(" " * int(char) if char.isdigit() else char)
        position.white_to_move = turn == "w"
        position.castling = castling.replace("-", "")
        position.en_passant = None if en_passant == "-" else parse_square(en_passant)
        position.quiet_half_moves = int(quiet)
        return position

    def copy(self) -> Position:
        other = Position.__new__(Position)
        other.board = self.board[:]
        other.white_to_move = self.white_to_move
        other.castling = self.castling
        other.en_passant = self.en_passant
        other.quiet_half_moves = self.quiet_half_moves
        return other

    def key(self) -> tuple:
        """Equal for positions that count as repeated."""
        en_passant = self.en_passant
        if en_passant is not None and not any(
            target == en_passant and self.board[source] in "Pp" for source, target, _ in self.legal_moves()
        ):
            en_passant = None
        return "".join(self.board), self.white_to_move, self.castling, en_passant

    def is_attacked(self, square: int, by_white: bool) -> bool:
        board = self.board

        def holds(target: int | None, piece: str) -> bool:
            return target is not None and board[target] == (piece.upper() if by_white else piece)

        behind = -1 if by_white else 1
        if any(holds(_step(square, side, behind), "p") for side in (-1, 1)):
            return True
        if any(holds(_step(square, *step), "n") for step in KNIGHT_STEPS):
            return True
        if any(holds(_step(square, *step), "k") for step in STRAIGHT + DIAGONAL):
            return True
        for slider, directions in (("r", STRAIGHT), ("b", DIAGONAL)):
            attackers = (slider.upper() + "Q") if by_white else (slider + "q")
            for direction in directions:
                target = _step(square, *direction)
                while target is not None and board[target] == " ":
                    target = _step(target, *direction)
                if target is not None and board[target] in attackers:
                    return True
        return False

    def in_check(self, white: bool | None = None) -> bool:
        white = self.white_to_move if white is None else white
        return self.is_attacked(self.board.index("K" if white else "k"), not white)

    def _candidate_moves(self):
        board, white = self.board, self.white_to_move
        for source, piece in enumerate(board):
            if piece == " " or piece.isupper() != white:
                continue
            kind = piece.lower()
            if kind == "p":
                yield from self._pawn_moves(source)
            elif kind in SLIDES:
                for direction in SLIDES[kind]:
                    target = _step(source, *direction)
                    while target is not None:
                        if board[target] == " ":
                            yield source, target, ""
                        else:
                            if board[target].isupper() != white:
                                yield source, target, ""
                            break
                        target = _step(target, *direction)
            else:
                for step in KNIGHT_STEPS if kind == "n" else STRAIGHT + DIAGONAL:
                    target = _step(source, *step)
                    if target is not None and (board[target] == " " or board[target].isupper() != white):
                        yield source, target, ""
        yield from self._castling_moves()

    def _pawn_moves(self, source: int):
        board, white = self.board, self.white_to_move
        forward = 1 if white else -1
        targets = []
        ahead = _step(source, 0, forward)
        if board[ahead] == " ":
            targets.append(ahead)
            if source // 8 == (1 if white else 6) and board[ahead + 8 * forward] == " ":
                targets.append(ahead + 8 * forward)
        for side in (-1, 1):
            target = _step(source, side, forward)
            if target is not None and (
                target == self.en_passant or (board[target] != " " and board[target].isupper() != white)
            ):
                targets.append(target)
        for target in targets:
            for promotion in "qrbn" if target // 8 in (0, 7) else ("",):
                yield source, target, promotion

    def _castling_moves(self):
        white = self.white_to_move
        king = 4 if white else 60
        for right, between, passed, target in (
            ("K", (king + 1, king + 2), (king, king + 1), king + 2),
            ("Q", (king - 1, king - 2, king - 3), (king, king - 1), king - 2),
        ):
            if (
                (right if white else right.lower()) in self.castling
                and all(self.board[square] == " " for square in between)
                and not any(self.is_attacked(square, not white) for square in passed)
            ):
                yield king, target, ""

    def legal_moves(self) -> list[tuple[int, int, str]]:
        moves = []
        for move in self._candidate_moves():
            after = self.copy()
            after.apply(move)
            if not after.in_check(self.white_to_move):
                moves.append(move)
        return moves

    def apply(self, move: tuple[int, int, str]) -> None:
        """Play a move without checking it."""
        source, target, promotion = move
        board, white = self.board, self.white_to_move
        piece = board[source]
        is_pawn = piece in "Pp"
        self.quiet_half_moves = 0 if is_pawn or board[target] != " " else self.quiet_half_moves + 1
        if is_pawn and target == self.en_passant:
            board[target + (-8 if white else 8)] = " "
        if piece in "Kk" and abs(target - source) == 2:
            rook_from, rook_to = (target + 1, target - 1) if target > source else (target - 2, target + 1)
            board[rook_to], board[rook_from] = board[rook_from], " "
        board[source] = " "
        board[target] = (promotion.upper() if white else promotion) if promotion else piece
        for square in (source, target):
            for right in CASTLING_SQUARES.get(square, ""):
                self.castling = self.castling.replace(right, "")
        self.en_passant = (source + target) // 2 if is_pawn and abs(target - source) == 16 else None
        self.white_to_move = not white

    def play(self, uci: str) -> str:
        """Play a legal move and return it in the usual notation, such as ``Nxf7+``."""
        legal = self.legal_moves()
        move = next((move for move in legal if move_text(move) == uci), None)
        if move is None:
            raise IllegalMove(uci)
        notation = self._notation(move, legal)
        self.apply(move)
        if self.in_check():
            notation += "+" if self.legal_moves() else "#"
        return notation

    def _notation(self, move: tuple[int, int, str], legal: list[tuple[int, int, str]]) -> str:
        source, target, promotion = move
        piece = self.board[source].upper()
        if piece == "K" and abs(target - source) == 2:
            return "O-O" if target > source else "O-O-O"
        captures = self.board[target] != " " or (piece == "P" and target == self.en_passant)
        if piece == "P":
            start = square_name(source)[0] if captures else ""
        else:
            rivals = [
                other for other, to, _ in legal
                if to == target and other != source and self.board[other] == self.board[source]
            ]
            start = piece
            if rivals:
                name = square_name(source)
                if all(other % 8 != source % 8 for other in rivals):
                    start += name[0]
                elif all(other // 8 != source // 8 for other in rivals):
                    start += name[1]
                else:
                    start += name
        return f"{start}{'x' if captures else ''}{square_name(target)}{'=' + promotion.upper() if promotion else ''}"

    def can_win(self, white: bool) -> bool:
        """Whether a side has more than a king with a single knight or bishop."""
        pieces = [piece.lower() for piece in self.board if piece != " " and piece.isupper() == white]
        return len(pieces) > 2 or any(piece in "pqr" for piece in pieces)

    def is_dead(self) -> bool:
        """No checkmate is possible: king against king, plus at most one minor piece or same-coloured bishops."""
        minors = [(piece.lower(), (square % 8 + square // 8) % 2)
                  for square, piece in enumerate(self.board) if piece not in " Kk"]
        if any(kind not in "bn" for kind, _ in minors):
            return False
        return len(minors) <= 1 or (all(kind == "b" for kind, _ in minors) and len({tone for _, tone in minors}) == 1)


def move_text(move: tuple[int, int, str]) -> str:
    return square_name(move[0]) + square_name(move[1]) + move[2]


def parse_move(uci: str) -> tuple[int, int, str]:
    return parse_square(uci[:2]), parse_square(uci[2:4]), uci[4:]


def replay(moves: list[str]) -> list[Position]:
    """Every position of a game whose moves were already checked, the start included."""
    position = Position()
    positions = [position]
    for uci in moves:
        position = position.copy()
        position.apply(parse_move(uci))
        positions.append(position)
    return positions


def ending(positions: list[Position]) -> str | None:
    """Why the game is over in the last position, or None."""
    last = positions[-1]
    if not last.legal_moves():
        return "checkmate" if last.in_check() else "stalemate"
    if last.is_dead():
        return "material"
    if last.quiet_half_moves >= 100:
        return "fifty"
    # A position can only repeat since the last capture or pawn move.
    recent = positions[-1 - last.quiet_half_moves:][::-2]
    same_board = [position for position in recent if position.board == last.board]
    if len(same_board) >= 3 and sum(position.key() == last.key() for position in same_board) >= 3:
        return "repetition"
    return None
