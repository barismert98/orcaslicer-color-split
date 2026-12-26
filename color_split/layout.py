# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the parts lie on the bed: one plate per filament, or around the model already there.

Parts are treated as the rectangles they cover on the bed. Largest first, each one takes the
free spot nearest to the middle, touching a neighbor at ``GAP_MM`` or an edge of the area.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

GAP_MM = 5.0
EDGE_MM = 8.0  # kept clear along the bed's edge: brims and skirts need it
TOWER_DEPTH_MM = 45.0  # room for the prime tower, whose depth OrcaSlicer decides while slicing
TOWER_BRIM_MM = 5.0
_GROW_STEPS = 24  # how finely ``around`` widens its ring before it gives up
_EPSILON = 1e-6
_CORNER = re.compile(r"(-?\d+(?:\.\d+)?)x(-?\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def depth(self) -> float:
        return self.y1 - self.y0

    @property
    def middle(self) -> tuple[float, float]:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    def grown(self, by: float) -> "Rect":
        return Rect(self.x0 - by, self.y0 - by, self.x1 + by, self.y1 + by)

    def overlaps(self, other: "Rect") -> bool:
        return (self.x0 < other.x1 - _EPSILON and other.x0 < self.x1 - _EPSILON
                and self.y0 < other.y1 - _EPSILON and other.y0 < self.y1 - _EPSILON)

    def holds(self, other: "Rect") -> bool:
        return (other.x0 >= self.x0 - _EPSILON and other.x1 <= self.x1 + _EPSILON
                and other.y0 >= self.y0 - _EPSILON and other.y1 <= self.y1 + _EPSILON)


@dataclass(frozen=True)
class Bed:
    """The printable area, and the corner some printers keep for themselves."""
    area: Rect
    blocked: tuple[Rect, ...] = ()
    tower: Rect | None = None  # where the prime tower stands on plates that swap filament

    @property
    def usable(self) -> Rect:
        return self.area.grown(-EDGE_MM)


DEFAULT_BED = Bed(Rect(0.0, 0.0, 180.0, 180.0))  # fits nearly every printer


def footprint(vertices) -> Rect:
    V = np.asarray(vertices, dtype=np.float64)
    low, high = V.min(axis=0), V.max(axis=0)
    return Rect(float(low[0]), float(low[1]), float(high[0]), float(high[1]))


def bed_from_settings(settings: dict) -> Bed:
    """The bed of a project's settings (``Metadata/project_settings.config``)."""
    area = _bounds(settings.get("printable_area"))
    if area is None or area.width <= 2 * EDGE_MM or area.depth <= 2 * EDGE_MM:
        return DEFAULT_BED
    excluded = _bounds(settings.get("bed_exclude_area"))
    blocked = (excluded,) if excluded and excluded.width > 0 and excluded.depth > 0 else ()
    return Bed(area, blocked, _tower(settings))


def _bounds(corners) -> Rect | None:
    text = corners if isinstance(corners, str) else ",".join(map(str, corners or []))
    points = [(float(x), float(y)) for x, y in _CORNER.findall(text)]
    if not points:
        return None
    xs, ys = zip(*points)
    return Rect(min(xs), min(ys), max(xs), max(ys))


def _tower(settings: dict) -> Rect | None:
    if str(settings.get("enable_prime_tower", "1")) != "1":
        return None
    try:
        x, y, width = (float(_first(settings[key]))
                       for key in ("wipe_tower_x", "wipe_tower_y", "prime_tower_width"))
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return Rect(x, y, x + width, y + TOWER_DEPTH_MM).grown(TOWER_BRIM_MM)


def _first(value):
    return value[0] if isinstance(value, (list, tuple)) else value


def pack(sizes, area: Rect, taken=(), gap: float = GAP_MM) -> list[Rect | None]:
    """A spot in ``area`` for each (width, depth), clear of ``taken``; None where none is left."""
    spots: list[Rect | None] = [None] * len(sizes)
    occupied = list(taken)
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i][0] * sizes[i][1]):
        spots[i] = _nearest_spot(sizes[i], area, occupied, gap)
        if spots[i] is not None:
            occupied.append(spots[i])
    return spots


def rows(sizes, gap: float, row_width: float) -> list[Rect]:
    """Spots side by side along +x, back edges on one line, a new row toward -y when one would
    get wider than ``row_width``. The lower left corner of them all is at 0, 0."""
    spots: list[Rect] = []
    cursor = back = row_depth = 0.0
    for width, depth in sizes:
        if cursor > 0 and cursor + width > row_width + _EPSILON:
            cursor, back, row_depth = 0.0, back - row_depth - gap, 0.0
        spots.append(Rect(cursor, back - depth, cursor + width, back))
        cursor += width + gap
        row_depth = max(row_depth, depth)
    lowest = min((spot.y0 for spot in spots), default=0.0)
    return [Rect(s.x0, s.y0 - lowest, s.x1, s.y1 - lowest) for s in spots]


def _nearest_spot(size, area: Rect, occupied: list[Rect], gap: float) -> Rect | None:
    width, depth = size
    mid_x, mid_y = area.middle
    xs = {mid_x - width / 2, area.x0, area.x1 - width}
    ys = {mid_y - depth / 2, area.y0, area.y1 - depth}
    for other in occupied:
        xs |= {other.x0 - gap - width, other.x1 + gap, other.middle[0] - width / 2}
        ys |= {other.y0 - gap - depth, other.y1 + gap, other.middle[1] - depth / 2}
    keep_clear = [other.grown(gap) for other in occupied]
    best, best_distance = None, None
    for x in sorted(xs):
        for y in sorted(ys):
            spot = Rect(x, y, x + width, y + depth)
            distance = (spot.middle[0] - mid_x) ** 2 + (spot.middle[1] - mid_y) ** 2
            if best_distance is not None and distance >= best_distance - _EPSILON:
                continue
            if area.holds(spot) and not any(spot.overlaps(other) for other in keep_clear):
                best, best_distance = spot, distance
    return best


@dataclass
class Plate:
    filament: int
    spots: list[tuple[int, Rect]]  # (index of the part, where it lies on this plate)
    swaps: bool = False  # paint left on a part: this plate still changes filament


def by_filament(sizes, filaments, bed: Bed, painted=()) -> list[Plate]:
    """One plate per filament, more where one is full: the first part's filament, then by number.

    The base comes first in the list, and the plate that carries it is the one to print first:
    every other part is tried against it.

    ``painted`` holds the indices of parts that keep paint of another color: their plate still
    prints with filament changes, so it leaves the prime tower its room. A part that fits nowhere
    gets a plate of its own, in the middle, for the user to see and scale.
    """
    plates = []
    for filament in sorted(set(filaments), key=lambda f: (f != filaments[0], f)):
        waiting = [i for i, f in enumerate(filaments) if f == filament]
        while waiting:
            swaps = any(i in painted for i in waiting)
            taken = bed.blocked + ((bed.tower,) if swaps and bed.tower else ())
            spots = pack([sizes[i] for i in waiting], bed.usable, taken)
            placed = [(i, spot) for i, spot in zip(waiting, spots) if spot is not None]
            if not placed:
                biggest = max(waiting, key=lambda i: sizes[i][0] * sizes[i][1])
                (spot,) = pack([sizes[biggest]], bed.area, taken)
                placed = [(biggest, spot or _centered(sizes[biggest], bed.area))]
            on_plate = {i for i, _ in placed}
            plates.append(Plate(filament, placed, any(i in painted for i in on_plate)))
            waiting = [i for i in waiting if i not in on_plate]
    return plates


def _centered(size, area: Rect) -> Rect:
    x, y = area.middle[0] - size[0] / 2, area.middle[1] - size[1] / 2
    return Rect(x, y, x + size[0], y + size[1])


def around(sizes, standing: list[Rect], bed: Bed) -> list[Rect] | None:
    """Spots for every part clear of what is ``standing`` on the plate, or None without room.

    The parts of all colors print on this one plate, so the prime tower keeps its room.

    OrcaSlicer centers an imported group on the bed whatever its coordinates say. The two
    largest parts therefore go to opposite corners of a frame around the bed's middle: the
    group is then as large as the frame, and centering it moves nothing. The smallest frame
    that takes every part wins. A single part always lands in the middle.
    """
    taken = [*bed.blocked, *([bed.tower] if bed.tower else []), *standing]
    if len(sizes) == 1:
        middle = _centered(sizes[0], bed.area)
        clear = bed.usable.holds(middle) and not any(middle.overlaps(other.grown(GAP_MM))
                                                     for other in taken)
        return [middle] if clear else None
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][0] * sizes[i][1])
    usable, (mid_x, mid_y) = bed.usable, bed.area.middle
    for step in range(1, _GROW_STEPS + 1):
        half_x, half_y = (side * step / _GROW_STEPS / 2 for side in (usable.width, usable.depth))
        frame = Rect(mid_x - half_x, mid_y - half_y, mid_x + half_x, mid_y + half_y)
        for flipped in (False, True):
            spots = _in_frame(sizes, order, frame, flipped, taken)
            if spots is not None:
                return spots
    return None


def _in_frame(sizes, order, frame: Rect, flipped: bool, taken) -> list[Rect] | None:
    first, second, *rest = order
    (w1, d1), (w2, d2) = sizes[first], sizes[second]
    left = Rect(frame.x0, frame.y1 - d1, frame.x0 + w1, frame.y1)
    right = Rect(frame.x1 - w2, frame.y0, frame.x1, frame.y0 + d2)
    if flipped:
        left = Rect(frame.x0, frame.y0, frame.x0 + w1, frame.y0 + d1)
        right = Rect(frame.x1 - w2, frame.y1 - d2, frame.x1, frame.y1)
    corners = [left, right]
    if not all(frame.holds(corner) for corner in corners) or left.grown(GAP_MM).overlaps(right):
        return None
    if any(corner.overlaps(other.grown(GAP_MM)) for corner in corners for other in taken):
        return None
    others = pack([sizes[i] for i in rest], frame, [*taken, *corners])
    if any(spot is None for spot in others):
        return None
    spots = {first: left, second: right, **dict(zip(rest, others))}
    return [spots[i] for i in range(len(sizes))]
