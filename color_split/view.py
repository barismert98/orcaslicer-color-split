# SPDX-License-Identifier: GPL-3.0-or-later
"""The model and its pieces as the tab's 3D picture and the assembly guide draw them.

A scene is a small description plus one block of corner coordinates. Every triangle carries its
own three corners, because neighbors can have different colors and the shading is flat. The
coordinates are 16-bit steps of the model's largest side: 100 mm in steps of 0.0015 mm.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass

import numpy as np

from . import paint, pieces

STEPS = 65535                 # the largest 16-bit coordinate
MAX_TRIANGLES = 400_000       # what a laptop's graphics turns smoothly
_COARSER = 0.7                # each try at thinning a heavy scene keeps this much of the grid
_FIRST_GRID = 1500            # cells along the largest side in the first try
CLEAR_OF_BASE = 0.12          # gap between a pulled piece and its seat, of the model's diagonal
CHUNK_BYTES = 384 * 1024      # of coordinates per message; a multiple of 3, so base64 joins up


@dataclass
class Scene:
    about: dict       # for JSON: pieces with their runs of triangles, scale, count
    corners: bytes    # little-endian uint16, x y z per corner

    def chunks(self) -> list[str]:
        """The coordinates as base64 texts that can be joined."""
        return [base64.b64encode(self.corners[at:at + CHUNK_BYTES]).decode("ascii")
                for at in range(0, len(self.corners), CHUNK_BYTES)]


def of_painted(name: str, leaves: np.ndarray, states: np.ndarray, base: int) -> Scene:
    """The model as it is painted: one piece in as many colors as it has."""
    slots = np.where(states == 0, base, states)
    return _scene([({"number": 0, "kind": pieces.BASE, "name": name, "filament": base,
                     "away": [0.0, 0.0, 0.0]}, leaves, slots)])


def of_pieces(parts: list[pieces.Piece]) -> Scene:
    """Every piece where it sits in the finished model, with the way it moves off the base."""
    away = _distances(parts)
    entries = []
    for part, distance in zip(parts, away):
        corners, slots = _coloured(part)
        entries.append(({
            "number": part.number, "kind": part.kind, "name": part.part.name,
            "filament": part.part.extruder, "away": (part.pull * distance).round(3).tolist(),
        }, corners, slots))
    return _scene(entries)


def paint_areas(parts: list[pieces.Piece]) -> dict[int, float]:
    """mm^2 of paint in each filament that stays on parts printed in another one."""
    areas: dict[int, float] = {}
    for piece in parts:
        if piece.part.codes is None:
            continue
        corners, slots = _coloured(piece)
        faces = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0],
                                              corners[:, 2] - corners[:, 0]), axis=1)
        for slot in np.unique(slots):
            if slot != piece.part.extruder:
                areas[int(slot)] = areas.get(int(slot), 0.0) + float(faces[slots == slot].sum())
    return areas


def _distances(parts: list[pieces.Piece]) -> list[float]:
    """How far each piece moves: clear of its seat; a dowel stops halfway to its piece."""
    everything = np.vstack([p.assembled for p in parts])
    gap = CLEAR_OF_BASE * float(np.linalg.norm(np.ptp(everything, axis=0)))
    moves = {p.number: float(np.ptp(p.assembled @ p.pull)) + gap
             for p in parts if p.kind == pieces.COLOUR}
    return [{pieces.BASE: 0.0, pieces.COLOUR: moves.get(p.number, 0.0),
             pieces.DOWEL: moves.get(p.number, 0.0) / 2}[p.kind] for p in parts]


def _coloured(piece: pieces.Piece) -> tuple[np.ndarray, np.ndarray]:
    faces, filament = np.asarray(piece.part.F), piece.part.extruder
    if piece.part.codes is None:
        return piece.assembled[faces], np.full(len(faces), filament)
    corners, states = paint.split_mesh(piece.assembled, faces, piece.part.codes)
    return corners, np.where(states == 0, filament, states)


def _scene(entries: list) -> Scene:
    points = [np.asarray(corners, dtype=np.float64).reshape(-1, 3) for _, corners, _ in entries]
    low = np.min([p.min(axis=0) for p in points], axis=0)
    high = np.max([p.max(axis=0) for p in points], axis=0)
    side = float((high - low).max()) or 1.0
    whole = [((p - low) / side).reshape(-1, 3, 3) for p in points]
    thinned = _thinned(whole, [np.asarray(slots) for _, _, slots in entries])
    described, blocks, first = [], [], 0
    for (about, _, _), (triangles, slots) in zip(entries, thinned):
        order = np.argsort(slots, kind="stable")
        runs = []
        for slot in np.unique(slots):
            count = int((slots == slot).sum())
            runs.append({"filament": int(slot), "first": first, "count": count})
            first += count
        blocks.append(np.rint(triangles[order] * STEPS).astype("<u2"))
        described.append({**about, "runs": runs, "box": _box(triangles, low, side)})
    return Scene({"pieces": described, "origin": low.tolist(), "side": side,
                  "size": (high - low).tolist(), "triangles": first},
                 b"".join(block.tobytes() for block in blocks))


def _box(triangles, low, side) -> list:
    points = triangles.reshape(-1, 3)
    if not len(points):
        return [low.tolist(), low.tolist()]
    return [(points.min(axis=0) * side + low).round(3).tolist(),
            (points.max(axis=0) * side + low).round(3).tolist()]


def _thinned(whole: list, slots: list) -> list:
    """The same triangles, or for a heavy scene the ones left after rounding the corners to a
    grid just coarse enough: the picture stays right to a fraction of a pixel's width."""
    kept, grid = list(zip(whole, slots)), _FIRST_GRID
    while sum(len(triangles) for triangles, _ in kept) > MAX_TRIANGLES:
        kept = [_rounded(triangles, own, round(grid)) for triangles, own in zip(whole, slots)]
        grid *= _COARSER
    return kept


def _rounded(triangles, slots, grid: int) -> tuple[np.ndarray, np.ndarray]:
    cells = np.rint(triangles * grid)
    a, b, c = cells[:, 0], cells[:, 1], cells[:, 2]
    standing = ((a != b).any(axis=1) & (b != c).any(axis=1) & (a != c).any(axis=1))
    return cells[standing] / grid, slots[standing]
