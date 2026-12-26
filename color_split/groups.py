# SPDX-License-Identifier: GPL-3.0-or-later
"""Which parts share an object when they are imported into an open project.

Every part is an object of its own, except the tiny ones. When a file added to an open project
holds an object under 8 mm³, OrcaSlicer takes it for a model saved in inches and offers to scale
it (Model.cpp, ``looks_like_imperial_units``); "Yes" makes the small parts 25 times too large.
A tiny part therefore lies beside a larger one inside the same object, still a part of its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import layout
from .stl import mesh_volume

SMALLEST_OBJECT_MM3 = 8.5  # OrcaSlicer asks under 8 mm³; the rest is room for rounding


@dataclass
class Group:
    """The parts of one object, the first one naming it, and where each lies in the group."""
    parts: list              # of project3mf.Part
    spots: list[layout.Rect]  # with the group's lower left corner at 0, 0

    @property
    def size(self) -> tuple[float, float]:
        return max(spot.x1 for spot in self.spots), max(spot.y1 for spot in self.spots)


def grouped(parts: list) -> list[Group]:
    """The parts as objects, each large enough for OrcaSlicer to take its size for real."""
    volumes = [mesh_volume(part.V, part.F) for part in parts]
    tiny = [i for i, volume in enumerate(volumes) if volume < SMALLEST_OBJECT_MM3]
    guests: dict[int, list[int]] = {}
    for filament in sorted({parts[i].extruder for i in tiny}):
        small = [i for i in tiny if parts[i].extruder == filament]
        host = _host(parts, volumes, small)
        guests[host] = [*guests.get(host, []), *(i for i in small if i != host)]
    moved = {i for held in guests.values() for i in held}
    return [_group([part, *(parts[g] for g in guests.get(i, []))])
            for i, part in enumerate(parts) if i not in moved]


def _host(parts, volumes, small: list[int]) -> int:
    """The part the ``small`` ones of a filament join: the largest on the same filament, or the
    largest of all when that filament has too little to stand alone."""
    filament = parts[small[0]].extruder
    same = [i for i, part in enumerate(parts) if part.extruder == filament]
    enough = max(volumes[i] for i in same) >= SMALLEST_OBJECT_MM3 or (
        sum(volumes[i] for i in same) >= SMALLEST_OBJECT_MM3)
    return max(same if enough else range(len(parts)), key=lambda i: volumes[i])


def _group(parts: list) -> Group:
    sizes = [(rect.width, rect.depth) for rect in (layout.footprint(part.V) for part in parts)]
    widest = max(width for width, _ in sizes)
    return Group(parts, layout.rows(sizes, layout.GAP_MM, widest))
