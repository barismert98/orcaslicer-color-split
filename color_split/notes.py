# SPDX-License-Identifier: GPL-3.0-or-later
"""What the split tells its user, in the words of someone holding the model.

A note about one color starts with ``color N: `` so the tab can show it beside that color.
"""
from __future__ import annotations

from collections import Counter

from . import dowels, solids


def about_paint(islands: int) -> list[str]:
    return [f"cleaned up {counted(islands, 'speck')} of paint left by the brush"] if islands else []


def about_split(result, surface_mode: str, thickness: float) -> list[str]:
    """Notes on what was cut, what was not and why."""
    return [*_stays_painted(result), *result.findings.notes, *_was_cut(result, surface_mode, thickness),
            *_was_cleaned(result)]


def about_dowels(count: int) -> list[str]:
    if not count:
        return []
    return [f"{counted(count, 'dowel')}, {dowels.DOWEL_DIAMETER_MM:g} mm thick, "
            f"{'holds' if count == 1 else 'hold'} the color parts in place; the holes are already "
            "in both sides"]


def about_turned(count: int) -> list[str]:
    if not count:
        return []
    return [f"turned {counted(count, 'color part')} to lie flat on the bed"]


def about_supports(parts) -> list[str]:
    """Which parts get supports of their own, by the names they have in the list."""
    named = ["the base" if part.kind == "base" else f"#{part.number}"
             for part in parts if part.part.supports]
    if not named:
        return []
    return [f"supports are turned on for {listed(named)}: part of "
            f"{'it starts' if len(named) == 1 else 'each starts'} in mid-air"]


def listed(items: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def counted(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


def _stays_painted(result) -> list[str]:
    found, notes = result.findings, []
    for colour, n in sorted(Counter(colour for colour, _ in found.islands).items()):
        spots = "an unpainted spot inside the paint is" if n == 1 else \
            f"{n} unpainted spots inside the paint are"
        notes.append(f"color {colour}: {spots} printed in this color too")
    for colour, n in sorted(found.surface.items()):
        lies = "area lies flat" if n == 1 else "areas lie flat"
        notes.append(f"color {colour}: {n} painted {lies} on the surface with no edge to cut along, "
                     f"so {'it stays' if n == 1 else 'they stay'} painted on the base")
    for colour, n in sorted(found.unsafe.items()):
        notes.append(f"color {colour}: cutting {counted(n, 'painted area')} off would damage the "
                     f"model, so {'it stays' if n == 1 else 'they stay'} on the base")
    if result.held_balls:
        notes.append(f"{counted(result.held_balls, 'painted part')} sunk into the base cannot come "
                     "out, so the paint stays; Take buried parts out whole can free round ones by "
                     "cutting the base through them")
    if not result.inlays and not result.held_balls:
        notes.append("nothing to split off: no painted area ends at an edge the cut can follow")
    return notes


def _was_cut(result, surface_mode: str, thickness: float) -> list[str]:
    notes = []
    flush = result.surface_parts - result.recess_fills
    if flush:
        how = "raised above" if surface_mode == "raise" else "set into"
        notes.append(f"{counted(flush, 'flat painted area')} {how} the surface, {thickness:g} mm thick")
    if result.recess_fills:
        notes.append(f"filled {counted(result.recess_fills, 'painted recess', 'painted recesses')} "
                     "level with the surface")
    if result.balls:
        notes.append(f"took {counted(result.balls, 'round part')} out of the base whole")
    if result.split_joints:
        notes.append(f"cut the base in two through {counted(result.split_joints, 'buried part')}, so "
                     "the halves close around it")
    return notes


def _was_cleaned(result) -> list[str]:
    notes = []
    if result.findings.snapped:
        notes.append(f"moved the border of {counted(result.findings.snapped, 'thin paint strip')} to "
                     "the edge beside it")
    if result.returned:
        notes.append(f"left {counted(result.returned, 'unpainted piece')} beside a cut on the base")
    if result.crumbs:
        notes.append(f"removed {counted(result.crumbs, 'crumb')} smaller than "
                     f"{solids.MIN_PIECE_VOLUME} mm³")
    return notes
