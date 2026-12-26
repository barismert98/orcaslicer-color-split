# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a color part so it prints well lying on the bed.

A part cut off the base stands the way it stood on the model: an inlay from a side wall hangs
upright, a cap faces down. Printed apart, each part should rest on a flat face with as little
overhang as possible. The flat face that met the base is preferred: its dowel holes then print
upright, and it is hidden once the part is back on the base, so the faces that show are not
the ones marked by the bed.

Each flat face of the part is tried as the one lying on the bed and scored in mm²: the area
that would need support, minus a reward for the area resting on the bed.
"""
from __future__ import annotations

import math

import manifold3d
import numpy as np

from . import dowels

DOWN = np.array([0.0, 0.0, -1.0])
OVERHANG_COSINE = math.cos(math.radians(45))  # a face tilted further down than this needs support
ON_BED_COSINE = math.cos(math.radians(1))     # a face this close to straight down lies on the bed
BED_TOLERANCE_MM = 0.05   # ... when it is also within this of the part's lowest point
BED_REWARD = 0.5          # mm² of overhang that one mm² of bed contact makes up for
CONTACT_BONUS_MM2 = 40.0  # the face that met the base wins unless it scores this much worse
MIN_BED_MM2 = 1.0         # a face smaller than this, or than MIN_BED_SHARE of the surface,
MIN_BED_SHARE = 0.02      # is nothing to stand on
MAX_CANDIDATES = 12       # flat faces tried, largest first
MAX_CONTACT_PROBES = 2000  # triangles tested against the base to find the contact face
FACE_DECIMALS = 2         # normals equal to this many decimals belong to one flat face
LAYER_MM = 0.2            # how finely a part is looked through for layers that start in mid-air
MIN_FOOTING_SHARE = 0.05  # of the widest layer: a ball or a dome on its top would roll off the bed
MIN_ISLAND_MM2 = 0.2      # smaller ones are roughness of the mesh, about one nozzle width across
_DEGENERATE = 1e-12
_SAME_DIRECTION = 1e-6


def lay_flat(V, F, base=None) -> np.ndarray:
    """The vertices ``V`` turned so the part rests on its best flat face, facing -z.

    Returns ``V`` itself when the part already lies that way or has no flat face to stand on.
    ``base`` is the solid the part was cut from; the face that met it is preferred.
    """
    V = np.asarray(V, dtype=np.float64)
    corners = V[np.asarray(F, dtype=np.int64).reshape(-1, 3)]
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    twice_area = np.linalg.norm(cross, axis=1)
    real = twice_area > _DEGENERATE
    corners, normals, areas = corners[real], cross[real] / twice_area[real, None], twice_area[real] / 2
    if not len(areas):
        return V
    directions, face_of = _flat_faces(normals, areas)
    contact = None if base is None else _contact_face(corners, normals, areas, face_of,
                                                      len(directions), base)
    largest = list(np.argsort(-np.bincount(face_of, weights=areas))[:MAX_CANDIDATES])
    if contact is not None and contact not in largest:
        largest.append(contact)
    candidates = [(DOWN, False)] + [(directions[k], k == contact) for k in largest]
    min_bed = max(MIN_BED_MM2, MIN_BED_SHARE * float(areas.sum()))
    best_key, best = None, None
    for direction, met_base in candidates:
        bed, overhang = _bed_and_overhang(corners, normals, areas, direction)
        if bed < min_bed:
            continue
        cost = overhang - BED_REWARD * bed - (CONTACT_BONUS_MM2 if met_base else 0.0)
        turn = math.acos(float(np.clip(direction @ DOWN, -1.0, 1.0)))
        key = (round(cost, 6), turn)  # equally good: the smaller turn, so a good part stays
        if best_key is None or key < best_key:
            best_key, best = key, direction
    if best is None or np.allclose(best, DOWN, atol=_SAME_DIRECTION):
        return V
    return V @ _rotation_onto_down(best).T


def needs_supports(V, F) -> bool:
    """True when the part, standing as it is, cannot be printed on its own: its first layer is
    next to nothing, or some layer starts in mid-air. OrcaSlicer refuses to slice the first kind.
    """
    V = np.asarray(V, dtype=np.float64)
    standing = V - [0.0, 0.0, V[:, 2].min()]
    solid = manifold3d.Manifold(manifold3d.Mesh(standing.astype(np.float32),
                                                np.asarray(F, dtype=np.uint32)))
    if solid.is_empty() or standing[:, 2].max() <= LAYER_MM:
        return False  # nothing, or a single layer: it lies on the bed whole
    first, *rest = (solid.slice(z)
                    for z in np.arange(LAYER_MM / 2, standing[:, 2].max(), LAYER_MM))
    widest = max((layer.area() for layer in rest), default=0.0)
    if first.area() < max(MIN_BED_MM2, MIN_FOOTING_SHARE * widest):
        return True
    below = first
    for layer in rest:
        if any(region.area() >= MIN_ISLAND_MM2 and (region ^ below).is_empty()
               for region in layer.decompose()):
            return True
        below = layer
    return False


def _flat_faces(normals, areas) -> tuple[np.ndarray, np.ndarray]:
    """(unit normal of each flat face, the face each triangle belongs to)."""
    _, face_of = np.unique(np.round(normals, FACE_DECIMALS), axis=0, return_inverse=True)
    face_of = face_of.reshape(-1)
    summed = np.zeros((face_of.max() + 1, 3))
    np.add.at(summed, face_of, normals * areas[:, None])
    length = np.linalg.norm(summed, axis=1)
    return summed / np.where(length > 0, length, 1.0)[:, None], face_of


def _contact_face(corners, normals, areas, face_of, face_count: int, base) -> int | None:
    """The flat face with the most area against ``base``, or None when the part does not
    touch it."""
    probed = (np.arange(len(areas)) if len(areas) <= MAX_CONTACT_PROBES
              else np.unique(np.linspace(0, len(areas) - 1, MAX_CONTACT_PROBES).astype(int)))
    touching = dowels.facing(corners[probed].mean(axis=1), normals[probed], base)
    against = np.bincount(face_of[probed][touching], weights=areas[probed][touching],
                          minlength=face_count)
    face = int(np.argmax(against))
    return face if against[face] > 0 else None


def _bed_and_overhang(corners, normals, areas, down) -> tuple[float, float]:
    """With ``down`` pointing at the bed: (area resting on it, area that needs support)."""
    facing_down = normals @ down
    depth = corners @ down
    on_bed = (facing_down >= ON_BED_COSINE) & (depth.min(axis=1) >= depth.max() - BED_TOLERANCE_MM)
    overhang = (facing_down > OVERHANG_COSINE) & ~on_bed
    return float(areas[on_bed].sum()), float(areas[overhang].sum())


def _rotation_onto_down(direction) -> np.ndarray:
    """The rotation that takes the unit vector ``direction`` to -z."""
    axis = np.cross(direction, DOWN)
    sine, cosine = float(np.linalg.norm(axis)), float(direction @ DOWN)
    if sine < _DEGENERATE:
        return np.eye(3) if cosine > 0 else np.diag([1.0, -1.0, -1.0])  # half a turn about x
    x, y, z = axis / sine
    K = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + sine * K + (1.0 - cosine) * (K @ K)
