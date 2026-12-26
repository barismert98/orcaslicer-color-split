# SPDX-License-Identifier: GPL-3.0-or-later
"""The record of a split: every printed piece, its number, where it sits and how it comes off.

The numbers are the thread through the whole job. The same one is on the piece in the picture,
in the list beside it, on the object in OrcaSlicer and in the assembly guide.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import dowels, project3mf

BASE, COLOUR, DOWEL = "base", "color", "dowel"
UP = np.array([0.0, 0.0, 1.0])


@dataclass
class Piece:
    kind: str                # one of the three kinds above
    number: int              # 0 for the base; a dowel has its color piece's number
    part: project3mf.Part    # as it is printed: turned to lie flat, named, on its filament
    assembled: np.ndarray    # the same vertices where they sit in the finished model
    pull: np.ndarray         # unit vector: the way it comes off the base (zero for the base)
    volume: float            # mm^3
    dowel_lengths: list[float] = field(default_factory=list)  # of the dowels that hold it


def object_name(stem: str, kind: str, number: int, filament: int, length: float = 0.0) -> str:
    """What the piece is called in OrcaSlicer's object list."""
    if kind == BASE:
        return f"{stem} base"
    if kind == DOWEL:
        return f"{stem} dowel for #{number} ({length:g} mm)"
    return f"{stem} #{number} (filament {filament})"


def _middle(V) -> np.ndarray:
    return (V.min(axis=0) + V.max(axis=0)) / 2


class Joints:
    """Finds the joint of each exported piece: the pieces carry no link to the solid they
    were drilled as, but drilling leaves a piece's bounding box where it was."""

    def __init__(self, joints: list[dowels.Joint]):
        self._waiting = list(enumerate(joints, start=1))
        self._next_number = len(joints) + 1
        self._pins = [(number, dowel) for number, joint in self._waiting for dowel in joint.dowels]

    def take(self, colour: int, V) -> tuple[int, dowels.Joint]:
        """The number and joint of the color piece with these vertices, once each."""
        same = [entry for entry in self._waiting if entry[1].colour == colour]
        middle = _middle(V)
        if not same:  # solids that touch along an edge count once there and twice in the mesh
            self._next_number += 1
            return self._next_number - 1, dowels.Joint(colour, middle, UP, ())
        nearest = min(same, key=lambda entry: np.linalg.norm(entry[1].centre - middle))
        self._waiting.remove(nearest)
        return nearest

    def pin(self, V) -> tuple[int, dowels.Dowel]:
        """The piece number and place of the dowel lying at these vertices (see ``dowels.pins``)."""
        return self._pins[round(float(_middle(V)[0]) / dowels.PIN_SPACING_MM)]


def dowel_in_place(V, dowel: dowels.Dowel) -> np.ndarray:
    """A dowel's vertices moved from the row it is printed in to its hole."""
    along = np.asarray(dowel.axis, dtype=np.float64)
    helper = np.eye(3)[int(np.argmin(np.abs(along)))]
    side = np.cross(helper, along)
    side /= np.linalg.norm(side)
    turn = np.stack([side, along, np.cross(side, along)])  # rows: where x, y and z go
    return (V - _middle(V)) @ turn + dowel.point
