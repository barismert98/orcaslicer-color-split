# SPDX-License-Identifier: GPL-3.0-or-later
"""Leave out paint too narrow or too small to print.

A cut never runs exactly along a brush border, so hair-thin slivers of a color that came off
stay painted along the seam, and now and then a speck. No nozzle can print them, yet each one makes the slicer change
filament on a part that is otherwise a single color.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from . import paint, paintfix

UNPAINTED = 0
THINNEST_PRINTED = 0.2  # mm: half a line of the common 0.4 mm nozzle
_WELD = 1e-4  # mm between vertices that are the same point


def removed(V, F, codes: list, own_filament: int) -> list | None:
    """``codes`` without the painted patches too small to print; None if no paint of another
    filament is left. A patch is the paint of one filament on touching triangles."""
    V, F = np.asarray(V, dtype=np.float64), np.asarray(F, dtype=np.int64)
    shares = [(state, triangle, corners) for triangle, code in enumerate(codes) if code
              for state, corners in _by_state(V[F[triangle]], code, own_filament)]
    if not shares:
        return None
    vertex = _welded(V)[F]
    kept = list(codes)
    stays = False
    for state in {state for state, _, _ in shares}:
        same = [(triangle, corners) for s, triangle, corners in shares if s == state]
        for patch in _touching(vertex[[triangle for triangle, _ in same]]):
            if _prints(np.concatenate([same[i][1] for i in patch])):
                stays = True
                continue
            for triangle in (same[i][0] for i in patch):
                kept[triangle] = without(kept[triangle], state)
    return kept if stays else None


def without(code: str | None, state: int) -> str | None:
    """The ``paint_color`` string with everything painted ``state`` unpainted."""
    if not code:
        return None
    nibbles = [int(ch, 16) for ch in reversed(code)]
    position, painted = 0, False

    def node() -> list[int]:
        nonlocal position, painted
        head = nibbles[position]
        position += 1
        if head & 0b11:
            return [head] + [n for _ in range((head & 0b11) + 1) for n in node()]
        leaf = [head]
        found = head >> 2
        if found == 3:
            leaf.append(nibbles[position])
            position += 1
            found = leaf[-1] + 3
            if leaf[-1] == 0xF:
                leaf.append(nibbles[position])
                position += 1
                found = leaf[-1] + 18
        if found == state:
            return [UNPAINTED]
        painted = painted or found != UNPAINTED
        return leaf

    result = node()
    return "".join(format(n, "X") for n in reversed(result)) if painted else None


def _by_state(corners: np.ndarray, code: str, own_filament: int):
    leaves, states = paint.leaf_triangles(corners, code)
    for state in np.unique(states):
        if state not in (UNPAINTED, own_filament):
            yield int(state), leaves[states == state]


def _touching(vertices: np.ndarray) -> list[np.ndarray]:
    """Indices of the triangles (rows of vertex ids) in each group that shares vertices."""
    count = len(vertices)
    _, ids = np.unique(vertices.reshape(-1), return_inverse=True)
    rows, columns = np.repeat(np.arange(count), 3), count + ids.reshape(-1)
    size = count + int(ids.max()) + 1
    links = coo_matrix((np.ones(len(rows)), (rows, columns)), shape=(size, size))
    labels = connected_components(links, directed=False)[1][:count]
    order = np.argsort(labels, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(labels[order])) + 1)


def _prints(corners: np.ndarray) -> bool:
    """Whether a patch is worth a filament change. The painting was cleaned of islands under
    ``paintfix.MIN_AREA`` before the cut, so a patch that small is left over from the cut."""
    sides = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = 0.5 * float(np.linalg.norm(sides, axis=1).sum())
    return area >= paintfix.MIN_AREA and _width(corners, area) >= THINNEST_PRINTED


def _width(corners: np.ndarray, area: float) -> float:
    """Mean width: the area over the longest reach. A bent stripe comes out too wide, never too
    narrow, so paint that could print is not lost."""
    reach = float(np.linalg.norm(np.ptp(corners.reshape(-1, 3), axis=0)))
    return area / reach if reach else 0.0


def _welded(V: np.ndarray) -> np.ndarray:
    _, ids = np.unique(np.round(V / _WELD).astype(np.int64), axis=0, return_inverse=True)
    return ids.reshape(-1)
