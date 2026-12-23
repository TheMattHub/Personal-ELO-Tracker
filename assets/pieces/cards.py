"""The four suits of Italian cards as chess pieces: coppe, spade, denari and bastoni.

The ace is the queen, because nothing beats it. Re, cavallo and fante are king, knight and
bishop, the three is a rook, and pawns are the cards nobody remembers.

Slots: 0 foot, 1 suit, 2 suit's second colour, 3 skin, 4 cloth, 5 trim, 6 dark details,
7 gold, 8 leaves.
"""

from __future__ import annotations

import functools
import math

import numpy as np
import shapes
from shapes import ball, blend, blob, box, carve, cut, limb, move, slab, soft, tube

lathe = functools.partial(shapes.lathe, steps=2)  # Twice as many sets as usual are loaded, so save a little.

SUITS = ("coppe", "spade", "denari", "bastoni")


def foot(size: float, height: float = 0.1):
    rim = lathe([(size * 0.94, height * 0.3), (size * 1.03, height * 0.42), (size * 0.94, height * 0.55)], 7, 28, 0)
    disc = lathe([(0, 0), (size, 0), (size, height * 0.7), (size * 0.88, height), (0, height)], 0, 28, 0.02)
    return [disc, rim]


def crown(z: float, size: float, spikes: int = 5):
    band = lathe([(size * 0.84, z), (size, z), (size * 1.22, z + 0.12), (size * 1.1, z + 0.12), (size * 0.84, z + 0.02)], 7, spikes * 8, 0, angle=50)
    for vertex in band.data.vertices:
        if vertex.co.z > z + 0.06:
            turn = math.atan2(vertex.co.x, vertex.co.y) / (2 * math.pi) * spikes
            vertex.co.z += 0.09 * abs((turn % 1) * 2 - 1) - 0.045
    tips = [ball(size * 0.17, 5, size * 1.17 * math.sin(a), size * 1.17 * math.cos(a), z + 0.175, detail=7) for a in np.arange(spikes) * 2 * math.pi / spikes]
    return [band, *tips]


def placed(parts, x=0.0, y=0.0, z=0.0, turn=(0, 0, 0), size: float = 1.0):
    for part in parts:
        move(part, x, y, z, turn, (size, size, size))
    return parts


# --- One symbol of each suit, standing on z = 0 and one unit tall ---------------------------


def coppa(detail: int = 24):
    cup = lathe([(0, 0), (0.24, 0), (0.25, 0.04), (0.13, 0.09), (0.06, 0.17), (0.055, 0.27), (0.12, 0.3), (0.12, 0.34), (0.06, 0.37), (0.17, 0.42), (0.31, 0.55), (0.35, 0.75), (0.37, 0.98), (0.4, 1.0), (0.35, 1.0), (0.31, 0.78), (0, 0.72)], 1, detail, 0.02)
    band = lathe([(0.349, 0.71), (0.375, 0.73), (0.383, 0.85), (0.36, 0.87)], 2, detail, 0)
    wine = lathe([(0.335, 0.9), (0, 0.9)], 5, detail, 0)
    studs = [ball(0.036, 7, 0.38 * math.sin(a), 0.38 * math.cos(a), 0.79, detail=5) for a in np.arange(8) * math.pi / 4]
    return [cup, band, wine, *(studs if detail > 16 else [])]


def spada(wide: float = 0.1):
    """Point up, like a threat."""
    blade = slab([(-wide, 0.3), (wide, 0.3), (wide, 0.84), (0, 1.0), (-wide, 0.84)], 0.05, 1, 0.02, 1)
    ridge = tube([(0, 0, 0.32), (0, 0, 0.9)], [0.034, 0.022], 1, 4)
    grip = lathe([(0.03, 0.06), (0.04, 0.12), (0.034, 0.2), (0.036, 0.27)], 2, 10, 0)
    pommel = ball(0.055, 7, z=0.045, detail=9)
    guard = tube([(0, y, 0.28 + 0.9 * y * y) for y in np.linspace(-0.22, 0.22, 9)], [0.03, 0.036, 0.03, 0.028, 0.04, 0.028, 0.03, 0.036, 0.03], 7, 8)
    return placed([blade, ridge, grip, pommel, guard], turn=(0, 0, 90))


def denaro(detail: int = 36, face: bool = False):
    """A coin on its edge, facing forwards."""
    disc = lathe([(0, -0.055), (0.38, -0.055), (0.4, -0.085), (0.49, -0.085), (0.5, -0.06), (0.5, 0.06), (0.49, 0.085), (0.4, 0.085), (0.38, 0.055), (0, 0.055)], 1, detail, 0)
    parts = [disc]
    for side in (-1, 1):
        petals = 8
        for index in range(petals):
            a = index * 2 * math.pi / petals
            parts.append(ball(0.08, 2 if index % 2 else 5, 0.25 * math.sin(a), 0.25 * math.cos(a), side * 0.055, scale=(0.55, 1.35, 0.35), detail=7 if detail > 30 else 5, turn=(0, 0, -math.degrees(a))))
        parts.append(ball(0.125, 7, z=side * 0.055, scale=(1, 1, 0.4), detail=11 if detail > 24 else 7))
    placed(parts, z=0.5, turn=(-90, 0, 0))
    if face:
        parts += [ball(0.022, 6, side * 0.045, 0.108, 0.53, scale=(1, 0.6, 1.4), detail=7) for side in (-1, 1)]
        parts.append(tube([(0.045 * math.sin(a), 0.108, 0.475 - 0.022 * math.cos(a)) for a in np.linspace(-1.3, 1.3, 6)], 0.009, 6, 5))
    return parts


def bastone(triangles: int = 700, leaves: int = 3):
    """A cudgel, thick end up, with the knots left on."""
    knots = [(0.3, 0.4, 0.05), (0.52, 2.6, 0.06), (0.72, 4.6, 0.065), (0.42, 5.2, 0.05), (0.85, 1.2, 0.06)]

    def shape(p):
        wood = limb(p, (0, 0, 0.05), (0.02, 0, 0.5), 0.075, 0.115)
        wood = blend(wood, limb(p, (0.02, 0, 0.5), (0, 0, 0.88), 0.115, 0.165), 0.04)
        for z, turn, size in knots:
            reach = 0.075 + 0.11 * z
            wood = blend(wood, limb(p, (0, 0, z), (reach * 1.35 * math.sin(turn), reach * 1.35 * math.cos(turn), z + 0.05), size, size * 0.75), 0.03)
        return np.maximum(wood, p[..., 2] - 0.97)

    club = soft(shape, ((-0.32, -0.32, -0.06), (0.32, 0.32, 1.02)), 1, 0.022, triangles)
    top = lathe([(0.125, 0.965), (0.12, 0.982), (0, 0.982)], 2, 16, 0)
    rings = [lathe([(r, 0.978), (r + 0.012, 0.99), (r + 0.024, 0.978)], 1, 14, 0) for r in (0.03, 0.075)]
    parts = [club, top, *rings]
    for index in range(leaves):
        z, turn, _ = knots[index]
        reach = 0.12 + 0.13 * z
        parts.append(ball(0.085, 8, (reach + 0.09) * math.sin(turn), (reach + 0.09) * math.cos(turn), z + 0.09, scale=(0.55, 1.3, 0.22), detail=8, turn=(28, 0, -math.degrees(turn))))
    return parts


SYMBOLS = {"coppe": coppa, "spade": spada, "denari": denaro, "bastoni": bastone}


# --- The six pieces ---------------------------------------------------------------------------------


def pawn(suit: str):
    size = {"coppe": 0.6, "spade": 0.74, "denari": 0.52, "bastoni": 0.64}[suit]
    symbol = denaro(26, face=True) if suit == "denari" else bastone(620, 2) if suit == "bastoni" else SYMBOLS[suit]()
    if suit == "spade":
        placed(symbol, size=size)
        return [*foot(0.24), lathe([(0.12, 0.09), (0.1, 0.15), (0.05, 0.17)], 0, 18, 0), *placed(symbol, z=0.09)]
    return [*foot(0.24), *placed(symbol, z=0.085, size=size)]


def rook(suit: str):
    """The three, the second strongest card, piled up into a tower."""
    base = foot(0.31)
    if suit == "denari":
        rng = np.random.default_rng(3)
        coins = []
        for index in range(7):
            x, y = rng.uniform(-0.018, 0.018, 2)
            coin = lathe([(0, 0), (0.25, 0), (0.265, 0.015), (0.265, 0.075), (0.25, 0.09), (0, 0.09)], 1 if index % 3 else 2, 30, 0)
            coins.append(move(coin, x, y, 0.1 + index * 0.092))
        top = lathe([(0, 0.74), (0.29, 0.74), (0.29, 0.93), (0.21, 0.93), (0.21, 0.82), (0, 0.82)], 7, 30, 0.01)
        cut(top, *[box((0.1, 0.8, 0.22), 7, z=0.96, turn=(0, 0, turn)) for turn in (0, 60, 120)])
        return [*base, *coins, top, ball(0.09, 5, z=0.82, scale=(1, 1, 0.4), detail=9)]
    if suit == "coppe":
        cup = lathe([(0, 0.09), (0.22, 0.09), (0.15, 0.17), (0.14, 0.21), (0.24, 0.3), (0.29, 0.45), (0.3, 0.92), (0.235, 0.92), (0.235, 0.74), (0, 0.74)], 1, 32, 0.02)
        cut(cup, *[box((0.11, 0.8, 0.26), 1, z=0.94, turn=(0, 0, turn)) for turn in (0, 60, 120)])
        band = lathe([(0.292, 0.45), (0.315, 0.47), (0.318, 0.6), (0.298, 0.62)], 2, 32, 0)
        studs = [ball(0.028, 7, 0.315 * math.sin(a), 0.315 * math.cos(a), 0.535, detail=6) for a in np.arange(10) * math.pi / 5]
        wine = lathe([(0.236, 0.75), (0, 0.76)], 5, 24, 0)
        handles = [tube([(side * (0.285 + 0.12 * math.cos(a)), 0, 0.53 + 0.17 * math.sin(a)) for a in np.linspace(-1.5, 1.5, 9)], 0.03, 7, 8) for side in (-1, 1)]
        return [*base, cup, band, wine, *studs, *handles]
    if suit == "spade":
        tower = lathe([(0, 0.09), (0.25, 0.09), (0.21, 0.2), (0.2, 0.52), (0.27, 0.58), (0.27, 0.76), (0.2, 0.76), (0.2, 0.66), (0, 0.66)], 4, 30, 0.015)
        cut(tower, *[box((0.1, 0.8, 0.2), 4, z=0.8, turn=(0, 0, turn)) for turn in (0, 60, 120)])
        band = lathe([(0.205, 0.48), (0.232, 0.5), (0.232, 0.54), (0.215, 0.56)], 5, 30, 0)
        swords = []
        for turn, x in ((22, -0.09), (-22, 0.09), (0, 0)):
            swords += placed(spada(0.12), x, 0.03 if turn else -0.05, 0.42, (0, turn, 0), 0.62)
        return [*base, tower, band, *swords]
    logs = []
    for index in range(10):
        a = index * 2 * math.pi / 10
        x, y = 0.215 * math.sin(a), 0.215 * math.cos(a)
        tall = 0.86 + 0.05 * (index % 2)
        log = lathe([(0, 0), (0.072, 0), (0.075, tall - 0.16), (0.07, tall - 0.13), (0, tall)], 1 if index % 2 else 2, 10, 0)
        logs.append(move(log, x, y, 0.09))
    ropes = [lathe([(0.27, z), (0.3, z + 0.02), (0.3, z + 0.05), (0.27, z + 0.07)], 5, 30, 0) for z in (0.27, 0.6)]
    leaves = [ball(0.08, 8, 0.31 * math.sin(a), 0.31 * math.cos(a), 0.44, scale=(0.6, 0.3, 1.2), detail=8, turn=(0, 25, -math.degrees(a))) for a in (0.5, 2.7, 4.6)]
    return [*base, lathe([(0.2, 0.62), (0, 0.63)], 2, 16, 0), *logs, *ropes, *leaves]


def knight(suit: str, horse_head, mane):
    """Il cavallo."""
    horse = soft(horse_head, ((-0.25, -0.36, 0.08), (0.25, 0.4, 1.12)), 4, 0.015, 1300)
    hair = soft(mane, ((-0.12, -0.36, 0.36), (0.12, 0.16, 1.08)), 6, 0.016, 420)
    eyes = [ball(0.024, 6, side * 0.088, 0.082, 0.803, detail=8) for side in (-1, 1)]
    collar = tube([(0.155 * math.sin(a), -0.055 + 0.21 * math.cos(a), 0.37 + 0.05 * math.cos(a)) for a in np.linspace(0, 2 * math.pi, 22)[:-1]], 0.028, 5, 6, closed=True)
    strap = tube([(0.098 * math.sin(a), 0.165 + 0.062 * math.cos(a) * 1.35, 0.69 + 0.1 * math.cos(a)) for a in np.linspace(0, 2 * math.pi, 18)[:-1]], 0.013, 5, 5, closed=True)
    size, x = {"coppe": (0.3, 0.215), "spade": (0.62, 0.2), "denari": (0.27, 0.175), "bastoni": (0.52, 0.215)}[suit]
    badges = []
    for side in (-1, 1):
        symbol = bastone(260, 1) if suit == "bastoni" else coppa(14) if suit == "coppe" else denaro(20) if suit == "denari" else spada()
        turn = (0, 0, 90) if suit in ("denari", "spade") else (-20, 0, 0)
        z = {"coppe": 0.2, "spade": 0.16, "denari": 0.22, "bastoni": 0.16}[suit]
        badges += placed(symbol, side * x, -0.04, z, turn, size)
    plume = ball(0.07, 5, 0, -0.02, 1.08, scale=(0.5, 0.8, 1.5), detail=8, turn=(-20, 0, 0))
    return [*foot(0.31), horse, hair, *eyes, collar, strap, plume, *badges]


def face(z: float, size: float = 1.0, moustache: bool = False):
    parts = [ball(0.13 * size, 3, z=z, scale=(0.95, 0.95, 1.08), detail=12), ball(0.024 * size, 3, 0, 0.13 * size, z - 0.005, detail=6)]
    parts += [ball(0.017 * size, 6, side * 0.048 * size, 0.116 * size, z + 0.028, scale=(1, 0.6, 1.4), detail=6) for side in (-1, 1)]
    if not moustache:
        parts.append(tube([(0.035 * size * math.sin(a), 0.122 * size, z - 0.04 * size - 0.014 * size * math.cos(a)) for a in np.linspace(-1.3, 1.3, 5)], 0.007, 6, 4))
    return parts


def sleeve(side: int, height: float, reach=(0.25, 0.17), drop: float = 0.13):
    """An arm bent forwards, with a hand at the end."""
    path = [(side * 0.11, 0.0, height), (side * 0.225, 0.02, height - 0.09), (side * reach[0], reach[1], height - drop)]
    return [tube(path, [0.052, 0.06, 0.05], 4, 8), ball(0.045, 3, side * reach[0], reach[1] + 0.02, height - drop + 0.02, detail=8)]


def held(suit: str, x: float, y: float, z: float, size: float):
    """The symbol in a hand. Coins and cups are held up, weapons stand on the ground."""
    if suit == "coppe":
        return placed(coppa(16), x, y, z, size=0.3 * size)
    if suit == "denari":
        return placed(denaro(22), x, y + 0.02, z - 0.02, (0, 0, 8), 0.3 * size)
    if suit == "spade":
        return placed(spada(0.105), x, y + 0.04, 0.13, (0, 5, 0), 0.92 * size)
    return placed(bastone(360, 2), x, y + 0.04, 0.09, (0, 6, 0), 0.8 * size)


def bishop(suit: str):
    """Il fante: young, well dressed, never paid."""
    tunic = lathe([(0, 0.09), (0.2, 0.09), (0.22, 0.12), (0.17, 0.3), (0.125, 0.46), (0.145, 0.62), (0.13, 0.72), (0.05, 0.77), (0, 0.77)], 4, 26, 0.03, wobble=lambda t, z: 1 + (0.045 * math.cos(10 * t) if z < 0.32 else 0))
    hem = lathe([(0.215, 0.12), (0.236, 0.135), (0.23, 0.17), (0.2, 0.18)], 5, 26, 0, wobble=lambda t, z: 1 + 0.045 * math.cos(10 * t))
    belt = lathe([(0.12, 0.43), (0.143, 0.44), (0.143, 0.485), (0.12, 0.495)], 7, 22, 0)
    hair = ball(0.142, 6, 0, -0.03, 0.875, scale=(1.02, 0.9, 1.05), detail=11)
    hat = [lathe([(0.1, 0.945), (0.19, 0.955), (0.2, 0.985), (0.15, 1.03), (0, 1.05)], 5, 22, 0.02), tube([(0.12, 0, 1.0), (0.17, -0.06, 1.12), (0.13, -0.16, 1.19)], [0.022, 0.034, 0.008], 1, 6)]
    return [*foot(0.28), tunic, hem, belt, hair, *hat, *face(0.87), *sleeve(1, 0.68), *sleeve(-1, 0.68, (0.17, 0.13), 0.2), *held(suit, 0.255, 0.19, 0.57, 1.0)]


def king(suit: str):
    """Il re."""
    robe = lathe([(0, 0.09), (0.27, 0.09), (0.285, 0.13), (0.22, 0.4), (0.165, 0.62), (0.19, 0.8), (0.165, 0.9), (0.06, 0.96), (0, 0.96)], 4, 28, 0.03, wobble=lambda t, z: 1 + (0.035 * math.cos(9 * t) if z < 0.4 else 0))
    hem = lathe([(0.28, 0.12), (0.305, 0.14), (0.295, 0.2), (0.262, 0.21)], 7, 28, 0, wobble=lambda t, z: 1 + 0.035 * math.cos(9 * t))
    front = slab([(0.17, 0.62), (0.2, 0.8), (0.18, 0.88), (0.14, 0.88), (0.14, 0.62)], 0.11, 5, 0.015, 1)
    cape = soft(lambda p: np.maximum(limb(p, (0, -0.1, 0.24), (0, -0.05, 0.84), 0.25, 0.17), np.maximum(p[..., 1] + 0.03, -limb(p, (0, 0.02, 0.1), (0, 0.02, 0.9), 0.24, 0.13))), ((-0.35, -0.42, 0.08), (0.35, 0.02, 1.08)), 5, 0.022, 520)
    collar = lathe([(0.15, 0.87), (0.215, 0.88), (0.2, 0.94), (0.11, 0.97)], 2, 24, 0.01)

    def whiskers(p):
        beard = blob(p, (0, 0.075, 0.985), 0.105, (1, 0.8, 1.25))
        return carve(beard, blob(p, (0, 0.05, 1.09), 0.105, (1.05, 1.25, 0.75)), 0.02)

    beard = soft(whiskers, ((-0.16, -0.05, 0.82), (0.16, 0.22, 1.14)), 6, 0.014, 420)
    hair = ball(0.15, 6, 0, -0.035, 1.08, scale=(1.05, 0.9, 1.15), detail=11)
    top = [*crown(1.17, 0.145), ball(0.05, 7, z=1.36, detail=9), ball(0.12, 5, z=1.23, scale=(1, 1, 0.8), detail=10)]
    return [*foot(0.34), robe, hem, front, cape, collar, hair, beard, *top, *face(1.08, 1.04, True), *sleeve(1, 0.86, (0.3, 0.17), 0.16), *sleeve(-1, 0.86, (0.2, 0.17), 0.24), *held(suit, 0.31, 0.2, 0.72, 1.12)]


def ribbon(turns: float, low: float, high: float, wide, slot: int = 5):
    """Winds around the ace, like the one with the printer's name on it."""
    points = []
    for t in np.linspace(0, 1, 34):
        a = t * turns * 2 * math.pi
        r = wide(t)
        points.append((r * math.sin(a), r * math.cos(a), low + (high - low) * t))
    band = tube(points, 0.03, slot, 6)
    return band


def queen(suit: str):
    """L'asso. Nothing beats it."""
    if suit == "bastoni":
        return [*foot(0.33), *placed(bastone(2000, 5), z=0.07, size=1.12), ribbon(1.6, 0.24, 0.66, lambda t: 0.155 + 0.03 * t), *crown(1.13, 0.17)]
    if suit == "spade":
        steps = lathe([(0.25, 0.09), (0.22, 0.17), (0.12, 0.2), (0, 0.21)], 0, 26, 0.015)
        sword = placed(spada(0.14), z=0.13, size=1.2)
        return [*foot(0.33), steps, *sword, ribbon(2.2, 0.56, 1.02, lambda t: 0.14 - 0.02 * t), *crown(1.13, 0.17)]
    if suit == "denari":
        rays = []
        for index in range(16):
            a = index * 2 * math.pi / 16
            tip = 0.565 if index % 2 else 0.61
            rays.append(tube([(0.44 * math.sin(a), 0, 0.68 + 0.44 * math.cos(a)), (tip * math.sin(a), 0, 0.68 + tip * math.cos(a))], [0.06, 0.012], 7 if index % 2 else 5, 6))
        coin = placed(denaro(44, face=False), z=0.23, size=0.9)
        eyes = [ball(0.02, 6, side * 0.045, 0.103, 0.7, scale=(1, 0.6, 1.4), detail=7) for side in (-1, 1)]
        smile = tube([(0.045 * math.sin(a), 0.104, 0.65 - 0.022 * math.cos(a)) for a in np.linspace(-1.3, 1.3, 6)], 0.009, 6, 5)
        neck = lathe([(0.2, 0.09), (0.1, 0.16), (0.09, 0.26)], 0, 20, 0.01)
        shrink = [move(part, z=0.68 * 0.16, scale=(0.84, 1, 0.84)) for part in [*rays, *coin, *eyes, smile]]
        return [*foot(0.33), neck, *shrink, *crown(1.15, 0.13)]
    cup = placed(coppa(32), z=0.08, size=0.92)
    handles = [tube([(side * (0.3 + 0.16 * math.cos(a)), 0, 0.72 + 0.17 * math.sin(a)) for a in np.linspace(-1.7, 1.5, 12)], 0.03, 7, 8) for side in (-1, 1)]
    flowers = []
    for index in range(7):
        a = index * 2 * math.pi / 6
        far = 0.21 if index < 6 else 0
        flowers.append(ball(0.105, 5 if index % 2 else 2, far * math.sin(a), far * math.cos(a), 1.03 + (0.06 if index == 6 else 0), detail=9))
    leaves = [ball(0.09, 8, 0.31 * math.sin(a), 0.31 * math.cos(a), 1.02, scale=(0.6, 1.2, 0.3), detail=8, turn=(-25, 0, -math.degrees(a))) for a in np.arange(6) * math.pi / 3 + 0.5]
    return [*foot(0.33), *cup, *handles, *flowers, *leaves, *crown(1.12, 0.14)]
