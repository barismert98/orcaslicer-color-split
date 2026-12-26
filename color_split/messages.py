# SPDX-License-Identifier: GPL-3.0-or-later
"""What the tab is told: pieces, plates and 3D scenes as plain data for the page."""
from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from . import landing, layout, view
from .pieces import Piece


def swatch(slot: int, filaments: tuple[list, list]) -> dict:
    """One filament slot as the page shows it: number, preset name, project color."""
    names, colours = filaments
    return {"filament": slot,
            "preset": names[slot - 1] if 0 < slot <= len(names) else None,
            "color": colours[slot - 1] if 0 < slot <= len(colours) else None}


def surface(slot: int, shares: dict, filaments: tuple[list, list]) -> dict:
    return {**swatch(slot, filaments), "share": round(shares.get(slot, 0.0), 2)}


def painted_colours(base: int, shares: dict, filaments: tuple[list, list]) -> list[dict]:
    return [surface(slot, shares, filaments) for slot in sorted(shares) if slot != base]


def piece_rows(parts: list[Piece], filaments: tuple[list, list]) -> list[dict]:
    """One row per printed piece, in the order of the 3D scene."""
    rows = []
    for piece in parts:
        size = np.ptp(piece.part.V, axis=0)
        rows.append({**swatch(piece.part.extruder, filaments),
                     "kind": piece.kind, "number": piece.number, "name": piece.part.name,
                     "volume": round(piece.volume, 1), "size": [round(float(s), 1) for s in size],
                     "dowels": [round(float(length), 1) for length in piece.dowel_lengths],
                     "painted": landing.keeps_paint(piece), "supports": piece.part.supports})
    return rows


def plate_rows(parts: list[Piece], plates: list[layout.Plate],
               filaments: tuple[list, list]) -> list[dict]:
    """One row per plate of the parts' own project: its filament and which pieces are on it."""
    return [{**swatch(plate.filament, filaments), "name": landing.plate_name(n, plates),
             "swaps": plate.swaps, "pieces": [i for i, _ in plate.spots]}
            for n, plate in enumerate(plates)]


def paint_left(parts: list[Piece], shares: dict[int, float], surface: float) -> dict[int, float]:
    """For each painted filament, the fraction (0 to 1) of its paint that no part took off."""
    left = view.paint_areas(parts)
    fractions = {}
    for filament, share in shares.items():
        painted = share / 100 * surface
        fractions[filament] = min(1.0, left.get(filament, 0.0) / painted) if painted else 0.0
    return fractions


def scene(what: str, made: view.Scene, seq) -> Iterator[dict]:
    """A 3D scene as messages: what is in it first, then its corners in pieces the bridge takes."""
    chunks = made.chunks()
    yield {"type": "scene", "what": what, "seq": seq, "about": made.about, "chunks": len(chunks)}
    for i, data in enumerate(chunks):
        yield {"type": "scene_chunk", "what": what, "seq": seq, "i": i, "data": data}
