"""The rules of chess, enough to referee a game. The other modes are in chess_variants.py.

The browser shows moves with static/play/rules.js, which mirrors these two files, but the
server decides, because the result changes ratings. Moves are written like ``e2e4`` or
``e7e8q``. Squares are numbers from 0 (a1) to 63 (h8); pieces are FEN letters, upper case
for White.
"""

from __future__ import annotations

FILES = "abcdefgh"

KNIGHT_STEPS = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
STRAIGHT = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
SLIDES = {"b": DIAGONAL, "r": STRAIGHT, "q": STRAIGHT + DIAGONAL}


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
    start_fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    promotions = "qrbn"
    # Chess960 castles by moving the king onto its rook, because its steps can look like a normal move.
    castles_onto_rook = False

    def __init__(self, fen: str | None = None) -> None:
        rows, turn, castling, en_passant, quiet = (fen or self.start_fen).split()[:5]
        self.board: list[str] = []
        for row in reversed(rows.split("/")):
            for char in row:
                self.board.extend(" " * int(char) if char.isdigit() else char)
        self.white_to_move = turn == "w"
        self.castling = castling.replace("-", "")
        self.en_passant = None if en_passant == "-" else parse_square(en_passant)
        self.quiet_half_moves = int(quiet)
        # Where the rooks started, and the squares that end a castling right when something moves there.
        self.rooks: dict[str, int] = {}
        self.castling_squares: dict[int, str] = {}
        for right in self.castling:
            king = self.king(right.isupper())
            row = range(king // 8 * 8, king // 8 * 8 + 8)
            rook = "R" if right.isupper() else "r"
            found = [square for square in row if self.board[square] == rook]
            self.rooks[right] = found[-1] if right in "Kk" else found[0]
            for square in (king, self.rooks[right]):
                self.castling_squares[square] = self.castling_squares.get(square, "") + right

    def copy(self) -> Position:
        """Everything but the board is replaced when it changes, never edited, so it can be shared."""
        other = object.__new__(type(self))
        other.__dict__.update(self.__dict__)
        other.board = self.board[:]
        return other

    def key(self) -> tuple:
        """Equal for positions that count as repeated."""
        en_passant = self.en_passant
        if en_passant is not None and not any(
            target == en_passant and self.board[source] in "Pp" for source, target, _ in self.legal_moves()
        ):
            en_passant = None
        return "".join(self.board), self.white_to_move, self.castling, en_passant

    def king(self, white: bool) -> int | None:
        piece = "K" if white else "k"
        return self.board.index(piece) if piece in self.board else None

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
        king = self.king(white)
        return king is not None and self.is_attacked(king, not white)

    def is_enemy(self, square: int, white: bool) -> bool:
        piece = self.board[square]
        return piece.isalpha() and piece.isupper() != white

    def _candidate_moves(self):
        board, white = self.board, self.white_to_move
        for source, piece in enumerate(board):
            if not piece.isalpha() or piece.isupper() != white:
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
                            if self.is_enemy(target, white):
                                yield source, target, ""
                            break
                        target = _step(target, *direction)
            else:
                for step in KNIGHT_STEPS if kind == "n" else STRAIGHT + DIAGONAL:
                    target = _step(source, *step)
                    if target is not None and (board[target] == " " or self.is_enemy(target, white)):
                        yield source, target, ""
        yield from self._castling_moves()

    def may_step_twice(self, source: int) -> bool:
        return source // 8 == (1 if self.white_to_move else 6)

    def _pawn_moves(self, source: int):
        board, white = self.board, self.white_to_move
        forward = 1 if white else -1
        targets = []
        ahead = _step(source, 0, forward)
        if board[ahead] == " ":
            targets.append(ahead)
            if self.may_step_twice(source) and board[ahead + 8 * forward] == " ":
                targets.append(ahead + 8 * forward)
        for side in (-1, 1):
            target = _step(source, side, forward)
            if target is not None and (target == self.en_passant or self.is_enemy(target, white)):
                targets.append(target)
        for target in targets:
            for promotion in self.promotions if target // 8 in (0, 7) else ("",):
                yield source, target, promotion

    def _castling_moves(self):
        white = self.white_to_move
        king = self.king(white)
        for right in self.castling:
            if right.isupper() != white:
                continue
            rook = self.rooks[right]
            king_to, rook_to = self._castled(rook > king)
            squares = (king, rook, king_to, rook_to)
            if all(
                self.board[square] == " " for square in range(min(squares), max(squares) + 1) if square not in (king, rook)
            ) and not any(
                self.is_attacked(square, not white) for square in range(min(king, king_to), max(king, king_to) + 1)
            ):
                yield king, rook if self.castles_onto_rook else king_to, ""

    def _castled(self, short: bool) -> tuple[int, int]:
        """Where the king and the rook end up."""
        first = 0 if self.white_to_move else 56
        return (first + 6, first + 5) if short else (first + 2, first + 3)

    def is_castling(self, source: int, target: int) -> bool:
        piece = self.board[source]
        if piece not in "Kk":
            return False
        if self.castles_onto_rook:
            return self.board[target] == ("R" if piece == "K" else "r")
        return abs(target - source) == 2

    def legal_moves(self) -> list[tuple[int, int, str]]:
        return [] if self.goal() else self._safe_moves()

    def _safe_moves(self) -> list[tuple[int, int, str]]:
        moves = []
        for move in self._candidate_moves():
            after = self.copy()
            after.apply(move)
            if after.is_safe_for(self.white_to_move):
                moves.append(move)
        return moves

    def is_safe_for(self, white: bool) -> bool:
        """Whether the side that just moved was allowed to."""
        return not self.in_check(white)

    def apply(self, move: tuple) -> str:
        """Play a move without checking it. Returns the piece it took, or a space."""
        source, target, promotion = move[:3]
        board, white = self.board, self.white_to_move
        piece = board[source]
        is_pawn = piece in "Pp"
        if self.is_castling(source, target):
            king_to, rook_to = self._castled(target > source)
            rook = self.rooks[("K" if target > source else "Q") if white else ("k" if target > source else "q")]
            board[source] = board[rook] = " "
            board[king_to], board[rook_to] = piece, "R" if white else "r"
            taken = " "
        else:
            taken = board[target]
            if is_pawn and target == self.en_passant:
                behind = target + (-8 if white else 8)
                taken, board[behind] = board[behind], " "
            board[source] = " "
            board[target] = (promotion.upper() if white else promotion) if promotion else piece
        self.quiet_half_moves = 0 if is_pawn or taken != " " else self.quiet_half_moves + 1
        self.end_castling(source, target)
        # A pawn of the horde may also start on the first rank, where it cannot be taken in passing.
        is_double = is_pawn and abs(target - source) == 16 and source // 8 in (1, 6)
        self.en_passant = (source + target) // 2 if is_double else None
        self.white_to_move = not white
        return taken

    def end_castling(self, *squares: int) -> None:
        for square in squares:
            for right in self.castling_squares.get(square, ""):
                self.castling = self.castling.replace(right, "")

    def play(self, uci: str) -> str:
        """Play a legal move and return it in the usual notation, such as ``Nxf7+``."""
        legal = self.legal_moves()
        move = next((move for move in legal if self.text(move) == uci), None)
        if move is None:
            raise IllegalMove(uci)
        notation = self._notation(move, legal)
        self.apply(move)
        return notation + self._mark()

    def _mark(self) -> str:
        outcome = self.outcome()
        if outcome and outcome[1] != "draw":
            return "#"
        return "+" if self.in_check() else ""

    def text(self, move: tuple) -> str:
        return move_text(move)

    def parse(self, uci: str) -> tuple:
        return parse_move(uci)

    def _notation(self, move: tuple[int, int, str], legal: list[tuple[int, int, str]]) -> str:
        source, target, promotion = move
        piece = self.board[source].upper()
        if self.is_castling(source, target):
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

    def goal(self) -> tuple[str, str] | None:
        """Why the game is over although there may be moves left, and its result. Only other modes have this."""
        return None

    def stuck(self) -> tuple[str, str]:
        """What it means when the side to move has no moves."""
        if self.in_check():
            return "checkmate", "black" if self.white_to_move else "white"
        return "stalemate", "draw"

    def outcome(self) -> tuple[str, str] | None:
        """Reason and result if this position ends the game by itself."""
        goal = self.goal()
        if goal:
            return goal
        if not self.legal_moves():
            return self.stuck()
        return ("material", "draw") if self.is_dead() else None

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


def move_text(move: tuple) -> str:
    return square_name(move[0]) + square_name(move[1]) + move[2]


def parse_move(uci: str) -> tuple:
    return parse_square(uci[:2]), parse_square(uci[2:4]), uci[4:]


def ending(positions: list[Position]) -> tuple[str, str] | None:
    """Reason and result if the game is over in the last position, or None."""
    last = positions[-1]
    outcome = last.outcome()
    if outcome:
        return outcome
    if last.quiet_half_moves >= 100:
        return "fifty", "draw"
    # A position can only repeat since the last capture or pawn move.
    recent = positions[-1 - last.quiet_half_moves:][::-2]
    same_board = [position for position in recent if position.board == last.board]
    if len(same_board) >= 3 and sum(position.key() == last.key() for position in same_board) >= 3:
        return "repetition", "draw"
    return None
