# SPDX-License-Identifier: GPL-3.0-or-later
"""What the tab, the notes and the assembly guide say about a split."""
import json
import re
from types import SimpleNamespace

import numpy as np
import pytest

from color_split import guide, messages, notes, view
from color_split.layout import Plate, Rect
from color_split.pieces import BASE, COLOUR, DOWEL, Piece
from color_split.project3mf import Part

FILAMENTS = (["Green PLA", "White PLA"], ["#1A7F37", "#FFFFFF"])
CUBE_V = np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], float)
CUBE_F = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                   [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])


def piece(kind, number, filament, supports=False, codes=None, dowels=()):
    V = CUBE_V * [10, 20, 5]
    part = Part(f"cat {kind} {number}", V, CUBE_F, filament, codes, supports)
    return Piece(kind, number, part, V, np.zeros(3), 1000.0, list(dowels))


def test_a_piece_row_says_what_prints_and_what_holds_it():
    row, = messages.piece_rows([piece(COLOUR, 2, 2, supports=True, dowels=[6.04])], FILAMENTS)
    assert (row["preset"], row["color"]) == ("White PLA", "#FFFFFF")
    assert row["size"] == [10.0, 20.0, 5.0]
    assert row["dowels"] == [6.0]
    assert row["supports"] and not row["painted"]


def test_a_plate_row_says_its_name_its_pieces_and_whether_it_changes_filament():
    spot = Rect(0, 0, 10, 20)
    parts = [piece(BASE, 0, 1), piece(COLOUR, 1, 2), piece(COLOUR, 2, 2), piece(COLOUR, 3, 2)]
    plates = [Plate(1, [(0, spot)]), Plate(2, [(1, spot), (3, spot)]), Plate(2, [(2, spot)], swaps=True)]
    rows = messages.plate_rows(parts, plates, FILAMENTS)
    assert [row["name"] for row in rows] == ["Filament 1", "Filament 2 (1 of 2)", "Filament 2 (2 of 2)"]
    assert [row["swaps"] for row in rows] == [False, False, True]
    assert [row["pieces"] for row in rows] == [[0], [1, 3], [2]]


def test_a_filament_the_project_does_not_have_is_shown_without_a_name():
    assert messages.swatch(3, FILAMENTS) == {"filament": 3, "preset": None, "color": None}


def test_paint_left_is_the_share_of_each_color_still_on_the_parts(monkeypatch):
    monkeypatch.setattr(view, "paint_areas", lambda parts: {2: 25.0})
    left = messages.paint_left([], {2: 10.0, 3: 10.0, 4: 0.0}, surface=1000.0)
    assert left == {2: 0.25, 3: 0.0, 4: 0.0}


@pytest.mark.parametrize("supported, said", [
    ([], None),
    ([4], "supports are turned on for #4: part of it starts in mid-air"),
    ([4, 6], "supports are turned on for #4 and #6: part of each starts in mid-air")])
def test_the_supports_note_names_the_parts(supported, said):
    parts = [piece(BASE, 0, 1), *(piece(COLOUR, n, 2, supports=n in supported) for n in range(1, 7))]
    assert notes.about_supports(parts) == ([said] if said else [])


def test_notes_count_in_words_a_reader_expects():
    assert notes.about_dowels(1)[0].startswith("1 dowel, ")
    assert " holds the color parts" in notes.about_dowels(1)[0]
    assert " hold the color parts" in notes.about_dowels(3)[0]
    assert notes.about_dowels(0) == notes.about_turned(0) == notes.about_paint(0) == []
    assert notes.listed(["a", "b", "c"]) == "a, b and c"


def empty_result(**changed):
    findings = SimpleNamespace(islands=[], surface={}, unsafe={}, notes=[], snapped=0)
    return SimpleNamespace(**{"findings": findings, "held_balls": 0, "inlays": [], "balls": 0,
                              "surface_parts": 0, "recess_fills": 0, "split_joints": 0,
                              "returned": 0, "crumbs": 0, **changed})


def test_a_split_that_took_nothing_off_says_why():
    said, = notes.about_split(empty_result(), "keep", 1.0)
    assert said.startswith("nothing to split off")


def test_paint_that_stays_is_told_beside_its_own_color():
    result = empty_result()
    result.findings.surface, result.findings.unsafe = {2: 1}, {3: 2}
    said = notes.about_split(result, "keep", 1.0)
    assert said[0].startswith("color 2: ") and said[1].startswith("color 3: ")


def test_the_guide_is_one_file_that_holds_the_model_whatever_it_is_called(tmp_path):
    name = 'cat </script><b> "ü"'
    parts = [piece(BASE, 0, 1), piece(COLOUR, 1, 2), piece(DOWEL, 1, 1)]
    scene = view.of_pieces(parts)
    guide.write(tmp_path / "guide.html", name, scene, messages.piece_rows(parts, FILAMENTS), [])

    page = (tmp_path / "guide.html").read_text(encoding="utf-8")
    assert "__DATA__" not in page and "__VIEWER__" not in page
    assert "</script><b>" not in page
    assert not re.search(r"(?:src|href)=[\"']https?:", page), "opens without a connection"
    data = next(line for line in page.splitlines() if json.dumps(name)[1:5] in line and "\\u003c" in line)
    held, _ = json.JSONDecoder().raw_decode(data[data.index('{"name"'):])
    assert held["name"] == name
    assert len(held["pieces"]) == len(parts)
