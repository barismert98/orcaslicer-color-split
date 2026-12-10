# SPDX-License-Identifier: GPL-3.0-or-later
"""Dowels that join a color part to the base after printing them apart.

Each color piece that sits on the base gets up to two blind holes across its contact face, and
the base gets the matching holes; a separate dowel (a short chamfered pin) goes into both.
Dowels instead of pins grown on one part: holes print in any orientation, a pin would need
support whenever its part is laid on its side. Two dowels keep a piece from turning.

The dowels are made to print lying down: upright, a 3 mm pin stands on a spot and breaks
between its layers. Each hole's mouth is widened a little, because the first layers on the
bed spread and would otherwise keep the dowel out.

Places are found without the user's input: points on the piece's surface that face the base
are ranked by how far they are from the edge of the contact, and the best one is kept only if
a cylinder as wide as the hole plus its wall fits inside both the piece and the base.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import manifold3d
import numpy as np
from scipy.spatial import cKDTree

DOWEL_DIAMETER_MM = 3.0
DEPTHS_MM = (4.0, 3.5, 3.0, 2.5)  # each half of a dowel goes this deep; the deepest that fits
FITS_MM = {"snug": 0.10, "normal": 0.15, "loose": 0.25}  # radial play between dowel and hole
CLEARANCE_MM = FITS_MM["normal"]  # a push fit without glue; also what hole walls are measured with
RELIEF_MM = 0.4          # extra hole depth, so a dowel never bottoms out before the faces meet
LEAD_IN_MM = 0.3         # the hole mouth is this much wider: first layers on the bed spread
WALL_MM = 1.2            # plastic kept around and below each hole
CHAMFER_MM = 0.4         # on both ends of a dowel, so it finds its hole
FLAT_MM = 0.3            # cut off a dowel below and above: a face to lie on, a way out for air
MIN_SPACING_MM = 2 * (DOWEL_DIAMETER_MM / 2 + CLEARANCE_MM + WALL_MM)  # walls do not overlap
PROBE_MM = 0.2           # a surface point within this of the base faces it (the cut leaves a gap)
SAMPLE_SPACING_MM = 0.5  # between surface points searched for a dowel place
MAX_SAMPLES = 20000      # the spacing grows on big pieces to stay under this
MAX_TRIES = 12           # places tested with booleans for a single dowel
FIT_SHARE = 0.995        # share of the wall cylinder that must lie inside the part
SEGMENTS = 32
PIN_SPACING_MM = 2 * DOWEL_DIAMETER_MM  # between dowels lying side by side on the plate
_START_MM = 0.01         # holes start this far across the contact, to cut cleanly through it


@dataclass(frozen=True)
class Dowel:
    point: np.ndarray  # on the piece's contact face
    axis: np.ndarray   # unit vector from the piece into the base
    depth: float       # of the hole on each side; the dowel is twice as long


@dataclass
class Joined:
    base: manifold3d.Manifold
    inlays: dict[int, manifold3d.Manifold]
    pins: manifold3d.Manifold  # the dowels, lying side by side
    count: int


def unjoined(base: manifold3d.Manifold, inlays: dict[int, manifold3d.Manifold]) -> Joined:
    """The parts as they are, for a split without dowels."""
    return Joined(base, inlays, manifold3d.Manifold(), 0)


def join(base: manifold3d.Manifold, inlays: dict[int, manifold3d.Manifold],
         clearance: float = CLEARANCE_MM) -> Joined:
    """Drill every color piece that sits on ``base`` and the base under it; make the dowels.
    ``clearance`` is the radial play between a dowel and its hole."""
    new_inlays, depths = {}, []
    for colour, part in inlays.items():
        pieces = part.decompose() if not part.is_empty() else []
        drilled = []
        for piece in pieces:
            found = find(piece, base)
            if found:
                base, piece = drill(base, piece, found, clearance)
                depths += [d.depth for d in found]
            drilled.append(piece)
        new_inlays[colour] = manifold3d.Manifold.compose(drilled) if drilled else part
    return Joined(base, new_inlays, pins(depths), len(depths))


def find(piece: manifold3d.Manifold, base: manifold3d.Manifold) -> list[Dowel]:
    """Two dowel places on the contact of ``piece`` with ``base`` (so it cannot turn) when it
    is wide enough, else one, else none."""
    points, normals = _surface_samples(piece)
    touching = facing(points, normals, base)
    if not touching.any():
        return []
    elsewhere = points[~touching]
    room = (cKDTree(elsewhere).query(points[touching])[0] if len(elsewhere)
            else np.full(touching.sum(), np.inf))
    wall_radius = DOWEL_DIAMETER_MM / 2 + CLEARANCE_MM + WALL_MM
    roomy = room >= wall_radius
    places, axes, room = points[touching][roomy], normals[touching][roomy], room[roomy]
    if not len(places):
        return []
    pair = _far_pair(places)
    if pair is not None:
        found = [_placed(piece, base, places[i], axes[i]) for i in pair]
        if all(found):
            return found
    for i in np.argsort(-room)[:MAX_TRIES]:  # one dowel, as far inside the contact as fits
        dowel = _placed(piece, base, places[i], axes[i])
        if dowel:
            return [dowel]
    return []


def _placed(piece, base, point, axis) -> Dowel | None:
    """A dowel at ``point`` with the deepest hole that fits both parts, or None."""
    for depth in DEPTHS_MM:
        if _fits(piece, point, -axis, depth) and _fits(base, point, axis, depth):
            return Dowel(point.copy(), axis.copy(), depth)
    return None


def _far_pair(places: np.ndarray):
    """Indices of two places far apart (the outermost, then the one farthest from it), or
    None when no two are ``MIN_SPACING_MM`` apart."""
    first = int(np.argmax(np.linalg.norm(places - places.mean(axis=0), axis=1)))
    gaps = np.linalg.norm(places - places[first], axis=1)
    second = int(np.argmax(gaps))
    return (first, second) if gaps[second] >= MIN_SPACING_MM else None


def drill(base, piece, found: list[Dowel], clearance: float = CLEARANCE_MM):
    """``base`` and ``piece`` with a dowel hole at each place in ``found``."""
    into_base = [_hole(d.point - _START_MM * d.axis, d.axis, d.depth, clearance) for d in found]
    into_piece = [_hole(d.point + _START_MM * d.axis, -d.axis, d.depth, clearance) for d in found]
    add = manifold3d.OpType.Add
    return (base - manifold3d.Manifold.batch_boolean(into_base, add),
            piece - manifold3d.Manifold.batch_boolean(into_piece, add))


def _hole(start, direction, depth: float, clearance: float) -> manifold3d.Manifold:
    """What one blind hole takes out: the bore, and a cone widening its mouth by
    ``LEAD_IN_MM``. ``start`` lies ``_START_MM`` before the contact face."""
    radius = DOWEL_DIAMETER_MM / 2 + clearance
    lead = LEAD_IN_MM + _START_MM
    return (_cylinder(start, direction, depth + RELIEF_MM + _START_MM, radius)
            + _cylinder(start, direction, lead, radius + lead, radius))


def pins(depths: list[float]) -> manifold3d.Manifold:
    """One dowel per hole depth, lying on z=0 in a row along +x (empty for none)."""
    if not depths:
        return manifold3d.Manifold()
    return manifold3d.Manifold.compose([_pin(2 * depth).translate((i * PIN_SPACING_MM, 0, 0))
                                        for i, depth in enumerate(depths)])


def _pin(length: float) -> manifold3d.Manifold:
    """A dowel lying along y on z=0: chamfered at both ends, flat below and above."""
    r, c = DOWEL_DIAMETER_MM / 2, CHAMFER_MM
    upright = manifold3d.Manifold.batch_boolean([
        manifold3d.Manifold.cylinder(c, r - c, r, SEGMENTS),
        manifold3d.Manifold.cylinder(length - 2 * c, r, r, SEGMENTS).translate((0, 0, c)),
        manifold3d.Manifold.cylinder(c, r, r - c, SEGMENTS).translate((0, 0, length - c)),
    ], manifold3d.OpType.Add)
    half_height = r - FLAT_MM
    between_flats = manifold3d.Manifold.cube((4 * r, 2 * length, 2 * half_height), True)
    lying = upright.rotate((90, 0, 0)).translate((0, length / 2, 0))
    return (lying ^ between_flats).translate((0, 0, half_height))


def _surface_samples(solid: manifold3d.Manifold) -> tuple[np.ndarray, np.ndarray]:
    """Points spread over the surface of ``solid`` and the outward normal at each."""
    mesh = solid.to_mesh()
    V = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    F = np.asarray(mesh.tri_verts, dtype=np.int64).reshape(-1, 3)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cross = np.cross(b - a, c - a)
    area = np.linalg.norm(cross, axis=1) / 2
    keep = area > 1e-12
    a, b, c, cross, area = a[keep], b[keep], c[keep], cross[keep], area[keep]
    normal = cross / (2 * area[:, None])
    spacing = max(SAMPLE_SPACING_MM, math.sqrt(2 * area.sum() / MAX_SAMPLES))
    points, normals = [], []
    for k in np.unique(np.maximum(1, np.ceil(np.sqrt(2 * area) / spacing)).astype(int)):
        tri = np.flatnonzero(np.maximum(1, np.ceil(np.sqrt(2 * area) / spacing)).astype(int) == k)
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
        inside = (i + j) <= k
        u, v = i[inside] / k, j[inside] / k
        p = (a[tri, None] + u[None, :, None] * (b - a)[tri, None]
             + v[None, :, None] * (c - a)[tri, None])
        points.append(p.reshape(-1, 3))
        normals.append(np.repeat(normal[tri], len(u), axis=0))
    return np.vstack(points), np.vstack(normals)


def facing(points, normals, base: manifold3d.Manifold) -> np.ndarray:
    """Which surface points of a piece face ``base`` across at most ``PROBE_MM``."""
    lo, hi = np.array(base.bounding_box()[:3]), np.array(base.bounding_box()[3:])
    near = ((points >= lo - PROBE_MM) & (points <= hi + PROBE_MM)).all(axis=1)
    hit = np.zeros(len(points), dtype=bool)
    for i in np.flatnonzero(near):
        p = points[i]
        # from just inside the piece: a base face that touches the piece's face is still hit
        hit[i] = bool(base.ray_cast((p - PROBE_MM * normals[i]).tolist(),
                                    (p + PROBE_MM * normals[i]).tolist()))
    return hit


def _fits(solid: manifold3d.Manifold, point, direction, depth: float) -> bool:
    """Whether a hole ``depth`` deep along ``direction`` from ``point``, with its wall, lies
    inside ``solid``."""
    radius = DOWEL_DIAMETER_MM / 2 + CLEARANCE_MM + WALL_MM
    probe = _cylinder(point + PROBE_MM * direction, direction,
                      depth + RELIEF_MM + WALL_MM - PROBE_MM, radius)
    return (solid ^ probe).volume() >= FIT_SHARE * probe.volume()


def _cylinder(start, direction, length: float, radius: float,
              end_radius: float | None = None) -> manifold3d.Manifold:
    """A cylinder from ``start`` along the unit vector ``direction``; a cone narrowing or
    widening to ``end_radius`` when that is given."""
    z = np.asarray(direction, dtype=np.float64)
    z = z / np.linalg.norm(z)
    helper = np.array([1.0, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(helper, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    frame = np.column_stack([x, y, z, np.asarray(start, dtype=np.float64)])
    far = radius if end_radius is None else end_radius
    return manifold3d.Manifold.cylinder(length, radius, far, SEGMENTS).transform(frame)
