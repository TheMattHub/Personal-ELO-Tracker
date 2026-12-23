"""Models the chess pieces of the 3D board and writes static/play/sets/<name>.bin.

Needs Blender as a Python package and scikit-image; see README.md in this folder.
Usage: python build.py [set ...]
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import cards
import numpy as np
from shapes import (
    ball,
    blend,
    blob,
    box,
    carve,
    cut,
    export,
    lathe,
    limb,
    make,
    reset,
    slab,
    soft,
    tube,
)

TARGET = Path(__file__).resolve().parents[2] / "elo_club" / "static" / "play" / "sets"
PIECES = "pnbrqk"

# --- Club: turned wood, the classic tournament shapes ------------------------------------
# Slots: 0 wood, 1 felt under the foot, 2 dark details, 3 metal.


def club_foot(size: float):
    s = size
    return [(0, 0.015), (s, 0.015), (s * 1.02, 0.045), (s, 0.085), (s * 0.9, 0.1), (s * 0.88, 0.125), (s * 0.92, 0.15), (s * 0.86, 0.19), (s * 0.66, 0.24)]


def club_felt(size: float):
    return lathe([(0, 0), (size * 0.95, 0), (size * 0.95, 0.016)], 1, 20, 0)


def club_pawn():
    body = lathe([*club_foot(0.27), (0.13, 0.31), (0.095, 0.44), (0.085, 0.5), (0.155, 0.52), (0.16, 0.545), (0.085, 0.57)], 0, 22, 0.03)
    return [club_felt(0.27), body, ball(0.142, z=0.675, detail=12)]


def club_rook():
    body = lathe([*club_foot(0.31), (0.2, 0.3), (0.165, 0.42), (0.155, 0.56), (0.17, 0.6), (0.225, 0.62), (0.23, 0.65), (0.2, 0.67), (0.205, 0.7), (0.235, 0.74), (0.24, 0.9), (0.165, 0.9), (0.165, 0.8), (0, 0.8)], 0, 28, 0.02)
    cut(body, *[box((0.075, 0.6, 0.2), 0, z=0.93, turn=(0, 0, turn)) for turn in (0, 60, 120)])
    return [club_felt(0.31), body]


def horse_head(points, chunky: float = 1.0):
    """The head and neck of a horse looking towards +y."""
    flat = 1.35 / chunky
    neck = limb(points, (0, -0.03, 0.2), (0, -0.09, 0.52), 0.2, 0.165, flat)
    neck = blend(neck, limb(points, (0, -0.09, 0.52), (0, -0.02, 0.84), 0.165, 0.125, flat), 0.06)
    neck = blend(neck, blob(points, (0, 0.07, 0.33), 0.155, (0.8, 1, 1.15)), 0.07)
    head = limb(points, (0, -0.01, 0.85), (0, 0.22, 0.66), 0.125, 0.078, flat)
    head = blend(head, blob(points, (0, 0.075, 0.71), 0.115, (0.72, 1, 1)), 0.04)
    head = blend(head, blob(points, (0, 0.235, 0.645), 0.078, (0.85, 1, 0.95)), 0.03)
    horse = blend(neck, head, 0.035)
    for side in (-1, 1):
        ear = limb(points, (side * 0.052, -0.045, 0.93), (side * 0.066, -0.055, 1.075), 0.042, 0.006)
        horse = blend(horse, ear, 0.025)
        horse = carve(horse, limb(points, (side * 0.06, -0.008, 0.95), (side * 0.068, -0.02, 1.04), 0.016, 0.004), 0.012)
        horse = carve(horse, blob(points, (side * 0.062, 0.29, 0.662), 0.014), 0.012)
        horse = carve(horse, blob(points, (side * 0.115, 0.09, 0.81), 0.032), 0.03)
        horse = carve(horse, limb(points, (side * 0.085, 0.3, 0.615), (side * 0.1, 0.17, 0.635), 0.01, 0.01), 0.012)
    return horse


def mane(points, lock: float = 0.035):
    """A row of locks down the back of the neck."""
    path = [(0.075, 0.985), (-0.02, 1.0), (-0.1, 0.965), (-0.165, 0.89), (-0.21, 0.79), (-0.245, 0.68), (-0.262, 0.56), (-0.268, 0.44)]
    hair = None
    for (y0, z0), (y1, z1) in zip(path, path[1:]):
        piece = limb(points, (0, y0, z0 - 0.02), (0, y1 - 0.012, z1), lock * 0.95, lock * 1.35, 0.75)
        hair = piece if hair is None else blend(hair, piece, 0.012)
    return hair


def club_knight():
    foot = lathe([*club_foot(0.31), (0.19, 0.26), (0, 0.26)], 0, 28, 0.025)
    horse = soft(lambda p: horse_head(p), ((-0.25, -0.36, 0.16), (0.25, 0.4, 1.12)), 0, 0.014, 2300)
    hair = soft(lambda p: mane(p), ((-0.12, -0.36, 0.36), (0.12, 0.16, 1.08)), 0, 0.014, 800)
    eyes = [ball(0.021, 2, side * 0.089, 0.082, 0.803, detail=8) for side in (-1, 1)]
    return [club_felt(0.31), foot, horse, hair, *eyes]


def club_bishop():
    body = lathe([*club_foot(0.29), (0.15, 0.32), (0.105, 0.48), (0.092, 0.64), (0.1, 0.68), (0.175, 0.7), (0.18, 0.725), (0.13, 0.745), (0.145, 0.77), (0.14, 0.79), (0.09, 0.81)], 0, 24, 0.03)
    head = lathe([(0.08, 0.8), (0.125, 0.85), (0.142, 0.92), (0.125, 1.0), (0.075, 1.075), (0.03, 1.11), (0, 1.115)], 0, 24, 0.05)
    cut(head, box((0.4, 0.028, 0.3), 2, y=0.1, z=1.04, turn=(-32, 0, 0)))
    return [club_felt(0.29), body, head, ball(0.036, 0, z=1.135, detail=9)]


def club_queen():
    body = lathe([*club_foot(0.33), (0.18, 0.34), (0.125, 0.54), (0.108, 0.76), (0.115, 0.82), (0.195, 0.845), (0.2, 0.87), (0.145, 0.89), (0.16, 0.915), (0.155, 0.935), (0.1, 0.955), (0.11, 1.0), (0.17, 1.13), (0.178, 1.16), (0.14, 1.15), (0.1, 1.17), (0.06, 1.215), (0, 1.225)], 0, 28, 0.025)
    cut(body, *[ball(0.036, 0, 0.18 * math.sin(a), 0.18 * math.cos(a), 1.168, detail=7) for a in np.arange(8) * math.pi / 4])
    return [club_felt(0.33), body, ball(0.042, 0, z=1.245, detail=9)]


def club_king():
    body = lathe([*club_foot(0.34), (0.19, 0.34), (0.135, 0.56), (0.118, 0.82), (0.125, 0.88), (0.205, 0.905), (0.21, 0.93), (0.155, 0.95), (0.17, 0.975), (0.165, 0.995), (0.11, 1.015), (0.12, 1.06), (0.178, 1.2), (0.18, 1.225), (0.12, 1.255), (0.05, 1.29), (0, 1.295)], 0, 28, 0.025)
    cross = [box((0.052, 0.045, 0.2), 0, z=1.375, bevel=0.012), box((0.15, 0.045, 0.052), 0, z=1.39, bevel=0.012)]
    return [club_felt(0.34), body, *cross]


# --- Lunch: a table that got out of hand --------------------------------------------------
# Slots: 0 plate or cup, 1 main, 2 second, 3 garnish, 4 dark details, 5 metal.


def swirl(turn: float, z: float) -> float:
    return 1 + 0.09 * math.sin(6 * turn + z * 22)


def lunch_pawn():
    """A boiled egg in its cup, wearing the top of the shell."""
    cup = lathe([(0, 0), (0.2, 0), (0.21, 0.03), (0.16, 0.06), (0.075, 0.11), (0.07, 0.17), (0.13, 0.22), (0.19, 0.31), (0.195, 0.4), (0.175, 0.4), (0.16, 0.32), (0, 0.3)], 0, 24, 0.025)
    egg = lathe([(0, 0.27), (0.1, 0.3), (0.165, 0.4), (0.168, 0.5), (0.135, 0.62), (0.07, 0.705), (0, 0.725)], 1, 24, 0.09)
    stripe = lathe([(0.197, 0.335), (0.204, 0.345), (0.204, 0.365), (0.198, 0.375)], 2, 24, 0)
    eyes = [ball(0.021, 4, side * 0.058, 0.147, 0.53, scale=(1, 0.6, 1.35), detail=8) for side in (-1, 1)]
    smile = tube([(0.035 * math.sin(a), 0.166 + 0.006 * math.cos(a), 0.478 - 0.02 * math.cos(a)) for a in np.linspace(-1.3, 1.3, 6)], 0.007, 4, 5)
    return [cup, egg, stripe, *eyes, smile]


def lunch_rook():
    """A coffee mug with battlements."""
    mug = lathe([(0, 0), (0.24, 0), (0.275, 0.03), (0.285, 0.1), (0.285, 0.8), (0.275, 0.84), (0.235, 0.84), (0.232, 0.66), (0, 0.66)], 0, 32, 0.02)
    cut(mug, *[box((0.11, 0.8, 0.24), 0, z=0.85, turn=(0, 0, turn)) for turn in (22.5, 67.5, 112.5, 157.5)])
    band = lathe([(0.286, 0.2), (0.292, 0.21), (0.292, 0.34), (0.286, 0.35)], 1, 32, 0)
    coffee = lathe([(0.234, 0.67), (0.2, 0.685), (0, 0.685)], 2, 28, 0)
    foam = lathe([(0.12, 0.684), (0.1, 0.7), (0, 0.704)], 3, 18, 0, wobble=lambda t, z: 1 + 0.13 * math.sin(5 * t))
    turns = np.linspace(-0.5 * math.pi, 0.5 * math.pi, 12)
    handle = tube([(0.275 + 0.15 * math.cos(a), 0, 0.42 + 0.2 * math.sin(a)) for a in turns], 0.036, 0, 9)
    return [mug, band, coffee, foam, handle]


HORSE_OUTLINE = [
    (-0.2, 0.12), (0.2, 0.12), (0.185, 0.24), (0.13, 0.36), (0.09, 0.47), (0.12, 0.525), (0.2, 0.535), (0.275, 0.52),
    (0.315, 0.565), (0.315, 0.64), (0.265, 0.715), (0.2, 0.79), (0.14, 0.885), (0.09, 0.94), (0.085, 1.04), (0.01, 0.985),
    (-0.09, 0.955), (-0.18, 0.88), (-0.245, 0.77), (-0.275, 0.62), (-0.27, 0.45), (-0.235, 0.27),
]


def lunch_knight():
    """A gingerbread horse stuck in a slice of cake."""
    horse = slab(HORSE_OUTLINE, 0.22, 1, 0.04)
    icing = []
    for side in (-1, 1):
        x = side * 0.113
        icing.append(tube([(x, y, z) for y, z in [(-0.02, 0.93), (-0.1, 0.9), (-0.17, 0.82), (-0.215, 0.7), (-0.225, 0.56), (-0.205, 0.42), (-0.175, 0.3)]], 0.016, 3, 6))
        icing.append(tube([(x, y, z) for y, z in [(0.11, 0.74), (0.17, 0.7), (0.21, 0.63)]], 0.012, 3, 6))
        zigzag = [(x, -0.13 + 0.05 * i, 0.255 + 0.045 * (i % 2)) for i in range(6)]
        icing.append(tube(zigzag, 0.014, 3, 6))
        icing.append(ball(0.034, 4, x, 0.075, 0.82, scale=(0.45, 1, 1), detail=8))
        icing.append(ball(0.011, 3, x * 1.13, 0.085, 0.833, detail=5))
    cake = lathe([(0, 0), (0.3, 0), (0.31, 0.02), (0.31, 0.16), (0.29, 0.18), (0, 0.18)], 2, 28, 0.02)
    cream = lathe([(0.312, 0.07), (0.324, 0.085), (0.312, 0.1)], 3, 28, 0)
    top = lathe([(0.315, 0.15), (0.32, 0.18), (0.29, 0.205), (0, 0.205)], 3, 30, 0.015, wobble=lambda t, z: 1 + (0.022 * math.sin(9 * t) if z < 0.19 else 0))
    return [cake, cream, top, horse, *icing]


def lunch_bishop():
    """A chilli standing on its cap, split like a mitre."""
    bowl = lathe([(0, 0), (0.17, 0), (0.18, 0.03), (0.12, 0.06), (0.12, 0.08), (0.23, 0.14), (0.27, 0.24), (0.25, 0.245), (0.21, 0.17), (0, 0.15)], 0, 26, 0.02)
    rice = lathe([(0.245, 0.22), (0.2, 0.27), (0.1, 0.3), (0, 0.31)], 3, 22, 0.03, wobble=lambda t, z: 1 + 0.02 * math.sin(11 * t))

    def pepper(p):
        spine = [((0, 0, 0.42), 0.158), ((0, 0.015, 0.62), 0.15), ((0, 0.025, 0.8), 0.118), ((0, 0.01, 0.95), 0.078), ((0, -0.03, 1.07), 0.043), ((0, -0.09, 1.145), 0.012)]
        body = None
        for (a, ra), (b, rb) in zip(spine, spine[1:]):
            part = limb(p, a, b, ra, rb)
            body = part if body is None else blend(body, part, 0.09)
        slit = np.abs((p[..., 2] - 0.86) * 0.8 - (p[..., 1] - 0.05) * 0.6) - 0.013
        return carve(body, np.maximum(slit, 0.03 - p[..., 1]), 0.01)

    chilli = soft(pepper, ((-0.24, -0.24, 0.2), (0.24, 0.24, 1.2)), 1, 0.016, 2000)
    eyes = [ball(0.024, 4, side * 0.056, 0.152, 0.68, scale=(1, 0.6, 1.3), turn=(-8, 0, 0), detail=8) for side in (-1, 1)]
    smile = tube([(0.032 * math.sin(a), 0.166, 0.618 - 0.018 * math.cos(a)) for a in np.linspace(-1.3, 1.3, 6)], 0.007, 4, 5)

    def star(p):
        cap = limb(p, (0, 0, 0.27), (0, 0, 0.39), 0.176, 0.172)
        turn = np.arctan2(p[..., 0], p[..., 1])
        return carve(cap, 0.4 + 0.045 * np.cos(5 * turn) - p[..., 2], 0.012)

    leaf = soft(star, ((-0.24, -0.24, 0.2), (0.24, 0.24, 0.5)), 2, 0.016, 700)
    return [bowl, rice, chilli, leaf, *eyes, smile]


def lunch_queen():
    """A cupcake that knows it."""
    case = lathe([(0, 0), (0.22, 0), (0.24, 0.02), (0.31, 0.36), (0.29, 0.38), (0, 0.38)], 2, 48, 0.01, wobble=lambda t, z: 1 + (0.035 * math.cos(24 * t) if z < 0.37 else 0), angle=70)
    rows = []
    for index in range(56):
        t = index / 55
        turn = t * 4.2 * 2 * math.pi
        size = 0.245 * (1 - t) ** 0.8
        rows.append((size * math.sin(turn), size * math.cos(turn), 0.42 + 0.5 * t))
    cream = tube(rows, [0.095 * (1 - 0.72 * index / 55) + 0.012 for index in range(56)], 1, 9)
    core = lathe([(0.27, 0.37), (0.24, 0.5), (0.13, 0.72), (0.03, 0.9), (0, 0.92)], 1, 20, 0.03)
    crown = lathe([(0.115, 0.86), (0.14, 0.86), (0.175, 1.03), (0.155, 1.03), (0.118, 0.88)], 5, 40, 0, wobble=lambda t, z: 1, angle=50)
    for vertex in crown.data.vertices:
        if vertex.co.z > 0.95:
            turn = math.atan2(vertex.co.x, vertex.co.y)
            vertex.co.z += 0.075 * abs(((turn / (2 * math.pi) * 5) % 1) * 2 - 1) - 0.045
    points = [ball(0.028, 3, 0.168 * math.sin(a), 0.168 * math.cos(a), 1.075, detail=7) for a in np.arange(5) * 2 * math.pi / 5]
    cherry = ball(0.095, 3, z=1.03, scale=(1, 1, 0.92), detail=12)
    stalk = tube([(0, 0, 1.1), (0.012, -0.01, 1.17), (0.045, -0.03, 1.235)], 0.011, 4, 6)
    rng = np.random.default_rng(4)
    sprinkles = []
    for index in range(16):
        turn, height = rng.uniform(0, 6.28), rng.uniform(0.44, 0.74)
        size = 0.345 * (1 - (height - 0.42) / 0.5) ** 0.8 + 0.022
        sprinkles.append(box((0.05, 0.017, 0.017), 3 if index % 2 else 4, size * math.sin(turn), size * math.cos(turn), height, (rng.uniform(-40, 40), rng.uniform(0, 90), -math.degrees(turn))))
    return [case, core, cream, crown, *points, cherry, stalk, *sprinkles]


def lunch_king():
    """The pepper mill. It has seen every lunch."""
    body = lathe([(0, 0), (0.29, 0), (0.31, 0.03), (0.31, 0.09), (0.27, 0.12), (0.255, 0.16), (0.265, 0.2), (0.2, 0.32), (0.15, 0.46), (0.145, 0.56), (0.185, 0.7), (0.225, 0.78), (0.225, 0.83), (0, 0.83)], 1, 30, 0.03)
    ring = lathe([(0.2, 0.825), (0.215, 0.835), (0.215, 0.875), (0.2, 0.885)], 5, 30, 0)
    head = lathe([(0.2, 0.88), (0.235, 0.9), (0.24, 0.95), (0.215, 1.06), (0.16, 1.14), (0.08, 1.185), (0.055, 1.2), (0, 1.2)], 1, 30, 0.04)
    band = lathe([(0.262, 0.165), (0.272, 0.175), (0.272, 0.195), (0.262, 0.205)], 5, 30, 0)
    cross = [box((0.06, 0.06, 0.24), 5, z=1.31, bevel=0.018), box((0.18, 0.06, 0.06), 5, z=1.34, bevel=0.018)]
    eyes = [ball(0.026, 4, side * 0.075, 0.222, 0.985, scale=(1, 0.6, 1.3), detail=8) for side in (-1, 1)]
    whiskers = [soft(lambda p, side=side: blend(limb(p, (0, 0.235, 0.925), (side * 0.07, 0.235, 0.915), 0.022, 0.026), limb(p, (side * 0.07, 0.235, 0.915), (side * 0.14, 0.2, 0.955), 0.026, 0.006), 0.02), ((-0.18, 0.13, 0.86), (0.18, 0.3, 1.0)), 0, 0.011, 260) for side in (-1, 1)]
    return [body, ring, head, band, *cross, *eyes, *whiskers]


# --- Pals: jelly with opinions -----------------------------------------------------------------
# Slots: 0 body, 1 belly, 2 eye white, 3 pupil, 4 hat, 5 gem.


def pal_face(y: float, z: float, size: float = 1.0, gap: float = 0.085, look: float = 0.0, brows: float | None = None):
    parts = []
    for side in (-1, 1):
        x = side * gap * size
        parts.append(ball(0.066 * size, 2, x, y, z, scale=(1, 0.6, 1.15), detail=11))
        parts.append(ball(0.037 * size, 3, x - side * 0.008, y + 0.03 * size, z + look, scale=(1, 0.5, 1.2), detail=9))
        parts.append(ball(0.012 * size, 2, x - side * 0.002 + 0.012, y + 0.049 * size, z + look + 0.02 * size, detail=5))
        if brows is not None:
            parts.append(tube([(x - side * 0.05 * size, y + 0.045, z + (0.085 - 0.03 * brows) * size), (x + side * 0.05 * size, y + 0.03, z + (0.085 + 0.03 * brows) * size)], 0.014 * size, 3, 6))
    return parts


def mouth(y: float, z: float, width: float = 0.04, bend: float = 0.022):
    return tube([(width * math.sin(a), y, z - bend * math.cos(a)) for a in np.linspace(-1.35, 1.35, 7)], 0.009, 3, 5)


def pal_body(points, height: float, width: float, waist: float = 0.0):
    body = limb(points, (0, 0, width * 0.86), (0, 0, height - width * 0.8), width, width * (0.84 - waist))
    for side in (-1, 1):
        body = blend(body, blob(points, (side * width * 0.55, 0.05, 0.055), 0.1, (1, 1.25, 0.62)), 0.06)
    return np.maximum(body, 0.004 - points[..., 2])


def pal(height: float, width: float, triangles: int = 900, extra=None, waist: float = 0.0):
    def distance(p):
        body = pal_body(p, height, width, waist)
        return extra(p, body) if extra else body

    side = width + 0.16
    return soft(distance, ((-side, -side, -0.02), (side, side + 0.2, height + 0.32)), 0, 0.02, triangles)


def arms(points, body, width: float, height: float, up: float = 0.0):
    for side in (-1, 1):
        body = blend(body, limb(points, (side * width * 0.85, 0.02, height), (side * (width + 0.085), 0.075, height - 0.1 + up), 0.05, 0.042), 0.04)
    return body


def pals_pawn():
    return [pal(0.58, 0.215, 700), *pal_face(0.185, 0.39, 0.95), mouth(0.212, 0.3)]


def pals_rook():
    body = pal(0.72, 0.27, 900, lambda p, b: arms(p, b, 0.27, 0.36))
    tower = lathe([(0.2, 0.62), (0.285, 0.63), (0.285, 0.7), (0.255, 0.72), (0.265, 0.9), (0.2, 0.9), (0.2, 0.8), (0, 0.8)], 4, 26, 0.02)
    cut(tower, *[box((0.1, 0.8, 0.2), 4, z=0.94, turn=(0, 0, turn)) for turn in (0, 60, 120)])
    return [body, tower, *pal_face(0.235, 0.47, 1.05, brows=1), mouth(0.268, 0.335, 0.045, -0.014)]


def pals_knight():
    def horse(p, body):
        body = blend(body, limb(p, (0, 0.06, 0.62), (0, 0.3, 0.52), 0.16, 0.115), 0.08)
        for side in (-1, 1):
            body = blend(body, limb(p, (side * 0.1, -0.03, 0.82), (side * 0.13, -0.04, 1.0), 0.055, 0.018), 0.03)
            body = carve(body, blob(p, (side * 0.05, 0.415, 0.55), 0.018), 0.015)
        return body

    body = pal(0.86, 0.235, 1300, horse, 0.06)
    locks = [ball(size, 4, 0, y, z, scale=(0.7, 1, 1), detail=9) for y, z, size in ((0.06, 0.9, 0.075), (-0.06, 0.91, 0.085), (-0.16, 0.82, 0.085), (-0.215, 0.7, 0.08), (-0.235, 0.57, 0.072))]
    grin = tube([(0.075 * math.sin(a), 0.33 + 0.075 * math.cos(a), 0.46) for a in np.linspace(-1.2, 1.2, 8)], 0.009, 3, 5)
    return [body, *locks, *pal_face(0.165, 0.735, 0.95, 0.095), grin]


def pals_bishop():
    body = pal(0.74, 0.225, 800, lambda p, b: arms(p, b, 0.225, 0.36, 0.02), 0.04)

    def mitre(p):
        hat = limb(p, (0, 0, 0.76), (0, 0, 1.08), 0.17, 0.03)
        hat = np.maximum(hat, 0.67 - p[..., 2])
        return carve(hat, np.abs((p[..., 2] - 0.93) * 0.8 - (p[..., 1] - 0.05) * 0.6) - 0.014, 0.01)

    hat = soft(mitre, ((-0.2, -0.2, 0.64), (0.2, 0.2, 1.14)), 4, 0.016, 700)
    trim = lathe([(0.165, 0.665), (0.2, 0.675), (0.2, 0.715), (0.165, 0.725)], 5, 24, 0.01)
    lids = []
    for side in (-1, 1):  # Eyes closed. At peace, mostly.
        lids.append(tube([(side * 0.085 + 0.045 * math.sin(a), 0.207, 0.5 - 0.024 * math.cos(a)) for a in np.linspace(-1.35, 1.35, 7)], 0.012, 3, 5))
    return [body, hat, trim, ball(0.034, 5, z=1.125, detail=8), *lids, mouth(0.226, 0.4, 0.035, 0.018)]


def pal_crown(z: float, size: float, spikes: int, slot: int = 4, flare: float = 1.25):
    crown = lathe([(size * 0.86, z), (size, z), (size * flare, z + 0.14), (size * (flare - 0.12), z + 0.14), (size * 0.86, z + 0.02)], slot, spikes * 8, 0, angle=50)
    for vertex in crown.data.vertices:
        if vertex.co.z > z + 0.08:
            turn = math.atan2(vertex.co.x, vertex.co.y) / (2 * math.pi) * spikes
            vertex.co.z += 0.1 * abs((turn % 1) * 2 - 1) - 0.05
    gems = [ball(0.028, 5, size * (flare - 0.03) * math.sin(a), size * (flare - 0.03) * math.cos(a), z + 0.2, detail=7) for a in np.arange(spikes) * 2 * math.pi / spikes + math.pi * 0]
    return [crown, *gems]


def pals_queen():
    body = pal(0.92, 0.25, 900, lambda p, b: arms(p, b, 0.25, 0.44, 0.03), 0.08)
    lashes = []
    for side in (-1, 1):
        for step in (0, 1):
            lashes.append(tube([(side * (0.13 + 0.012 * step), 0.21, 0.69 - 0.03 * step), (side * (0.175 + 0.014 * step), 0.215, 0.725 - 0.045 * step)], 0.009, 3, 5))
    lips = ball(0.034, 5, 0, 0.226, 0.525, scale=(1.15, 0.5, 0.7), detail=8)
    return [body, *pal_crown(0.87, 0.16, 6), ball(0.05, 5, z=0.96, detail=9), *pal_face(0.198, 0.655, 1.0), *lashes, lips]


def pals_king():
    body = pal(0.96, 0.29, 1000, lambda p, b: arms(p, b, 0.29, 0.44), 0.02)
    cross = [box((0.055, 0.05, 0.22), 4, z=1.26, bevel=0.014), box((0.16, 0.05, 0.055), 4, z=1.28, bevel=0.014)]
    cap = lathe([(0.17, 0.93), (0.19, 1.03), (0.14, 1.12), (0.05, 1.16), (0, 1.165)], 5, 22, 0.04)
    whiskers = [soft(lambda p, side=side: blend(limb(p, (0, 0.285, 0.545), (side * 0.085, 0.285, 0.525), 0.03, 0.036), limb(p, (side * 0.085, 0.285, 0.525), (side * 0.18, 0.245, 0.575), 0.036, 0.006), 0.025), ((-0.22, 0.17, 0.46), (0.22, 0.36, 0.63)), 4, 0.012, 320) for side in (-1, 1)]
    return [body, *pal_crown(0.92, 0.19, 5, flare=1.2), cap, *cross, *pal_face(0.24, 0.68, 1.1, brows=-0.6), *whiskers]


# --- Arcade: made of cubes ------------------------------------------------------------------------
# Slots: 0 body, 1 light, 2 dark, 3 glow.

CUBE = 0.075


def cubes(layers: dict[tuple[int, int, int], int]):
    """Only the faces that can be seen."""
    faces_by_slot: dict[int, list] = {}
    sides = (((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))), ((-1, 0, 0), ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0))),
             ((0, 1, 0), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0))), ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
             ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))), ((0, 0, -1), ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0))))
    for (x, y, z), slot in layers.items():
        for (dx, dy, dz), corners in sides:
            if (x + dx, y + dy, z + dz) in layers or (z == 0 and dz == -1):
                continue
            faces_by_slot.setdefault(slot, []).append([((x + a - 0.5) * CUBE, (y + b - 0.5) * CUBE, (z + c) * CUBE) for a, b, c in corners])
    parts = []
    for slot, faces in faces_by_slot.items():
        points = [point for face in faces for point in face]
        parts.append(make("cubes", points, [tuple(range(i, i + 4)) for i in range(0, len(points), 4)], slot, 20))
    return parts


def stack(rows):
    """Rows of ``(half width, slot[, skip])`` from the ground up; corners are left out to look round."""
    layers = {}
    for z, (half, slot, *rest) in enumerate(rows):
        reach = math.ceil(half)
        for x in range(-reach, reach + 1):
            for y in range(-reach, reach + 1):
                if x * x + y * y <= half * half + half * 0.9 and not (rest and rest[0](x, y)):
                    layers[x, y, z] = slot
    return layers


def arcade_pawn():
    return cubes(stack([(3, 0), (3, 3), (2, 0), (1, 0), (1, 0), (2, 1), (2, 0), (2, 0), (2, 0), (1, 1)]))


def arcade_rook():
    def gap(x, y):
        return x == 0 or y == 0 or abs(x) <= 1 and abs(y) <= 1

    def hollow(x, y):
        return abs(x) <= 1 and abs(y) <= 1

    return cubes(stack([(3, 0), (3, 3), (3, 0), (2, 0), (2, 0), (2, 0), (2, 1), (2, 0), (3, 1), (3, 0, hollow), (3, 0, gap), (3, 1, gap)]))


def arcade_bishop():
    layers = stack([(3, 0), (3, 3), (2, 0), (1, 0), (1, 0), (1, 0), (2, 1), (1, 0), (2, 0), (2, 0), (2, 0), (2, 0), (1, 0), (0, 0), (0, 3)])
    for x in range(-3, 4):
        for y, z in ((2, 11), (1, 10), (2, 10), (1, 11)):
            if (y, z) in ((2, 11), (1, 10)):
                layers.pop((x, y, z), None)
    return cubes(layers)


def arcade_knight():
    layers = stack([(3, 0), (3, 3), (2, 0)])
    picture = [  # Looking right. Top row first.
        "...m.a.....",
        "..mmaaa....",
        ".mmaaeaa...",
        ".maaaaaaa..",
        "mmaaaaaaaab",
        "mmaaaaa.aab",
        "mmaaaa.....",
        "mmaaaaa....",
        ".maaaaa....",
        "..aaaaa....",
    ]
    slots = {"a": 0, "m": 1, "b": 1, "e": 2}
    for row, line in enumerate(picture):
        z = 3 + len(picture) - 1 - row
        for column, char in enumerate(line):
            if char == ".":
                continue
            for x in (0,) if char == "m" and row < 2 else (-1, 0, 1):
                if char == "a" and row == 0 and x == 0:
                    continue
                layers[x, column - 4, z] = 0 if char == "e" and x == 0 else slots[char] if not (char == "m" and x) else 0
    for x in (-1, 1):
        layers[x, 1, 10] = 3
    return cubes(layers)


def arcade_queen():
    def points(x, y):
        return (abs(x), abs(y)) not in ((3, 0), (0, 3), (2, 2))

    def hollow(x, y):
        return abs(x) <= 1 and abs(y) <= 1

    return cubes(stack([(3, 0), (3, 3), (3, 0), (2, 0), (1, 0), (1, 0), (1, 0), (1, 0), (2, 1), (1, 0), (2, 0), (2, 0), (3, 1, hollow), (3, 0, points), (3, 3, points)]) | {(0, 0, 12): 1, (0, 0, 13): 3})


def arcade_king():
    layers = stack([(3, 0), (3, 3), (3, 0), (2, 0), (1, 0), (1, 0), (1, 0), (1, 0), (1, 0), (2, 1), (1, 0), (2, 0), (2, 0), (3, 1), (2, 0)])
    for z in range(15, 19):
        layers[0, 0, z] = 3
    layers[-1, 0, 17] = layers[1, 0, 17] = 3
    return cubes(layers)


# --- Duck chess ---------------------------------------------------------------------------------------
# One rubber duck for every look. Slots: 0 rubber, 1 bill, 2 eye, 3 gleam.


def duck_duck():
    def shape(p):
        body = blob(p, (0, -0.02, 0.2), 0.3, (0.9, 1.12, 0.68))
        tail = limb(p, (0, -0.2, 0.26), (0, -0.4, 0.42), 0.13, 0.025)
        neck = limb(p, (0, 0.1, 0.3), (0, 0.13, 0.5), 0.15, 0.15)
        head = blob(p, (0, 0.14, 0.6), 0.205)
        whole = blend(blend(body, tail, 0.12), blend(neck, head, 0.06), 0.08)
        for side in (-1, 1):
            wing = limb(p, (side * 0.25, 0.08, 0.25), (side * 0.29, -0.2, 0.3), 0.09, 0.03)
            whole = blend(whole, wing, 0.03)
        return np.maximum(whole, 0.012 - p[..., 2])

    def bill(p):
        upper = blob(p, (0, 0.35, 0.585), 0.1, (1.05, 1.0, 0.32))
        lower = blob(p, (0, 0.33, 0.55), 0.075, (0.95, 1.0, 0.3))
        return blend(upper, lower, 0.015)

    parts = [
        soft(shape, ((-0.42, -0.5, -0.02), (0.42, 0.42, 0.84)), 0, triangles=2600),
        soft(bill, ((-0.16, 0.2, 0.48), (0.16, 0.5, 0.66)), 1, resolution=0.012, triangles=500),
    ]
    for side in (-1, 1):
        parts.append(ball(0.036, 2, side * 0.105, 0.3, 0.665, detail=9))
        parts.append(ball(0.012, 3, side * 0.108, 0.331, 0.68, detail=6))
    return parts


# --- Files --------------------------------------------------------------------------------------------

NAMES = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen", "k": "king", "d": "duck"}


def reorder(indices, count: int):
    """Number vertices in order of use, so that the index differences are small."""
    order = np.full(count, -1)
    following = 0
    for index in indices:
        if order[index] < 0:
            order[index] = following
            following += 1
    return order


def pack(mesh: dict) -> tuple[dict, bytes]:
    """Positions as 16-bit steps, normals as bytes, each column on its own: small once zipped."""
    indices = mesh["indices"].reshape(-1, 3)
    indices = indices[np.lexsort((indices.min(axis=1),))]
    order = reorder(indices.ravel(), len(mesh["positions"]))
    back = np.argsort(order)
    indices = order[indices].ravel()
    # Blender's z is up; on the web it is y, and White looks towards -z.
    turn = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    positions = np.round(mesh["positions"][back] @ turn.T * 8192).astype("<i2")
    normals = np.round(mesh["normals"][back] @ turn.T * 127).astype("i1")
    extras = mesh["extras"][back].astype("u1")

    def steps(column):
        return np.diff(column, prepend=column.dtype.type(0)).astype(column.dtype)

    data = b"".join(steps(positions[:, axis]).tobytes() for axis in range(3))
    data += b"".join(steps(normals[:, axis]).tobytes() for axis in range(3))
    data += b"".join(steps(extras[:, column]).tobytes() for column in range(2))
    data += b"\0" * (len(data) % 2)
    data += steps(indices.astype("<u2")).tobytes()
    return {"vertices": len(positions), "indices": len(indices)}, data


def build(name: str) -> None:
    header, body = {}, b""
    for piece in ("d",) if name == "duck" else PIECES:
        reset()
        if name in cards.SUITS:
            tools = (horse_head, mane) if piece == "n" else ()
            parts = getattr(cards, NAMES[piece])(name, *tools)
        else:
            parts = globals()[f"{name}_{NAMES[piece]}"]()
        mesh = export(parts)
        info, data = pack(mesh)
        header[piece] = {"offset": len(body), **info}
        body += data
        print(f"  {name} {NAMES[piece]}: {info['indices'] // 3} triangles, height {mesh['positions'][:, 2].max():.2f}")
    head = json.dumps(header, separators=(",", ":")).encode()
    head += b" " * (-(len(head) + 4) % 4)
    TARGET.mkdir(parents=True, exist_ok=True)
    packed = gzip.compress(len(head).to_bytes(4, "little") + head + body, 9, mtime=0)
    (TARGET / f"{name}.bin").write_bytes(packed)
    print(f"{name}: {len(packed) / 1024:.0f} KB")


if __name__ == "__main__":
    for chosen in sys.argv[1:] or ("club", "lunch", "pals", "arcade", "duck", *cards.SUITS):
        build(chosen)
