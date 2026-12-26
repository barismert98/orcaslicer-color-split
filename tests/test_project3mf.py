# SPDX-License-Identifier: GPL-3.0-or-later
"""The files OrcaSlicer opens: plates, their names, and where the parts stand on them."""
import json
import re
import zipfile

import numpy as np
import pytest

from color_split import project3mf
from color_split.groups import grouped
from color_split.layout import Rect
from color_split.project3mf import Part, PlateSheet

TETRA = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=float) + [5, 7, 3]
FACES = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])


def _part(name, extruder=1):
    return Part(name, TETRA, FACES, extruder)


def _read(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


@pytest.fixture
def plates(tmp_path):
    sheets = [PlateSheet("Filament 1", [(_part("body"), Rect(100, 100, 110, 110)),
                                        (_part("dowel"), Rect(120, 100, 130, 110))]),
              PlateSheet("Filament 2 – PLA <Red>", [(_part("nose", 2), Rect(50, 60, 60, 70))]),
              PlateSheet("Filament 3", [(_part("eye", 3), Rect(0, 0, 10, 10))])]
    settings = {"printable_area": ["0x0"], "wipe_tower_x": ["15"], "wipe_tower_y": ["220"]}
    return _read(project3mf.write_plates(tmp_path / "p.3mf", "toy", sheets, (200.0, 100.0),
                                         settings, "2.5.3"))


def test_one_plate_per_sheet_holding_its_own_objects(plates):
    config = plates["Metadata/model_settings.config"]
    found = re.findall(r"<plate>(.*?)</plate>", config)
    assert [re.findall(r'"plater_id" value="(\d+)"', p) for p in found] == [["1"], ["2"], ["3"]]
    assert [p.count("<model_instance>") for p in found] == [2, 1, 1]
    assert 'value="Filament 2 – PLA &lt;Red&gt;"' in found[1]
    ids = re.findall(r'"object_id" value="(\d+)"', "".join(found))
    assert sorted(ids) == sorted(re.findall(r'<object id="(\d+)">', config))


def test_parts_stand_on_their_plate_of_the_grid(plates):
    moves = re.findall(r'<item [^>]*transform="1 0 0 0 1 0 0 0 1 ([^"]+)"', plates["3D/3dmodel.model"])
    moves = [tuple(float(v) for v in move.split()) for move in moves]
    # two columns: the second plate is 1.2 beds to the right, the third 1.2 beds down
    assert np.allclose([m[:2] for m in moves],
                       [(105, 105), (125, 105), (240 + 55, 65), (5, -120 + 5)])


def test_settings_travel_with_a_tower_spot_for_each_plate(plates):
    settings = json.loads(plates["Metadata/project_settings.config"])
    assert settings["wipe_tower_x"] == ["15"] * 3 and settings["wipe_tower_y"] == ["220"] * 3


def test_spots_are_baked_into_the_meshes(tmp_path):
    files = _read(project3mf.write_spots(tmp_path / "s.3mf", "toy", grouped([_part("a"), _part("b", 2)]),
                                         [Rect(20, 30, 30, 40), Rect(60, 70, 70, 80)]))
    points = np.array([[float(v) for v in p] for p in re.findall(
        r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', files["3D/Objects/object_1.model"])])
    assert points[:4].min(axis=0) == pytest.approx([20, 30, 0])
    assert points[4:].min(axis=0) == pytest.approx([60, 70, 0])
    assert "Metadata/project_settings.config" not in files


def test_only_the_object_that_needs_supports_gets_them(tmp_path):
    cap = _part("cap", 2)
    cap.supports = True
    sheets = [PlateSheet("Filament 1", [(_part("body"), Rect(100, 100, 110, 110)),
                                        (cap, Rect(120, 100, 130, 110))])]
    config = _read(project3mf.write_plates(tmp_path / "p.3mf", "toy", sheets, (200.0, 100.0),
                                           {}, "2.5.3"))["Metadata/model_settings.config"]
    supported = {re.search(r'key="name" value="([^"]*)"', block).group(1): "enable_support" in block
                 for block in re.findall(r"<object .*?</object>", config, re.S)}
    assert supported == {"body": False, "cap": True}
