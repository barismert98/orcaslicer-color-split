# SPDX-License-Identifier: GPL-3.0-or-later
"""The two ways from finished parts to a plate: a project of their own with one plate per
filament, or the open plate, clear of what stands on it."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

from . import groups, layout, project3mf
from .pieces import Piece

SETTINGS_ENTRY = "Metadata/project_settings.config"


def project_settings(project_3mf) -> dict:
    """The printer, filament and process settings an exported project carries, {} if none."""
    with zipfile.ZipFile(project_3mf) as archive:
        if SETTINGS_ENTRY not in archive.namelist():
            return {}
        return json.loads(archive.read(SETTINGS_ENTRY))


def plan(parts: list[Piece], bed: layout.Bed) -> list[layout.Plate]:
    """Which part goes on which plate."""
    sizes = [_size(piece) for piece in parts]
    return layout.by_filament(sizes, [p.part.extruder for p in parts], bed,
                              painted={i for i, p in enumerate(parts) if keeps_paint(p)})


def keeps_paint(piece: Piece) -> bool:
    return any(piece.part.codes or ())


def as_project(path, name: str, parts: list[Piece], settings: dict,
               orca_version: str | None = None) -> list[layout.Plate]:
    """Write the parts as a project with one plate per filament; returns its plates."""
    bed = layout.bed_from_settings(settings)
    plates = plan(parts, bed)
    sheets = [project3mf.PlateSheet(plate_name(n, plates),
                                    [(parts[i].part, spot) for i, spot in plate.spots])
              for n, plate in enumerate(plates)]
    project3mf.write_plates(path, name, sheets, (bed.area.width, bed.area.depth), settings,
                            orca_version)
    return plates


def plate_name(index: int, plates: list[layout.Plate]) -> str:
    """'Filament 2', and 'Filament 2 (2 of 3)' where one plate was not enough."""
    filament = plates[index].filament
    same = [i for i, plate in enumerate(plates) if plate.filament == filament]
    count = f" ({same.index(index) + 1} of {len(same)})" if len(same) > 1 else ""
    return f"Filament {filament}{count}"


def on_open_plate(path, name: str, parts: list[Piece], standing: list[layout.Rect],
                  bed: layout.Bed, orca_version: str | None = None) -> bool:
    """Write the parts for the open plate, clear of what is ``standing`` on it. Without that much
    room nothing is written and the answer is False: OrcaSlicer would put them into the model."""
    made = groups.grouped([piece.part for piece in parts])
    sizes = [group.size for group in made]
    spots = layout.around(sizes, standing, bed)
    if spots is None:
        return False
    project3mf.write_spots(path, name, made, spots, orca_version)
    return True


def _size(piece: Piece) -> tuple[float, float]:
    rect = layout.footprint(piece.part.V)
    return rect.width, rect.depth


def unused(path: Path) -> Path:
    """``path``, or 'cat_plates_2.3mf' and so on: the user may have saved their work in a file
    sent earlier, so none is ever written again."""
    free, count = path, 1
    while free.exists():
        count += 1
        free = path.with_name(f"{path.stem}_{count}{path.suffix}")
    return free


def file_beside(split_project: Path, ending: str) -> Path:
    """'cat_split.3mf' -> 'cat_plates.3mf' in the same folder."""
    stem = split_project.stem.removesuffix("_split")
    return split_project.with_name(f"{stem}_{ending}.3mf")
