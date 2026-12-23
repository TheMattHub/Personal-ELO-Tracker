"""Draw every avatar and achievement medal as SVG into elo_club/static/icons.

The drawings share a few parts (pieces, faces, medals), so a new icon is a few lines:
add a function to AVATARS or EMBLEMS and run this script. Every achievement in
elo_club/definitions.py needs an emblem for its family; its level picks the variant.
"""

from __future__ import annotations

import math
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "elo_club" / "static" / "icons"

INK = "#2b1b12"
CREAM, CREAM_SHADE = "#fff3dc", "#e9d0a2"
DARK, DARK_SHADE = "#54474a", "#3b3134"
GOLD, GOLD_SHADE = "#f7bf3f", "#d98f1c"
RED, TEAL, PLUM, BLUE = "#d9573a", "#3aa39b", "#8b62b3", "#6fc3e8"
GREEN, PINK, BROWN, STEEL = "#5fae62", "#f29bab", "#9a5f37", "#cfd8dd"


# --- Basic shapes ----------------------------------------------------------


def path(d, fill="none", stroke=INK, width=3.4, extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" {extra}/>'


def line(d, stroke=INK, width=3.4):
    return path(d, "none", stroke, width)


def flat(d, fill):
    return f'<path d="{d}" fill="{fill}" stroke="none"/>'


def circle(x, y, r, fill, stroke=INK, width=3.4):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def ellipse(x, y, rx, ry, fill, stroke=INK, width=3.4):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def rect(x, y, w, h, r, fill, stroke=INK, width=3.4):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def place(shape, x=0, y=0, scale=1.0, turn=0):
    """Scale and turn a 100x100 drawing around its centre, then move it."""
    return f'<g transform="translate({50 + x} {50 + y}) rotate({turn}) scale({scale}) translate(-50 -50)">{shape}</g>'


def star(x, y, r, fill=GOLD, points=5, inner=0.48, width=2.6, stroke=INK):
    corners = []
    for index in range(points * 2):
        radius = r if index % 2 == 0 else r * inner
        angle = math.pi * index / points - math.pi / 2
        corners.append(f"{x + radius * math.cos(angle):.1f} {y + radius * math.sin(angle):.1f}")
    return path("M" + "L".join(corners) + "Z", fill, stroke, width)


def sparkle(x, y, r, fill="#fff6d8"):
    return flat(f"M{x} {y - r}Q{x} {y} {x + r} {y}Q{x} {y} {x} {y + r}Q{x} {y} {x - r} {y}Q{x} {y} {x} {y - r}Z", fill)


# --- Faces -----------------------------------------------------------------


def face(mood, x, y, s=1.0, ink=INK):
    eye = lambda dx, r=2.5: f'<circle cx="{dx}" cy="-2" r="{r}" fill="{ink}"/>'  # noqa: E731
    dots = eye(-6) + eye(6)
    blush = f'<circle cx="-10.5" cy="3.5" r="2.6" fill="{RED}" opacity=".45"/><circle cx="10.5" cy="3.5" r="2.6" fill="{RED}" opacity=".45"/>'
    mouth = lambda d, fill="none": path(d, fill, ink, 2.4)  # noqa: E731
    moods = {
        "smile": dots + blush + mouth("M-4.5 4Q0 8.5 4.5 4"),
        "grin": dots + blush + mouth("M-6 3H6Q5 10.5 0 10.5T-6 3Z", "#fff"),
        "smug": mouth("M-9-3H-3M3-3H9") + eye(-5, 2) + eye(7, 2) + mouth("M-3 6Q3 7.5 6 3"),
        "wink": eye(-6) + mouth("M3-2Q6-5 9-2") + blush + mouth("M-4.5 4Q0 8.5 4.5 4"),
        "cool": f'<path d="M-12-6H12V-3Q11 3 6.500 3T1-3H-1Q-1 3-6 3T-12-3Z" fill="{ink}"/>' + mouth("M-3 7.500Q2 9.500 5 6"),
        "shock": f'<circle cx="-6" cy="-3" r="4.200" fill="#fff" stroke="{ink}" stroke-width="2"/><circle cx="6" cy="-3" r="4.200" fill="#fff" stroke="{ink}" stroke-width="2"/>'
        + f'<circle cx="-6" cy="-3" r="1.500" fill="{ink}"/><circle cx="6" cy="-3" r="1.500" fill="{ink}"/><ellipse cx="0" cy="7.500" rx="3" ry="4" fill="{ink}"/>',
        "sad": dots + mouth("M-4.500 8Q0 3.500 4.500 8") + mouth("M-10-7L-5-8.500M10-7L5-8.500"),
        "cry": dots + mouth("M-4.500 8Q0 3.500 4.500 8") + f'<path d="M8 1Q12 7 8 8.500T8 1Z" fill="{BLUE}"/>' + mouth("M-10-7L-5-8.500M10-7L5-8.500"),
        "angry": dots + mouth("M-10-8L-4-5M10-8L4-5") + mouth("M-4 7Q0 4 4 7"),
        "dead": mouth("M-9-5L-4 0M-4-5L-9 0M4-5L9 0M9-5L4 0") + mouth("M-4 7Q-2 5 0 7T4 7"),
        "sleepy": mouth("M-9-2Q-6 1-3-2M3-2Q6 1 9-2") + blush + f'<circle cx="0" cy="6" r="2" fill="{ink}"/>',
    }
    return f'<g transform="translate({x} {y}) scale({s})">{moods[mood]}</g>'


# --- Chess pieces, standing on y = 92 --------------------------------------


def tones(dark):
    return (DARK, DARK_SHADE, CREAM) if dark else (CREAM, CREAM_SHADE, INK)


def foot(fill, shade, half=27):
    return rect(50 - half, 80, half * 2, 12, 5, fill) + flat(f"M{50 + half - 14} 82H{50 + half - 5}Q{50 + half - 2} 82 {50 + half - 2} 86T{50 + half - 6} 90H{50 + half - 14}Z", shade)


def pawn(mood="smile", dark=False):
    fill, shade, ink = tones(dark)
    return (
        path("M35 80Q43 68 41 55H59Q57 68 65 80Z", fill) + flat("M54 57H57Q56 68 62 78H54Z", shade)
        + foot(fill, shade) + ellipse(50, 55, 16, 5, fill)
        + circle(50, 32, 22, fill) + flat("M60 14.500A20 20 0 0 1 58 50.500A26 26 0 0 0 60 14.500Z", shade)
        + face(mood, 48, 33, 1.1, ink)
    )


def rook(mood="smug", dark=False):
    fill, shade, ink = tones(dark)
    return (
        path("M31 80L34 38H66L69 80Z", fill) + flat("M58 40H64L67 78H60Z", shade) + foot(fill, shade, 29)
        + path("M25 12H37V20H44V12H56V20H63V12H75V32Q75 38 69 38H31Q25 38 25 32Z", fill) + flat("M66 14H73V32Q73 36 68 36H64Q67 30 66 14Z", shade)
        + face(mood, 48, 57, 1.1, ink)
    )


def skirt(fill, shade):
    return path("M34 80Q42 62 28 42Q50 34 72 42Q58 62 66 80Z", fill) + flat("M62 41L69 43.500Q57 62 63 78H55Q53 62 62 41Z", shade)


def king(mood="smile", dark=False):
    fill, shade, ink = tones(dark)
    return (
        skirt(fill, shade) + foot(fill, shade)
        + path("M46 8H54V14H61V21H54V29H46V21H39V14H46Z", GOLD, width=3)
        + path("M27 43Q27 27 50 27T73 43Q50 34 27 43Z", GOLD) + face(mood, 49, 54, 1.05, ink)
    )


def queen(mood="wink", dark=False):
    fill, shade, ink = tones(dark)
    return (
        skirt(fill, shade) + foot(fill, shade)
        + path("M27 43L20 18L35 29L50 11L65 29L80 18L73 43Q50 34 27 43Z", GOLD)
        + circle(20, 17, 4, RED, width=2.8) + circle(50, 10, 4.5, RED, width=2.8) + circle(80, 17, 4, RED, width=2.8)
        + face(mood, 49, 54, 1.05, ink)
    )


def bishop(mood="sleepy", dark=False):
    fill, shade, ink = tones(dark)
    return (
        path("M34 80Q43 70 42 58H58Q57 70 66 80Z", fill) + flat("M54 60H56Q56 70 62 78H54Z", shade) + foot(fill, shade)
        + path("M50 13Q74 30 70 46Q67 57 50 57T30 46Q26 30 50 13Z", fill) + flat("M57 20Q71 32 68 45Q66 53 56 55Q66 40 57 20Z", shade)
        + circle(50, 10, 4.5, GOLD, width=3) + ellipse(50, 58, 16, 4.5, fill)
        + line("M56 21L49 31", RED, 4) + face(mood, 48, 42, 1.0, ink)
    )


def knight(mood="proud", dark=False):
    fill, shade, ink = tones(dark)
    mane = RED if not dark else TEAL
    eye = {
        "proud": f'<circle cx="44" cy="35" r="3.200" fill="{ink}"/>' + line("M38 27L48 28", ink, 2.8),
        "cool": f'<path d="M32 30L55 28L54 34Q52 40 45 39T38 33Z" fill="{INK}"/>' + line("M54 29L68 27", INK, 3),
        "shock": f'<circle cx="44" cy="34" r="5.500" fill="#fff" stroke="{INK}" stroke-width="2.400"/><circle cx="44" cy="34" r="2" fill="{INK}"/>',
    }[mood]
    return (
        path("M52 13Q80 14 80 48Q80 66 73 80H60Z", mane)
        + path("M31 80Q31 66 43 57Q36 57 31 61Q22 65 17 57Q13 50 20 43Q28 35 32 24Q36 17 44 16L46 6L55 15Q72 22 70 48Q69 64 72 80Z", fill)
        + flat("M58 19Q70 27 68 48Q67 64 69 78H61Q58 62 62 48Q64 30 58 19Z", shade)
        + foot(fill, shade) + eye + f'<circle cx="22" cy="51" r="2" fill="{ink}"/>' + line("M24 58Q29 57 32 54", ink, 2.6)
    )


# --- Props -----------------------------------------------------------------


def crown(x=0, y=0, s=1.0, turn=0):
    shape = (
        path("M20 72L13 34L33 50L50 24L67 50L87 34L80 72Z", GOLD) + flat("M69 53L83 40L77 70H64Z", GOLD_SHADE)
        + path("M20 72H80V82Q80 84 78 84H22Q20 84 20 82Z", GOLD) + circle(50, 63, 5, RED, width=2.6)
        + circle(13, 33, 5, TEAL, width=3) + circle(50, 22, 5.5, RED, width=3) + circle(87, 33, 5, TEAL, width=3)
    )
    return place(shape, x, y, s, turn)


def cup(mood="smile", fill=CREAM, steam=True, coffee=BROWN):
    steam_lines = line("M36 24Q31 18 36 12T36 2M52 24Q47 18 52 12T52 2", "#fff", 4.5) if steam else ""
    return (
        steam_lines + line("M72 44Q92 42 88 58T66 70", INK, 11) + line("M72 44Q92 42 88 58T66 70", fill, 4.5)
        + ellipse(45, 87, 36, 6, fill) + path("M14 34H76Q77 84 45 84T14 34Z", fill)
        + flat("M64 38H73Q72 78 50 82Q66 66 64 38Z", CREAM_SHADE) + ellipse(45, 34, 31, 7, coffee) + face(mood, 43, 58, 1.35)
    )


def pizza(mood="smile", bitten=False):
    bite = flat("M73 10Q60 16 64 26Q56 32 66 38Q70 46 84 42L98 30L90 4Z", "BITE") if bitten else ""
    shape = (
        path("M8 26Q50 2 92 26L52 94Q50 97 48 94Z", GOLD) + path("M8 26Q50 2 92 26L87 36Q50 16 13 36Z", BROWN)
        + circle(34, 38, 6.500, RED, width=2.8) + circle(66, 40, 6.500, RED, width=2.8) + circle(51, 78, 4.800, RED, width=2.8)
        + face(mood, 50, 54, 1.2)
    )
    return shape + bite


def cake(mood="grin"):
    return (
        ellipse(50, 88, 44, 7, STEEL) + path("M12 44H88V80Q88 86 82 86H18Q12 86 12 80Z", BROWN) + rect(12, 62, 76, 7, 0, CREAM, width=2.8)
        + path("M12 44Q12 28 50 28T88 44V50Q84 58 79 50Q74 62 68 51Q62 59 56 51Q50 64 44 51Q38 58 32 51Q26 61 21 50Q16 57 12 50Z", PINK)
        + circle(50, 21, 8, RED) + line("M51 13Q53 6 60 5", INK, 3) + face(mood, 50, 42, 1.05)
    )


def flame(s=1.0, x=0, y=0):
    return place(
        path("M50 4Q56 22 72 34Q90 50 84 70Q76 95 50 95T16 70Q12 52 26 38Q28 48 34 50Q34 22 50 4Z", RED)
        + flat("M52 34Q56 48 66 56Q74 66 70 76Q64 90 50 90T30 74Q30 64 37 58Q42 62 44 62Q43 46 52 34Z", GOLD), x, y, s)


def swords():
    blade = (
        path("M46 4H54V62H46Z", STEEL) + flat("M50.500 6H52.500V60H50.500Z", "#9fb0b8") + path("M46 5L50-3L54 5Z", STEEL)
        + rect(33, 61, 34, 7, 3.5, GOLD) + rect(46, 68, 8, 16, 2, BROWN) + circle(50, 87, 5.5, GOLD)
    )
    return place(blade, 0, 2, 0.98, 42) + place(blade, 0, 2, 0.98, -42)


def shield(inner):
    return path("M50 6Q68 18 88 18Q90 70 50 95Q10 70 12 18Q32 18 50 6Z", TEAL) + path("M50 17Q64 26 78 27Q78 64 50 84Q22 64 22 27Q36 26 50 17Z", CREAM, width=2.8) + inner


def trophy(mood="grin"):
    return (
        line("M26 24Q8 22 12 38T33 54M74 24Q92 22 88 38T67 54", INK, 11) + line("M26 24Q8 22 12 38T33 54M74 24Q92 22 88 38T67 54", GOLD, 4.500)
        + path("M44 60H56V76H44Z", GOLD_SHADE) + path("M24 12H76Q78 64 50 64T24 12Z", GOLD) + flat("M64 14H73Q74 56 54 62Q66 46 64 14Z", GOLD_SHADE)
        + rect(29, 76, 42, 14, 4, BROWN) + face(mood, 48, 35, 1.25)
    )


def clock(mood="smile"):
    return (
        rect(44, 4, 12, 12, 3, RED) + line("M80 18L87 25", INK, 7) + line("M22 84L15 93M78 84L85 93", INK, 6)
        + circle(50, 54, 38, GOLD) + circle(50, 54, 29, CREAM, width=3) + line("M50 29V33M50 75V79M25 54H29M71 54H75", INK, 3)
        + line("M50 47V37M50 47L60 41", RED, 3.6) + face(mood, 50, 57, 1.15)
    )


def snail():
    return (
        path("M8 84Q8 74 20 73Q15 60 18 48Q22 40 30 46Q36 58 38 70Q60 62 84 74Q95 80 93 87H12Q8 87 8 84Z", CREAM)
        + line("M20 47L14 32M28 46L31 31", INK, 3.4) + circle(14, 30, 4.5, "#fff", width=2.8) + circle(31, 29, 4.5, "#fff", width=2.8)
        + f'<circle cx="13" cy="30" r="1.700" fill="{INK}"/><circle cx="30" cy="29" r="1.700" fill="{INK}"/>' + line("M18 60Q23 64 28 60", INK, 2.6)
        + circle(61, 50, 27, RED) + line("M61 50Q61 43 67 45T70 58Q62 66 53 60T50 40Q60 30 72 36", GOLD, 5)
    )


def bolt(mood="grin"):
    return path("M60 3L16 56H42L34 97L86 40H57Z", GOLD) + flat("M57 11L60 40H78L42 82L47 56L52 50Z", GOLD_SHADE) + face(mood, 48, 47, 1.05)


SUITS = {
    "spade": "M0-12Q14 0 10 7Q6 12 1 7Q2 12 5 14H-5Q-2 12-1 7Q-6 12-10 7Q-14 0 0-12Z",
    "heart": "M0 12Q-14 2-11-6Q-6-13 0-5Q6-13 11-6Q14 2 0 12Z",
    "diamond": "M0-13L9 0L0 13L-9 0Z",
    "club": "M0-13A6 6 0 0 1 5-3A6 6 0 1 1 1 6Q2 11 5 13H-5Q-2 11-1 6A6 6 0 1 1-5-3A6 6 0 0 1 0-13Z",
}


def suit(name, x, y, s, fill):
    return f'<path transform="translate({x} {y}) scale({s})" d="{SUITS[name]}" fill="{fill}"/>'


def card(name, color, middle):
    page = rect(18, 5, 64, 90, 9, CREAM) + flat("M74 8Q79 9 79 14V86Q79 91 74 92Z", CREAM_SHADE)
    return place(page + suit(name, 30, 20, 0.75, color) + suit(name, 70, 80, 0.75, color) + middle, 0, 0, 1, -7)


# --- Avatars ---------------------------------------------------------------


def gambit():
    hook = line("M50 2V24", STEEL, 3) + line("M50 22V66Q50 84 34 82T24 66L32 72", INK, 9) + line("M50 22V66Q50 84 34 82T24 66L32 72", STEEL, 4)
    return hook + place(pawn("shock"), 10, 12, 0.72, 14)


def laurel():
    leaves = ""
    for side in (-1, 1):
        for index in range(6):
            angle = math.radians(118 + index * 27)
            x, y = 50 + side * -38 * math.cos(angle), 50 + 38 * math.sin(angle)
            leaves += f'<g transform="translate({x:.1f} {y:.1f}) rotate({side * (index * 27 - 78)})">{path("M0-13Q9 0 0 13Q-9 0 0-13Z", GREEN, width=2.8)}</g>'
    return leaves + star(50, 50, 25, GOLD, width=3.2) + face("smile", 50, 51, 0.85)


def comet():
    return (
        path("M66 62Q30 70 4 96Q14 62 36 34Q24 40 12 38Q34 14 62 16Z", RED) + flat("M62 58Q34 62 14 84Q24 60 42 36L62 22Z", GOLD)
        + circle(68, 38, 26, BLUE) + flat("M78 16A24 24 0 0 1 72 61.500Q88 40 78 16Z", "#4a9cc4") + face("grin", 66, 39, 1.25)
    )


def phoenix():
    wing = "M44 56Q18 62 4 30Q14 34 18 30Q14 24 14 14Q24 26 32 26Q42 34 46 46Z"
    return (
        path(wing, RED) + f'<g transform="matrix(-1 0 0 1 100 0)">{path(wing, RED)}</g>'
        + path("M50 58Q66 74 60 97Q54 90 50 96Q46 90 40 97Q34 74 50 58Z", GOLD) + path("M42 14Q46 2 50 10Q56 0 58 14Z", RED)
        + path("M50 12Q70 14 67 40Q66 70 50 74Q34 70 33 40Q30 14 50 12Z", GOLD) + flat("M60 17Q68 26 65 42Q64 64 54 71Q64 44 60 17Z", GOLD_SHADE)
        + face("angry", 49, 31, 0.95) + path("M45 38H55L50 47Z", RED, width=2.6)
    )


def dragon():
    return (
        path("M30 20L20 2L42 14ZM66 16L82 3L76 26Z", GOLD) + path("M76 34L95 30L86 44L97 52L82 58L90 72L72 72Z", RED)
        + path("M28 18Q56 4 76 24Q90 44 80 72Q76 92 56 94H40Q30 92 34 80Q16 82 9 68Q5 56 16 50Q22 34 28 18Z", GREEN)
        + flat("M70 24Q84 44 76 70Q72 88 58 91Q72 60 62 18Z", "#438a4a") + path("M13 66Q28 70 44 62Q46 78 34 80Q16 82 13 66Z", CREAM, width=2.8)
        + flat("M22 66L26 74L30 67ZM35 65L38 72L41 63Z", INK) + circle(43, 37, 7.500, "#fff", width=2.8) + f'<circle cx="41" cy="38" r="3" fill="{INK}"/>'
        + line("M33 27L50 30", INK, 3.6) + f'<circle cx="17" cy="55" r="2.200" fill="{INK}"/><circle cx="25" cy="53" r="2.200" fill="{INK}"/>'
    )


def mask():
    return (
        path("M12 16Q50 28 88 16Q94 72 50 94Q6 72 12 16Z", CREAM) + path("M50 22Q70 22 88 16Q94 72 50 94Z", DARK)
        + path("M24 42Q32 32 41 42Q32 48 24 42Z", INK, width=2) + path("M59 42Q68 32 76 42Q68 48 59 42Z", CREAM, CREAM, 2)
        + path("M28 60Q40 66 50 65V79Q34 78 28 60Z", INK, width=2) + path("M50 65Q62 64 72 72Q60 72 50 79Z", CREAM, CREAM, 2) + circle(29, 54, 3.4, RED, "none")
    )


def orbit():
    ring = lambda turn, color: f'<g transform="rotate({turn} 50 50)">{ellipse(50, 50, 46, 17, "none", INK, 7.5)}{ellipse(50, 50, 46, 17, "none", color, 3.2)}</g>'  # noqa: E731
    return ring(-28, BLUE) + ring(32, GOLD) + circle(50, 50, 23, PLUM) + face("sleepy", 50, 50, 1.2, CREAM) + circle(90, 27, 5.5, RED, width=3) + circle(12, 28, 5, TEAL, width=3)


def fortress():
    tower = "M{0} 90V34H{1}V26H{2}V34H{3}V26H{4}V34H{5}V90Z"
    return (
        path("M50 24V5L68 11L50 17", RED) + path(tower.format(8, 8, 15, 21, 27, 34), CREAM_SHADE) + path(tower.format(66, 66, 73, 79, 85, 92), CREAM_SHADE)
        + path("M25 90V30H25V22H35V30H45V22H55V30H65V22H75V90Z", CREAM) + path("M38 90V76Q38 66 50 66T62 76V90Z", BROWN) + face("angry", 50, 48, 1.3)
    )


def hourglass():
    return (
        path("M24 14H76Q76 36 56 50Q76 64 76 86H24Q24 64 44 50Q24 36 24 14Z", "#d8f0f7") + flat("M30 28H70Q66 40 50 49Q34 40 30 28ZM27 84Q30 70 50 66T73 84Z", GOLD)
        + line("M50 48V68", GOLD, 3) + rect(16, 6, 68, 10, 4, BROWN) + rect(16, 84, 68, 10, 4, BROWN) + face("shock", 50, 31, 0.95)
    )


AVATARS = {
    "king": king, "queen": queen, "rook": rook, "bishop": bishop, "knight": knight, "pawn": pawn,
    "card-king": lambda: card("spade", INK, place(king("smug"), 0, 0, 0.5, 7)),
    "card-queen": lambda: card("heart", RED, place(queen("wink"), 0, 0, 0.5, 7)),
    "card-jack": lambda: card("club", INK, place(knight("proud"), 0, 0, 0.5, 7)),
    "card-ace": lambda: card("diamond", RED, suit("diamond", 50, 50, 2.0, RED) + face("cool", 50, 49, 0.95, INK)),
    "card-jolly": lambda: card("heart", PLUM, path("M50 46Q46 26 28 32Q34 38 32 50ZM50 46Q54 26 72 32Q66 38 68 50Z", PLUM, width=2.8) + circle(28, 33, 3.5, GOLD, width=2.4) + circle(72, 33, 3.5, GOLD, width=2.4) + circle(50, 55, 16, CREAM, width=3) + face("grin", 50, 55, 1)),
    "crown": lambda: crown(), "trophy": trophy, "clock": clock, "coffee": lambda: cup("sleepy"), "bolt": bolt, "snail": snail, "gambit": gambit,
    "laurel": laurel, "comet": comet, "phoenix": phoenix, "dragon": dragon, "mask": mask, "orbit": orbit, "fortress": fortress, "hourglass": hourglass,
}


# --- Achievement emblems, one per family. ``n`` is the level, from 1. -------


# --- The computer opponents, see elo_club/services/bots.py ---------------------


def toaster():
    return (
        path("M30 34V14Q30 8 36 8H64Q70 8 70 14V34Z", "#f3c98b") + flat("M35 34V16Q35 13 38 13H62Q65 13 65 16V34Z", "#d99a52")
        + path("M10 80V46Q10 30 26 30H74Q90 30 90 46V80Q90 86 84 86H16Q10 86 10 80Z", RED) + flat("M78 33Q87 36 87 47V80Q87 83 84 83H72Q82 60 78 33Z", "#b54029")
        + line("M24 30H76", width=6) + rect(18, 86, 12, 7, 3, INK) + rect(70, 86, 12, 7, 3, INK)
        + path("M90 48H97V56H90", GOLD, width=3) + face("grin", 46, 58, 1.7, "#fff3dc")
    )


def microwave():
    return (
        rect(6, 24, 88, 60, 9, STEEL) + flat("M84 27H88Q91 27 91 31V78Q91 81 87 81H72Q86 60 84 27Z", "#a9b7bf")
        + rect(14, 32, 54, 44, 6, "#ffe08a") + face("shock", 41, 55, 1.65)
        + rect(74, 33, 14, 9, 2, "#213a2b", width=2.4) + line("M77 37.500H81M83.500 37.500H85", GREEN, 2.2)
        + circle(81, 52, 4.500, RED, width=2.6) + circle(81, 66, 4.500, GOLD, width=2.6)
        + rect(16, 84, 12, 7, 3, INK) + rect(72, 84, 12, 7, 3, INK)
    )


def blender():
    return (
        rect(38, 4, 24, 9, 4, DARK) + path("M24 13H76L69 64H31Z", "#e4f4ee") + path("M27 32Q38 24 50 32T73 30L69 64H31Z", GREEN)
        + flat("M66 32L72 31L68 62H58Q66 48 66 32Z", "#43874a") + circle(37, 22, 3, RED, width=2.2) + circle(61, 21, 2.600, PINK, width=2.2)
        + path("M74 20H88V48H71", width=5) + path("M28 64H72L80 92H20Z", PLUM) + flat("M64 66H70L77 89H66Z", "#6a4590")
        + circle(50, 79, 6, GOLD, width=2.8) + line("M50 79V74.500", width=2.6) + face("angry", 48, 47, 1.45)
    )


def fridge():
    return (
        rect(22, 4, 56, 86, 9, BLUE) + flat("M68 7H71Q75 7 75 12V82Q75 87 70 87H60Q70 50 68 7Z", "#48a0c8") + line("M22 34H78")
        + line("M30 14V25M30 44V62", width=5) + rect(28, 90, 11, 6, 2, INK) + rect(61, 90, 11, 6, 2, INK)
        + face("smug", 51, 58, 1.55) + rect(46, 13, 15, 13, 1, CREAM, width=2.4) + line("M50 18H57M50 21.500H55", width=1.8)
        + sparkle(14, 26, 8, "#fff") + sparkle(88, 60, 9, "#fff") + sparkle(12, 70, 6, "#fff")
    )


def moka():
    return (
        path("M58 9Q54 5 58 1M70 12Q66 7 70 3", stroke="#fff", width=4) + circle(48, 11, 5, INK) + path("M30 24Q48 10 66 24Z", STEEL)
        + path("M27 24H69L63 54H33Z", STEEL) + path("M28 26L14 20L31 42", STEEL) + flat("M58 27H65L60 52H52Q58 42 58 27Z", "#a9b7bf")
        + path("M68 28H86V56", width=7) + rect(31, 52, 34, 7, 2, DARK) + path("M33 59H63L74 90H22Z", STEEL) + flat("M57 61H61L70 88H58Z", "#a9b7bf")
        + face("cool", 47, 39, 1.25) + circle(48, 75, 4, GOLD, width=2.6)
    )


def nonna():
    return (
        circle(50, 16, 13, "#e8e4e0") + path("M12 96Q14 74 50 74T88 96Z", PLUM) + path("M38 72H62L56 88H44Z", CREAM)
        + ellipse(50, 48, 32, 33, "#e8e4e0") + ellipse(50, 53, 25, 25, STEEL) + flat("M66 34Q78 52 62 74Q74 70 75 53T66 34Z", "#a9b7bf")
        + line("M28 38Q38 26 50 30T72 38", "#bdb6b0", 3) + circle(40, 51, 8.500, "#ffe08a", width=3) + circle(60, 51, 8.500, "#ffe08a", width=3)
        + line("M48.500 51H51.500") + circle(41, 51, 2.800, INK, width=0) + circle(61, 51, 2.800, INK, width=0)
        + line("M41 66Q50 73 59 66", width=3) + line("M33 40L42 38.500M67 40L58 38.500", width=3)
        + circle(24, 62, 3.500, GOLD, width=2.2) + circle(76, 62, 3.500, GOLD, width=2.2)
    )


BOTS = {"toaster": toaster, "microwave": microwave, "blender": blender, "fridge": fridge, "moka": moka, "nonna": nonna}


def cloud(x, y, s, fill=STEEL):
    return place(path("M24 66Q8 66 8 52T24 40Q28 22 48 24T72 38Q92 36 92 52T76 66Z", fill), x, y, s)


def wins(n):
    sword = place(path("M46 4H54V62H46Z", STEEL) + path("M46 5L50-3L54 5Z", STEEL) + rect(33, 61, 34, 7, 3, GOLD) + rect(46, 68, 8, 16, 2, BROWN), 27, -2, 0.7, 20)
    extra = crown(-4, -44, 0.36, -8) if n >= 3 else ""
    return sword + place(pawn(["smile", "grin", "smug", "cool"][n - 1]), -6, 4, 0.92) + extra


def streak(n):
    return "".join(flame(0.6, x, 4) for x in (-30, 30)[: 2 if n > 1 else 0]) + flame(1.12, 0, -6) + place(knight("cool", dark=n == 3), 0, 8, 0.8)


def giant(n):
    victim = [rook, queen, king][n - 1]("shock", dark=True)
    return place(victim, 16, -6, 0.98, 14) + place(pawn("grin"), -24, 20, 0.58) + star(14, 24, 9)


def peak(n):
    back = path("M50 92L78 38L104 92Z", DARK) if n > 1 else ""
    sun = circle(18, 24, 10, GOLD, width=3) if n > 2 else ""
    return sun + back + path("M-4 92L46 22L92 92Z", TEAL) + path("M46 22L62 46L53 42L46 50L38 42L29 46Z", "#fff") + line("M46 24V0", INK, 4) + path("M46 0L68 6L46 13Z", RED) + face("smug", 45, 68, 1.4)


def two_colors(_):
    half = f'<clipPath id="h"><rect x="50" width="50" height="100"/></clipPath><g clip-path="url(#h)">{pawn("smug", dark=True)}</g>'
    return pawn("smug") + half


def draws(n):
    flag = line("M50 96V4", INK, 5) + path("M50 5Q62-1 74 5T96 5V30Q84 36 72 30T50 30Z", "#fff")
    return (flag if n > 1 else "") + place(pawn("sleepy"), -22, 9, 0.8, -6) + place(pawn("sleepy", dark=True), 22, 9, 0.8, 6)


def comeback(_):
    arrow = path("M58 90Q88 74 84 36L96 38L78 8L58 32L70 34Q72 60 50 74Z", GREEN)
    plaster = place(rect(30, 42, 40, 16, 7, PINK, width=4) + line("M44 50H56", INK, 3), -24, -34, 0.5, -28)
    return arrow + place(pawn("angry"), -14, 5, 0.92) + plaster


def losses(n):
    stars = star(16, 24, 9) + star(38, 10, 7) + star(62, 20, 8)
    fallen = place(pawn("dead"), 2, 18, 0.94, 82)
    if n == 1:
        return stars + fallen
    if n == 2:
        return stars + place(pawn("dead", dark=True), 4, -4, 0.7, 82) + place(pawn("dead"), 2, 26, 0.8, 82)
    grave = path("M22 92V40Q22 12 50 12T78 40V92Z", STEEL) + line("M50 24V44M41 31H59", INK, 5) + face("dead", 50, 62, 1.6)
    return grave + path("M8 92Q20 80 32 88Q46 78 58 88Q74 78 92 92Z", GREEN)


def loss_streak(n):
    rain = line("M14 48L10 58M30 50L26 62M72 50L68 62M88 48L84 58", BLUE, 4.4)
    zap = path("M76 32L62 52H72L66 70L88 44H77Z", GOLD, width=3) if n > 1 else ""
    return rain + place(pawn("cry"), -2, 14, 0.78) + cloud(0, -30, 0.98, STEEL if n == 1 else DARK) + zap


def survived(_):
    umbrella = line("M70 36V80Q70 90 62 88", INK, 4.6) + path("M22 40Q26 0 66 2T100 42Q92 34 86 41Q78 32 70 40Q62 31 53 40Q46 32 38 40Q30 34 22 40Z", RED)
    return line("M14 6L8 20M12 34L6 48M96 56L92 68", BLUE, 4.4) + place(pawn("smug"), -12, 12, 0.8) + umbrella


def upset(n):
    peel = path("M34 88Q28 74 14 76Q24 66 40 74Q44 60 56 58Q50 72 58 78Q74 72 86 84Q70 82 60 92Q46 96 34 88Z", GOLD)
    return peel + place((king if n == 1 else queen)("shock"), 4, -10, 0.86, 24) + line("M8 34Q14 26 10 18M20 50Q24 40 18 34", "#fff", 4)


def rematch(n):
    bump = place(rect(30, 42, 40, 16, 7, PINK, width=4), 6, -32, 0.44, 24) if n > 1 else ""
    ring = line("M12 60A40 40 0 0 1 78 20M88 40A40 40 0 0 1 22 80", INK, 11) + line("M12 60A40 40 0 0 1 78 20M88 40A40 40 0 0 1 22 80", GOLD, 5)
    return ring + path("M70 6L92 24L68 32ZM30 94L8 76L32 68Z", GOLD) + place(pawn("dead"), 0, 4, 0.66) + bump


def games(n):
    return place(clock(["smile", "grin", "smug", "cool"][n - 1]), 0, 6 if n > 2 else 0, 0.92) + (crown(0, -40, 0.46) if n > 2 else "")


def day(n):
    bread = "#e8b266"
    layers = path("M10 44Q8 12 50 12T90 44Z", bread) + path("M6 48Q16 40 26 48T46 48T66 48T94 48L90 56H10Z", GREEN)
    extra = rect(10, 54, 80, 9, 3, RED) + (rect(10, 63, 80, 8, 3, GOLD) if n > 1 else "") + (rect(8, 71, 84, 7, 3, PINK) if n > 2 else "")
    bottom = [63, 71, 78][n - 1]
    return place(layers + extra + path(f"M12 {bottom}H88V{bottom + 8}Q88 {bottom + 14} 80 {bottom + 14}H20Q12 {bottom + 14} 12 {bottom + 8}Z", bread) + face(["sleepy", "shock", "dead"][n - 1], 50, 30, 1.3), 0, 4)


def locals_beaten(n):
    rows = "".join(
        place(pawn("dead" if row < n else "sad", dark=row % 2 == 1), -14, -26 + row * 25, 0.24) + (line(f"M54 {24 + row * 25}L61 {31 + row * 25}L75 {15 + row * 25}", RED, 5) if row < n else line(f"M54 {25 + row * 25}H74", CREAM_SHADE, 5))
        for row in range(3)
    )
    return rect(16, 8, 68, 86, 6, BROWN) + rect(22, 14, 56, 74, 3, CREAM, width=2.8) + rect(36, 2, 28, 13, 4, STEEL) + rows


def openings(n):
    glasses = circle(36, 48, 9, "#fff", width=3.2) + circle(64, 48, 9, "#fff", width=3.2) + line("M45 48H55") + f'<circle cx="37" cy="49" r="3" fill="{INK}"/><circle cx="63" cy="49" r="3" fill="{INK}"/>' + line("M44 66Q50 71 56 66", INK, 3)
    book = path("M4 22Q28 12 50 24Q72 12 96 22V84Q72 74 50 86Q28 74 4 84Z", RED) + path("M10 18Q32 8 50 22V78Q30 66 10 76Z", CREAM) + path("M90 18Q68 8 50 22V78Q70 66 90 76Z", CREAM)
    if n == 1:
        return book + line("M18 28Q28 24 40 30M60 30Q72 24 82 28", CREAM_SHADE, 3.4) + glasses
    stack = rect(10, 74, 80, 16, 4, TEAL) + rect(16, 60, 72, 14, 4, PLUM) + line("M74 74V90M28 60V74", GOLD, 4)
    return stack + place(book + glasses, 0, -16, 0.86)


def team(n):
    brain = (
        path("M50 18Q40 4 26 14Q10 14 12 32Q0 44 12 58Q12 78 32 78Q42 88 50 78Q58 88 68 78Q88 78 88 58Q100 44 88 32Q90 14 74 14Q60 4 50 18Z", PINK)
        + line("M50 20V38M26 28Q36 28 36 36M74 28Q64 28 64 36M16 48Q22 44 26 50M84 48Q78 44 74 50", "#c9657a", 3.6) + face("smug" if n > 1 else "smile", 50, 54, 1.5)
    )
    return place(brain, 0, 6 if n > 1 else 2) + (crown(0, -40, 0.46) if n > 1 else line("M6 10L0 2M94 10L100 2M50 0V-6", GOLD, 5))


def callout(n):
    glove = path("M30 66Q12 54 14 34Q18 8 48 8Q84 8 82 40Q82 54 72 66Z", RED) + flat("M62 12Q80 18 79 40Q79 52 70 64H60Q76 40 62 12Z", "#a93b24") + path("M18 44Q26 34 38 42Q50 50 38 56Q28 60 22 54", RED) + rect(28, 66, 46, 22, 5, CREAM) + line("M36 77H66", RED, 4)
    lines = line("M4 14L-2 8M2 30H-6M12 2L10-6", GOLD, 5) if n > 1 else ""
    return place(glove, 0, 2, 1, -12) + lines


def suggestion(_):
    return (
        path("M22 78H78L86 94H14Z", GOLD) + circle(50, 44, 38, PLUM) + f'<circle cx="50" cy="44" r="32" fill="{BLUE}" opacity=".35"/>'
        + place(pawn("wink"), 0, -4, 0.52) + sparkle(27, 28, 9) + sparkle(76, 54, 7) + sparkle(70, 20, 5)
    )


def duel(n):
    return swords() + (place(pawn("cool"), 0, 8, 0.6) if n > 1 else star(50, 50, 13))


def gauntlet(n):
    return shield(place((rook if n == 1 else king)("angry"), 0, 1, 0.56)) + (crown(0, -46, 0.42) if n > 1 else "")


def season(n):
    if n == 1:
        steps = path("M4 92V66H34V50H66V74H96V92Z", GOLD) + line("M50 60V78M45 63L50 60M16 76H22V80L16 84H23M78 80H84V84H78M84 84V88H78", INK, 3.2)
        return steps + place(pawn("grin"), 0, -20, 0.62)
    if n == 2:
        return place(trophy("grin"), 0, 2) + sparkle(8, 10, 9) + sparkle(92, 70, 8)
    return place(fortress(), 0, 14, 0.86) + crown(0, -36, 0.4) + crown(-32, -20, 0.32, -10) + crown(32, -20, 0.32, 10)


def credit(n):
    if n == 1:
        return cup("smile")
    if n == 2:
        return place(cup("grin", steam=False), 0, 6) + crown(-5, -32, 0.5)
    if n == 3:
        return pizza("grin") + sparkle(12, 60, 9) + sparkle(88, 66, 8)
    if n == 4:
        pot = path("M26 34H70L78 88H18Z", STEEL) + path("M70 38L90 28L76 56Z", STEEL) + line("M24 44Q4 44 8 62T21 76", INK, 6) + path("M26 34Q28 20 48 20T70 34Z", GOLD) + circle(48, 15, 5.5, RED)
        return pot + face("smug", 47, 60, 1.6)
    return cake("grin") + sparkle(10, 16, 9) + sparkle(90, 22, 8)


def debt(n):
    if n == 1:
        return cup("cry", steam=False, coffee="#6d3d20")
    receipt = path("M56 40H96V92L89 86L82 92L76 86L69 92L63 86L56 92Z", "#fff") + line("M64 50H88M64 59H84M64 68H88", RED, 3.4)
    return place(pizza("cry") if n == 2 else cake("shock"), -10, -6, 0.88) + place(receipt, 4, 10, 0.86)


def creditor(_):
    hat = place(path("M26 60V18Q50 10 74 18V60Z", DARK) + path("M26 46Q50 54 74 46V58Q50 66 26 58Z", RED) + ellipse(50, 62, 42, 9, DARK), -5, -30, 0.7, -8)
    return place(cup("smug", steam=False), 0, 8, 0.94) + circle(52, 60, 9, "none", GOLD_SHADE, 3.4) + line("M60 64Q66 74 62 82", GOLD_SHADE, 2.6) + hat


def chain(_):
    link = lambda x, y, turn, color: f'<g transform="translate({x} {y}) rotate({turn})">{rect(-19, -11, 38, 22, 11, "none", INK, 11.5)}{rect(-19, -11, 38, 22, 11, "none", color, 5.5)}</g>'  # noqa: E731
    return link(20, 24, 45, STEEL) + link(80, 76, 45, STEEL) + place(cup("dead", steam=False), 2, 4, 0.66) + link(80, 20, -45, GOLD) + link(18, 80, -45, GOLD)


EMBLEMS = {
    "wins": wins, "streak": streak, "giant": giant, "peak": peak, "two_colors": two_colors, "locals": locals_beaten, "season": season,
    "games": games, "day": day, "draws": draws, "openings": openings, "team": team, "callout": callout, "suggestion": suggestion, "duel": duel, "gauntlet": gauntlet,
    "credit": credit, "creditor": creditor, "debt": debt, "chain": chain,
    "losses": losses, "loss_streak": loss_streak, "survived": survived, "comeback": comeback, "upset": upset, "rematch": rematch,
}

# Rim, rim shade and shape for bronze, silver, gold and diamond.
RIMS = {1: ("#d08a52", "#a4622f", 0), 2: ("#dbe3ea", "#9cabb8", 12), 3: ("#ffd257", "#dc951b", 16), 4: ("#9be8f0", "#4aa9c9", 20)}
FIELDS = {"glory": ("#27636f", "#1c4c57"), "club": ("#4b5d9b", "#394778"), "treats": ("#8a4a5c", "#6b3546"), "oops": ("#6b4a86", "#523768")}


def medal(category, tier, emblem):
    """A medal whose rim gets more teeth with every tier, so it reads without colour too."""
    rim, rim_shade, teeth = RIMS[tier]
    field, field_shade = FIELDS[category]
    if teeth:
        points = []
        for index in range(teeth * 8):
            angle = 2 * math.pi * index / (teeth * 8)
            radius = 56 + 2.6 * math.cos(angle * teeth)
            points.append(f"{60 + radius * math.sin(angle):.1f} {60 - radius * math.cos(angle):.1f}")
        edge = path("M" + "L".join(points) + "Z", rim, width=3)
    else:
        edge = circle(60, 60, 56, rim, width=3)
    gems = "".join(circle(round(60 + 50.5 * math.sin(a), 1), round(60 - 50.5 * math.cos(a), 1), 3, "#fff", rim_shade, 1.6) for a in (i * math.pi / 4 + math.pi / 8 for i in range(8))) if tier == 4 else ""
    body = (
        edge + f'<path d="M100 20A56 56 0 0 1 20 100A62 62 0 0 0 100 20Z" fill="{rim_shade}" opacity=".7"/>' + gems
        + circle(60, 60, 45, field, width=3) + f'<path d="M91 29A44 44 0 0 1 29 91A52 52 0 0 0 91 29Z" fill="{field_shade}"/>'
        + '<path d="M24 46A40 40 0 0 1 46 24" fill="none" stroke="#fff" stroke-width="4" opacity=".35"/>'
        + f'<g transform="translate(60 60) scale(.71) translate(-50 -50)">{emblem}</g>'
    )
    return svg(body, "0 0 120 120")


def svg(body, view_box):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>\n'


def drawings() -> dict[str, str]:
    """Every file name with its SVG."""
    definitions = runpy.run_path(str(ROOT / "elo_club" / "definitions.py"))["ACHIEVEMENT_DEFINITIONS"]
    files = {f"avatar-{name}.svg": svg(draw(), "-2 -2 104 104") for name, draw in AVATARS.items()}
    files |= {f"avatar-bot-{name}.svg": svg(draw(), "-2 -2 104 104") for name, draw in BOTS.items()}
    for name, draw in {"coffee": cup, "pizza": pizza, "cake": cake}.items():
        files[f"treat-{name}.svg"] = svg(draw(), "-2 -2 104 104")
    for item in definitions:
        emblem = EMBLEMS[item["family"]](item["level"])
        files[f"achievement-reward-{item['key']}.svg"] = medal(item["category"], item["tier"], emblem)
    return files


def main() -> None:
    files = drawings()
    for name, content in files.items():
        (ICONS / name).write_text(content, encoding="utf-8")
    print(f"Drew {len(files)} icons.")


if __name__ == "__main__":
    main()
