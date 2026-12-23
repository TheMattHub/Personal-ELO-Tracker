"""Names for the openings people are likely to play. The longest matching line wins."""

from __future__ import annotations

_LINES = """
e4 | B00 | King's Pawn Opening
e4 e5 | C20 | Open Game
e4 e5 Qh5 | C20 | Wayward Queen Attack
e4 e5 Ke2 | C20 | Bongcloud Attack
e4 e5 f4 | C30 | King's Gambit
e4 e5 f4 exf4 | C33 | King's Gambit Accepted
e4 e5 f4 d5 | C31 | Falkbeer Countergambit
e4 e5 Bc4 | C23 | Bishop's Opening
e4 e5 Nc3 | C25 | Vienna Game
e4 e5 Nc3 Nf6 f4 | C29 | Vienna Gambit
e4 e5 d4 | C21 | Center Game
e4 e5 d4 exd4 c3 | C21 | Danish Gambit
e4 e5 Nf3 | C40 | King's Knight Opening
e4 e5 Nf3 f5 | C40 | Latvian Gambit
e4 e5 Nf3 d6 | C41 | Philidor Defense
e4 e5 Nf3 f6 | C40 | Damiano Defense
e4 e5 Nf3 Nf6 | C42 | Petrov's Defense
e4 e5 Nf3 Nc6 | C44 | King's Knight Opening
e4 e5 Nf3 Nc6 c3 | C44 | Ponziani Opening
e4 e5 Nf3 Nc6 d4 | C44 | Scotch Game
e4 e5 Nf3 Nc6 d4 exd4 Nxd4 | C45 | Scotch Game
e4 e5 Nf3 Nc6 d4 exd4 Bc4 | C44 | Scotch Gambit
e4 e5 Nf3 Nc6 Nc3 | C46 | Three Knights Opening
e4 e5 Nf3 Nc6 Nc3 Nf6 | C47 | Four Knights Game
e4 e5 Nf3 Nc6 Bc4 | C50 | Italian Game
e4 e5 Nf3 Nc6 Bc4 Nf6 | C55 | Two Knights Defense
e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7 | C57 | Fried Liver Attack
e4 e5 Nf3 Nc6 Bc4 Bc5 | C50 | Giuoco Piano
e4 e5 Nf3 Nc6 Bc4 Bc5 b4 | C51 | Evans Gambit
e4 e5 Nf3 Nc6 Bb5 | C60 | Ruy Lopez
e4 e5 Nf3 Nc6 Bb5 Nf6 | C65 | Ruy Lopez, Berlin Defense
e4 e5 Nf3 Nc6 Bb5 a6 | C70 | Ruy Lopez, Morphy Defense
e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 | C68 | Ruy Lopez, Exchange Variation
e4 c5 | B20 | Sicilian Defense
e4 c5 c3 | B22 | Sicilian Defense, Alapin Variation
e4 c5 d4 cxd4 c3 | B21 | Sicilian Defense, Smith-Morra Gambit
e4 c5 Nc3 | B23 | Sicilian Defense, Closed
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 | B90 | Sicilian Defense, Najdorf Variation
e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 | B70 | Sicilian Defense, Dragon Variation
e4 e6 | C00 | French Defense
e4 e6 d4 d5 e5 | C02 | French Defense, Advance Variation
e4 e6 d4 d5 exd5 | C01 | French Defense, Exchange Variation
e4 c6 | B10 | Caro-Kann Defense
e4 c6 d4 d5 e5 | B12 | Caro-Kann Defense, Advance Variation
e4 c6 d4 d5 exd5 | B13 | Caro-Kann Defense, Exchange Variation
e4 d5 | B01 | Scandinavian Defense
e4 d6 | B07 | Pirc Defense
e4 g6 | B06 | Modern Defense
e4 Nf6 | B02 | Alekhine's Defense
e4 Nc6 | B00 | Nimzowitsch Defense
e4 b6 | B00 | Owen's Defense
e4 a6 | B00 | St. George Defense
d4 | A40 | Queen's Pawn Opening
d4 d5 | D00 | Closed Game
d4 d5 Bf4 | D00 | London System
d4 d5 Nf3 Nf6 Bf4 | D02 | London System
d4 Nf6 Nf3 e6 Bf4 | A46 | London System
d4 Nf6 Bf4 | A45 | London System
d4 d5 e4 | D00 | Blackmar-Diemer Gambit
d4 d5 c4 | D06 | Queen's Gambit
d4 d5 c4 dxc4 | D20 | Queen's Gambit Accepted
d4 d5 c4 e6 | D30 | Queen's Gambit Declined
d4 d5 c4 c6 | D10 | Slav Defense
d4 d5 c4 e5 | D08 | Albin Countergambit
d4 Nf6 | A45 | Indian Defense
d4 Nf6 Bg5 | A45 | Trompowsky Attack
d4 Nf6 c4 e6 Nc3 Bb4 | E20 | Nimzo-Indian Defense
d4 Nf6 c4 e6 Nf3 b6 | E12 | Queen's Indian Defense
d4 Nf6 c4 e6 g3 | E00 | Catalan Opening
d4 Nf6 c4 g6 | E60 | King's Indian Defense
d4 Nf6 c4 g6 Nc3 d5 | D80 | Gruenfeld Defense
d4 Nf6 c4 c5 | A56 | Benoni Defense
d4 Nf6 c4 c5 d5 b5 | A57 | Benko Gambit
d4 Nf6 c4 e5 | A51 | Budapest Gambit
d4 f5 | A80 | Dutch Defense
d4 e5 | A40 | Englund Gambit
c4 | A10 | English Opening
Nf3 | A04 | Reti Opening
Nf3 d5 g3 | A07 | King's Indian Attack
f4 | A02 | Bird Opening
b3 | A01 | Nimzo-Larsen Attack
b4 | A00 | Polish Opening
g4 | A00 | Grob Opening
g3 | A00 | Hungarian Opening
Nc3 | A00 | Van Geet Opening
f3 | A00 | Barnes Opening
h4 | A00 | Kadas Opening
a4 | A00 | Ware Opening
"""

OPENINGS = {
    line: (code, name)
    for line, code, name in (entry.split(" | ") for entry in _LINES.strip().splitlines())
}


def find_opening(notation: list[str]) -> tuple[str | None, str | None]:
    """``(code, name)`` for a game's moves, or two Nones."""
    moves = [move.rstrip("+#") for move in notation[:12]]
    for length in range(len(moves), 0, -1):
        found = OPENINGS.get(" ".join(moves[:length]))
        if found:
            return found
    return None, None
