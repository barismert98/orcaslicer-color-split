# SPDX-License-Identifier: GPL-3.0-or-later
"""A small test print to find the dowel fit for one printer and filament.

Two bars with three holes each and a row of dowels, drilled by the same code a split uses.
The "up" bar has its holes on top, like a base. The "bed" bar has them on the bed, like a color
part laid flat. A letter on top names the fit of each hole (S, N, L), and so do the notches in
the long side: one for Snug, two for Normal, three for Loose.
"""
from __future__ import annotations

from pathlib import Path

import manifold3d
import numpy as np

from . import dowels, project3mf

FILE_NAME = "color-split-dowel-fit-test.3mf"
TITLE = "Color Split dowel fit test"
FIT_ORDER = ("snug", "normal", "loose")
BAR_MM = (44.0, 16.0, 6.0)    # high enough for the deepest hole and the wall below it
FIRST_HOLE_MM = 8.0           # from the bar's end to the first hole's center
HOLE_PITCH_MM = 14.0
HOLE_Y_MM = 6.0               # leaves the far side of the bar's top to the letters
HOLE_DEPTH_MM = dowels.DEPTHS_MM[0]
NOTCH_MM = (1.0, 0.8)         # along the bar, and into its side
NOTCH_PITCH_MM = 2.0
SPARE_DOWELS = 3              # so every hole of both bars can hold a dowel at once
PART_GAP_MM = 5.0
ROW_WIDTH_MM = 160.0

# Letters are cut in, not raised: the top stays flat, so the bars also print turned over.
LETTERS = {
    "snug": (".####",
             "#....",
             "#....",
             ".###.",
             "....#",
             "....#",
             "####."),
    "normal": ("#...#",
               "##..#",
               "##..#",
               "#.#.#",
               "#..##",
               "#..##",
               "#...#"),
    "loose": ("#....",
              "#....",
              "#....",
              "#....",
              "#....",
              "#....",
              "#####"),
}
PIXEL_MM = 0.8                # two lines of a 0.4 mm nozzle
PIXEL_OVERLAP_MM = 0.02       # pixels that meet only at a corner would leave a non-manifold edge
LETTER_DEPTH_MM = 0.6
LETTER_Y_MM = 9.2             # past the widened mouth of the loosest hole


def hole_x(index: int) -> float:
    return FIRST_HOLE_MM + index * HOLE_PITCH_MM


def _notches(index: int) -> manifold3d.Manifold:
    """``index + 1`` slots in the long side at y=0, centered on that hole."""
    count = index + 1
    width, depth = NOTCH_MM
    slots = []
    for k in range(count):
        x = hole_x(index) + (k - (count - 1) / 2) * NOTCH_PITCH_MM - width / 2
        slots.append(manifold3d.Manifold.cube((width, 2 * depth, 2 * BAR_MM[2])).translate((x, -depth, 0)))
    return manifold3d.Manifold.batch_boolean(slots, manifold3d.OpType.Add)


def _letter(index: int) -> manifold3d.Manifold:
    """What the letter beside that hole takes out of the top of a bar resting on z=0."""
    rows = LETTERS[FIT_ORDER[index]]
    left = hole_x(index) - len(rows[0]) * PIXEL_MM / 2
    side = PIXEL_MM + PIXEL_OVERLAP_MM
    pixel = manifold3d.Manifold.cube((side, side, 2 * LETTER_DEPTH_MM))
    bottom = BAR_MM[2] - LETTER_DEPTH_MM
    pixels = [pixel.translate((left + column * PIXEL_MM, LETTER_Y_MM + line * PIXEL_MM, bottom))
              for line, row in enumerate(reversed(rows))
              for column, mark in enumerate(row) if mark == "#"]
    return manifold3d.Manifold.batch_boolean(pixels, manifold3d.OpType.Add)


def bars() -> tuple[manifold3d.Manifold, manifold3d.Manifold]:
    """The "up" bar and the "bed" bar, each resting on z=0."""
    height = BAR_MM[2]
    up = manifold3d.Manifold.cube(BAR_MM)
    bed = up.translate((0, 0, height))  # stacked like a color part on its base while drilling
    for index, fit in enumerate(FIT_ORDER):
        place = dowels.Dowel(np.array([hole_x(index), HOLE_Y_MM, height]), np.array([0.0, 0.0, -1.0]),
                             HOLE_DEPTH_MM)
        up, bed = dowels.drill(up, bed, [place], dowels.FITS_MM[fit])
    marks = manifold3d.Manifold.batch_boolean(
        [mark(index) for index in range(len(FIT_ORDER)) for mark in (_notches, _letter)],
        manifold3d.OpType.Add)
    return up - marks, bed.translate((0, 0, -height)) - marks


def pins() -> manifold3d.Manifold:
    """A dowel for every hole of both bars, lying side by side."""
    return dowels.pins([HOLE_DEPTH_MM] * (len(FIT_ORDER) + SPARE_DOWELS))


def _part(name: str, solid: manifold3d.Manifold) -> project3mf.Part:
    mesh = solid.to_mesh()
    return project3mf.Part(name, np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3],
                           np.asarray(mesh.tri_verts, dtype=np.int64).reshape(-1, 3))


def write(path: Path, orca_version: str | None = None) -> Path:
    """Write the bars and dowels as a 3MF that is not sliced. ``orca_version`` is the running
    OrcaSlicer's version, so it opens the file without the "old version" notice."""
    up, bed = bars()
    parts = [_part("fit_holes_up", up), _part("fit_holes_on_bed", bed), _part("fit_dowels", pins())]
    path.parent.mkdir(parents=True, exist_ok=True)
    return project3mf.write_separate(path, TITLE, parts, gap=PART_GAP_MM, row_width=ROW_WIDTH_MM,
                                     orca_version=orca_version)
