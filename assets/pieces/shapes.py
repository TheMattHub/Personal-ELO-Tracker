"""Modelling helpers on top of Blender (the ``bpy`` package).

A piece is a list of parts. Each part is one mesh with one colour slot. White's pieces
look towards +y, z is up, and one square of the board is one unit wide.
"""

from __future__ import annotations

import math

import bpy  # isort: skip  (it provides the next two)
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from skimage.measure import marching_cubes


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make(name: str, vertices, faces, slot: int, smooth_angle: float = 40.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, vertex)) for vertex in vertices], [], [tuple(map(int, face)) for face in faces])
    mesh.validate()
    part = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(part)
    part["slot"] = slot
    part["angle"] = smooth_angle
    recalculate(part)
    return part


def recalculate(part) -> None:
    edit = bmesh.new()
    edit.from_mesh(part.data)
    bmesh.ops.remove_doubles(edit, verts=edit.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(edit, faces=edit.faces)
    edit.to_mesh(part.data)
    edit.free()


def modify(part, kind: str, **settings):
    """Apply one Blender modifier."""
    modifier = part.modifiers.new(kind, kind)
    for key, value in settings.items():
        setattr(modifier, key, value)
    result = bpy.data.meshes.new_from_object(part.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    part.modifiers.clear()
    part.data = result
    return part


def move(part, x=0.0, y=0.0, z=0.0, turn=(0, 0, 0), scale=(1, 1, 1)):
    """Scale, then turn (degrees, around x, y and z), then shift."""
    rotation = Matrix.Rotation(math.radians(turn[2]), 4, "Z") @ Matrix.Rotation(math.radians(turn[1]), 4, "Y")
    rotation = rotation @ Matrix.Rotation(math.radians(turn[0]), 4, "X")
    part.data.transform(Matrix.Translation((x, y, z)) @ rotation @ Matrix.Diagonal((*scale, 1)))
    if scale[0] * scale[1] * scale[2] < 0:
        recalculate(part)
    return part


def rounded(points, radius: float, steps: int = 3):
    """Replace the corners of a line with small curves."""
    points = [np.array(point[:2], float) for point in points]
    line = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        start, end = before - corner, after - corner
        lengths = np.linalg.norm(start), np.linalg.norm(end)
        reach = min(radius, 0.48 * lengths[0], 0.48 * lengths[1])
        a, b = corner + start / lengths[0] * reach, corner + end / lengths[1] * reach
        for step in range(steps + 1):
            t = step / steps
            line.append((1 - t) ** 2 * a + 2 * t * (1 - t) * corner + t**2 * b)
    line.append(points[-1])
    return line


def lathe(points, slot: int = 0, segments: int = 28, radius: float = 0.012, steps: int = 3, wobble=None, angle=50.0):
    """Turn a profile of ``(radius, height)`` points around the z axis.

    ``wobble(turn, height)`` may scale the radius, for flutes, folds and swirls.
    """
    line = rounded(points, radius, steps) if radius else [np.array(point, float) for point in points]
    vertices, faces = [], []
    for r, z in line:
        for index in range(segments):
            turn = 2 * math.pi * index / segments
            size = max(r, 0.0) * (wobble(turn, z) if wobble else 1)
            vertices.append((size * math.sin(turn), size * math.cos(turn), z))
    for row in range(len(line) - 1):
        for index in range(segments):
            a, b = row * segments + index, row * segments + (index + 1) % segments
            faces.append((a, b, b + segments, a + segments))
    for row in (0, len(line) - 1):
        if line[row][0] > 1e-4:
            faces.append(tuple(range(row * segments, (row + 1) * segments)))
    return make("lathe", vertices, faces, slot, angle)


def ball(radius: float, slot: int = 0, x=0.0, y=0.0, z=0.0, scale=(1, 1, 1), detail: int = 12, turn=(0, 0, 0)):
    mesh = bpy.data.meshes.new("ball")
    edit = bmesh.new()
    bmesh.ops.create_uvsphere(edit, u_segments=detail + detail // 2, v_segments=detail, radius=radius)
    edit.to_mesh(mesh)
    edit.free()
    part = bpy.data.objects.new("ball", mesh)
    bpy.context.collection.objects.link(part)
    part["slot"], part["angle"] = slot, 180.0
    return move(part, x, y, z, turn, scale)


def box(size, slot: int = 0, x=0.0, y=0.0, z=0.0, turn=(0, 0, 0), bevel: float = 0.0, steps: int = 2):
    w, d, h = (value / 2 for value in size)
    corners = [(i * w, j * d, k * h) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    part = make("box", corners, faces, slot, 50.0)
    if bevel:
        modify(part, "BEVEL", width=bevel, segments=steps, limit_method="NONE")
    return move(part, x, y, z, turn)


def slab(outline, thickness: float, slot: int = 0, bevel: float = 0.02, steps: int = 3):
    """A flat shape in the y-z plane, like a biscuit, ``thickness`` wide along x."""
    count = len(outline)
    vertices = [(side * thickness / 2, y, z) for side in (-1, 1) for y, z in outline]
    faces = [tuple(range(count)), tuple(range(2 * count - 1, count - 1, -1))]
    faces += [(i, (i + 1) % count, count + (i + 1) % count, count + i) for i in range(count)]
    part = make("slab", vertices, faces, slot, 60.0)
    return modify(part, "BEVEL", width=bevel, segments=steps, limit_method="ANGLE", angle_limit=math.radians(50))


def tube(path, radius, slot: int = 0, sides: int = 8, closed: bool = False):
    """A round wire along points. ``radius`` is a number or one number per point."""
    path = [Vector(point) for point in path]
    radii = radius if hasattr(radius, "__len__") else [radius] * len(path)
    vertices, faces = [], []
    normal = None
    for index, point in enumerate(path):
        before = path[index - 1] if index or closed else point
        after = path[(index + 1) % len(path)] if index + 1 < len(path) or closed else point
        along = (after - before).normalized()
        if normal is None:
            normal = along.orthogonal().normalized()
        normal = (normal - along * normal.dot(along)).normalized()
        across = along.cross(normal)
        for side in range(sides):
            turn = 2 * math.pi * side / sides
            vertices.append(point + (normal * math.cos(turn) + across * math.sin(turn)) * radii[index])
    rings = len(path) if closed else len(path) - 1
    for ring in range(rings):
        for side in range(sides):
            a, b = ring * sides + side, ring * sides + (side + 1) % sides
            c, d = ((ring + 1) % len(path)) * sides + (side + 1) % sides, ((ring + 1) % len(path)) * sides + side
            faces.append((a, b, c, d))
    if not closed:
        faces += [tuple(range(sides)), tuple(range((len(path) - 1) * sides, len(path) * sides))]
    return make("tube", vertices, faces, slot, 60.0)


def cut(part, *tools):
    """Remove the space of ``tools`` from ``part``."""
    for tool in tools:
        modify(part, "BOOLEAN", operation="DIFFERENCE", object=tool, solver="EXACT")
        bpy.data.objects.remove(tool)
    recalculate(part)
    return part


# --- Soft shapes: described by a distance, then turned into a mesh ------------------


def blend(a, b, softness: float):
    """Join two distances with a smooth seam."""
    h = np.clip(0.5 + 0.5 * (b - a) / softness, 0, 1)
    return b + (a - b) * h - softness * h * (1 - h)


def carve(a, b, softness: float):
    """Remove ``b`` from ``a``."""
    return -blend(-a, b, softness)


def blob(points, centre, radius: float, stretch=(1, 1, 1)):
    centre, stretch = np.array(centre, float), np.array(stretch, float)
    away = (points - centre) / stretch
    return (np.linalg.norm(away, axis=-1) - radius) * stretch.min()


def limb(points, start, end, radius_start: float, radius_end: float, flat: float = 1.0):
    """A capsule whose ends may differ in size. ``flat`` above 1 makes it narrower along x."""
    scale = np.array([flat, 1, 1])
    points, start, end = points * scale, np.array(start) * scale, np.array(end) * scale
    along = end - start
    t = np.clip(((points - start) @ along) / (along @ along), 0, 1)
    return np.linalg.norm(points - start - t[..., None] * along, axis=-1) - (radius_start + (radius_end - radius_start) * t)


def soft(distance, bounds, slot: int = 0, resolution: float = 0.02, triangles: int = 1600):
    """Mesh of the points where ``distance(points)`` is zero, with exact smooth normals."""
    low, high = np.array(bounds[0], float), np.array(bounds[1], float)
    axes = [np.arange(low[i], high[i] + resolution, resolution) for i in range(3)]
    values = distance(np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1))
    vertices, faces, _, _ = marching_cubes(values, 0.0, spacing=(resolution,) * 3)
    part = make("soft", vertices + low, faces, slot, 180.0)
    if len(faces) > triangles:
        modify(part, "DECIMATE", ratio=triangles / len(faces))
    return part


# --- Export ----------------------------------------------------------------------------


def shade(parts, rays: int = 48, reach: float = 0.7):
    """How open each corner is to its surroundings, 0 to 1: baked soft shadow."""
    vertices, faces = [], []
    for part in parts:
        start = len(vertices)
        vertices += [vertex.co.copy() for vertex in part.data.vertices]
        faces += [tuple(start + index for index in face.vertices) for face in part.data.polygons]
    ground = len(vertices)
    vertices += [Vector(corner) for corner in ((-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0))]
    faces.append((ground, ground + 1, ground + 2, ground + 3))
    tree = BVHTree.FromPolygons(vertices, faces)
    golden = math.pi * (3 - math.sqrt(5))
    directions = []
    for index in range(rays):
        height = math.sqrt(1 - (index + 0.5) / rays)
        flat = math.sqrt(1 - height**2)
        directions.append(Vector((flat * math.cos(golden * index), flat * math.sin(golden * index), height)))

    def openness(point, normal) -> float:
        turn = normal.to_track_quat("Z", "Y")
        blocked = 0.0
        for direction in directions:
            _, _, _, distance = tree.ray_cast(point + normal * 0.004, turn @ direction, reach)
            if distance is not None:
                blocked += 1 - (distance / reach) ** 0.7
        return 1 - blocked / rays

    return openness


def export(parts) -> dict:
    """Vertices with position, normal, slot and shade, ready to be written to a file."""
    openness = shade(parts)
    positions, normals, extras, indices = [], [], [], []
    for part in parts:
        mesh = part.data
        slot, angle = int(part["slot"]), math.radians(part["angle"])
        edit = bmesh.new()
        edit.from_mesh(mesh)
        bmesh.ops.triangulate(edit, faces=edit.faces)
        bmesh.ops.dissolve_degenerate(edit, edges=edit.edges, dist=1e-5)
        for face in edit.faces:
            face.normal_update()
        seen = {}
        for face in edit.faces:
            if face.calc_area() < 1e-9 or len(face.verts) != 3:
                continue
            for vertex in face.verts:
                normal = Vector()
                for other in vertex.link_faces:
                    if angle >= math.pi - 0.01 or face.normal.angle(other.normal, 0) < angle:
                        normal += other.normal * next(loop.calc_angle() for loop in other.loops if loop.vert is vertex)
                normal = normal.normalized() if normal.length > 1e-9 else face.normal.copy()
                key = (vertex.index, *(round(value, 2) for value in normal))
                if key not in seen:
                    seen[key] = len(positions)
                    positions.append(tuple(vertex.co))
                    normals.append(tuple(normal))
                    extras.append((slot, round(255 * max(0.0, min(1.0, openness(vertex.co, normal))))))
                indices.append(seen[key])
        edit.free()
    return {
        "positions": np.array(positions, float),
        "normals": np.array(normals, float),
        "extras": np.array(extras, int),
        "indices": np.array(indices, int),
    }
