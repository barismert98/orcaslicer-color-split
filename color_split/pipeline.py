# SPDX-License-Identifier: GPL-3.0-or-later
"""Split one painted object of a 3MF into inlay STLs and a pocketed base STL."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from . import (basepaint, dowels, notes, orient, paint, paintfix, pieces, project3mf, slivers,
               solids, surface, threemf)
from .pieces import Piece
from .solids import Cancelled, ExportError
from .stl import mesh_volume, write_stl

__all__ = ["Cancelled", "ExportError", "Scan", "Summary", "run", "scan"]

STEPS = 4                  # decoding, cutting, dowels, writing; ``progress`` counts from 0
DOWELS_OFF = "off"         # the dowel fit that drills no holes
PART_GAP_MM = 5.0          # between neighboring parts, so OrcaSlicer sees them as apart
BED_MARGIN_MM = 10.0       # kept free at each side of the bed when the parts are set in rows
_PRINT_ORDER = {pieces.BASE: 0, pieces.COLOUR: 1, pieces.DOWEL: 2}
DEFAULT_ROW_WIDTH_MM = 160.0  # a row of parts when the bed's width is not known


@dataclass
class Summary:
    object_name: str
    files: list[Path] = field(default_factory=list)
    volumes: dict[str, float] = field(default_factory=dict)
    skipped: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    project: Path | None = None  # every part an object of its own, for the plate or File > Import
    pieces: dict[str, int] = field(default_factory=dict)  # file name -> separate pieces
    base: int = 1  # the object's own filament
    shares: dict[int, float] = field(default_factory=dict)  # filament -> percent of the surface
    parts: list[Piece] = field(default_factory=list)  # everything to print, one by one
    surface: float = 0.0  # mm^2 of the whole painted model


@dataclass
class Scan:
    name: str
    base: int
    shares: dict[int, float]  # filament -> percent of the surface
    leaves: np.ndarray        # the painted surface as triangles, each on one filament
    states: np.ndarray


def paint_area(corners) -> float:
    corners = np.asarray(corners, dtype=np.float64).reshape(-1, 3, 3)
    return float(0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0],
                                               corners[:, 2] - corners[:, 0]), axis=1).sum())


def surface_shares(leaves, states) -> dict[int, float]:
    """Percent of the surface on each filament, from the decoded paint leaves."""
    leaves, states = np.asarray(leaves, dtype=np.float64).reshape(-1, 3, 3), np.asarray(states)
    areas = 0.5 * np.linalg.norm(np.cross(leaves[:, 1] - leaves[:, 0],
                                          leaves[:, 2] - leaves[:, 0]), axis=1)
    total = float(areas.sum())
    if total <= 0:
        return {}
    return {int(s): 100.0 * float(areas[states == s].sum()) / total for s in np.unique(states)}


def _decoded(obj: threemf.ObjectMesh):
    """The paint leaves as the split sees them: brush specks already cleaned away."""
    leaves, states = paint.split_mesh(obj.V, obj.F, obj.codes, obj.part_extruders)
    return (leaves, *paintfix.clean_states(leaves, states))


def scan(threemf_path, index: int) -> Scan:
    """Which filaments object ``index`` is painted with, and how much of its surface each has."""
    obj = threemf.read_object(threemf_path, index)
    leaves, states, _ = _decoded(obj)
    return Scan(obj.name, obj.extruder, surface_shares(leaves, states), leaves, states)


def _piece(stem: str, is_colour: bool, is_base: bool, V, F, extruder: int, codes,
           joints: pieces.Joints) -> Piece:
    """The record of one separate piece, named and numbered, lying as it was cut."""
    kind, number, pull, lengths, assembled = pieces.BASE, 0, np.zeros(3), [], V
    if is_colour:
        kind = pieces.COLOUR
        number, joint = joints.take(extruder, V)
        pull, lengths = joint.pull, [2 * dowel.depth for dowel in joint.dowels]
    elif not is_base:
        kind = pieces.DOWEL
        number, dowel = joints.pin(V)
        pull, lengths = -dowel.axis, [2 * dowel.depth]
        assembled = pieces.dowel_in_place(V, dowel)
    name = pieces.object_name(stem, kind, number, extruder, lengths[0] if lengths else 0.0)
    return Piece(kind, number, project3mf.Part(name, V, F, extruder, codes), assembled, pull,
                 mesh_volume(V, F), lengths)


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\|?*\x00-\x1f]+', "_", name).strip(" .") or "object"


def _needs_supports(piece: pieces.Piece, obj) -> bool:
    """A color part is laid down here, so whether it stands is ours to settle. The base stands
    the way the user stood the model: supports are added only if the split took its footing."""
    if piece.kind == pieces.DOWEL or not orient.needs_supports(piece.part.V, piece.part.F):
        return False
    return piece.kind == pieces.COLOUR or not orient.needs_supports(obj.V, obj.F)


def run(threemf_path, index: int, out_dir,
        progress: Callable[[int, int, str], bool] = lambda step, total, msg: True,
        split_joints: bool = False, surface_mode: str = "paint",
        surface_thickness: float = surface.DEFAULT_THICKNESS,
        orca_version: str | None = None, lay_flat: bool = True,
        dowel_fit: str = "normal", bed_width: float | None = None) -> Summary:
    """Read object ``index``, split it, and write the STLs into ``out_dir``.

    ``progress(step, total, message)`` returning False cancels (raises ``Canceled``); the
    fraction of ``step`` is how far that step is. On cancel or error
    nothing is written unless every part was built. ``orca_version`` is the running
    OrcaSlicer's version, written into the project so its import shows no notice.
    ``lay_flat`` turns each color part in the project to print lying on the bed; the STLs
    keep the parts where they sit on the model. ``dowel_fit`` is how tightly the dowels sit in
    their holes (a key of ``dowels.FITS_MM``), or "off" for parts without dowel holes.
    ``bed_width`` is the printer's bed along x, so the rows of parts fit it.
    """
    if dowel_fit != DOWELS_OFF and dowel_fit not in dowels.FITS_MM:
        raise ValueError(f"dowel fit must be off, {', '.join(dowels.FITS_MM)}, not {dowel_fit!r}")
    if surface_mode not in ("paint", "raise", "inlay"):
        raise ValueError(f"surface paint mode must be paint, raise or inlay, not {surface_mode!r}")
    lo, hi = surface.THICKNESS_RANGE
    if not lo <= surface_thickness <= hi:
        raise ValueError(f"surface paint thickness must be between {lo} and {hi} mm")

    def step(n: float, message: str) -> None:
        if not progress(n, STEPS, message):
            raise Cancelled()

    step(0, "reading project")
    obj = threemf.read_object(threemf_path, index)
    summary = Summary(object_name=obj.name)
    step(1, "decoding paint")
    leaves, states, islands = _decoded(obj)
    summary.base, summary.shares = obj.extruder, surface_shares(leaves, states)
    summary.surface = paint_area(leaves)
    repairs: list[str] = []
    solid = solids.object_manifold(obj.V, obj.F, repairs)
    step(2, "looking for places to cut")
    result = solids.split(solid, leaves, states, obj.extruder,
                          split_joints=split_joints, surface_mode=surface_mode,
                          surface_thickness=surface_thickness,
                          progress=lambda done, of: step(2 + done / of, f"cutting piece {done + 1} of {of}"))
    w = summary.warnings
    w.extend([*repairs, *notes.about_paint(islands),
              *notes.about_split(result, surface_mode, surface_thickness)])
    joined = (dowels.unjoined(result.base, result.inlays) if dowel_fit == DOWELS_OFF
              else dowels.join(result.base, result.inlays, dowels.FITS_MM[dowel_fit],
                               lambda n, of: step(3 + n / of,
                                                  f"fitting dowels to piece {n + 1} of {of}")))
    result.base, result.inlays = joined.base, joined.inlays
    w.extend(notes.about_dowels(joined.count))
    out_dir = Path(out_dir)
    stem = _safe(obj.name)
    colour_files = {f"{stem}_color{colour}.stl": colour for colour in sorted(result.inlays)}
    parts = [(f"{stem}_base.stl", result.base, obj.extruder)] + [
        (name, result.inlays[colour], colour) for name, colour in colour_files.items()]
    parts.append((f"{stem}_dowels.stl", joined.pins, obj.extruder))
    meshes = []
    for n, (name, m, extruder) in enumerate(parts):
        step(4 + n / len(parts), "preparing the parts")
        if m.is_empty():
            continue
        V, F = solids.export_mesh(m)
        codes = None
        if m is result.base and result.painted is not None:
            F, codes = basepaint.transfer(V, F, obj.V, obj.F, obj.codes, obj.part_extruders,
                                          result.painted, obj.extruder,
                                          verbatim=not result.surface_parts)
        elif result.painted is not None and extruder in result.part_paint:
            # colors too thin to be parts stay painted on the part around them
            only = np.isin(result.painted.states, list(result.part_paint[extruder]))
            on_part = replace(result.painted, states=np.where(only, result.painted.states, extruder))
            F, codes = basepaint.transfer(V, F, obj.V, obj.F, obj.codes, obj.part_extruders,
                                          on_part, extruder, verbatim=False)
        if codes is not None and colour_files:
            codes = slivers.removed(V, F, codes, extruder)
        meshes.append((name, (V, F), m.volume(), extruder, codes))
    out_dir.mkdir(parents=True, exist_ok=True)
    project = out_dir / f"{stem}_split.3mf"
    for old in [out_dir / f"{stem}_base.stl", out_dir / f"{stem}_dowels.stl", project,
                *out_dir.glob(f"{stem}_color*.stl")]:
        old.unlink(missing_ok=True)  # files from an earlier run would otherwise be loaded too
    for name, (V, F), volume, _, _ in meshes:
        write_stl(out_dir / name, V, F)
        summary.files.append(out_dir / name)
        summary.volumes[name] = volume
    # every separate piece its own part, so each can be printed (or moved) on its own
    joints, turned = pieces.Joints(joined.joints), 0
    for name, (V, F), _, extruder, codes in meshes:
        label = solids.edge_components(F)
        found = np.unique(label)
        summary.pieces[name] = len(found)
        for one in found:
            assembled, Fp = solids._compact(V, F[label == one])
            part_codes = None if codes is None else [codes[t] for t in np.flatnonzero(label == one)]
            piece = _piece(stem, name in colour_files, name.endswith("_base.stl"), assembled, Fp,
                           extruder, part_codes, joints)
            if lay_flat and piece.kind == pieces.COLOUR:
                piece.part.V = orient.lay_flat(assembled, Fp, result.base)
                turned += piece.part.V is not assembled
            piece.part.supports = _needs_supports(piece, obj)
            summary.parts.append(piece)
    summary.parts.sort(key=lambda p: (_PRINT_ORDER[p.kind], p.number))
    w.extend(notes.about_turned(turned))
    w.extend(notes.about_supports(summary.parts))
    row_width = bed_width - 2 * BED_MARGIN_MM if bed_width else DEFAULT_ROW_WIDTH_MM
    summary.project = project3mf.write_separate(project, f"{obj.name} (split)",
                                                [p.part for p in summary.parts],
                                                gap=PART_GAP_MM, row_width=row_width,
                                                orca_version=orca_version)
    return summary
