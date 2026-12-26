"""From finished parts to a plate: a project with a plate per filament, or the open plate."""
import json
import re
import zipfile

import numpy as np
import pytest

from color_split import groups, landing, layout, pipeline, project3mf, threemf
from color_split.project3mf import Part
from tests.test_pipeline import tower_3mf

SETTINGS = {"printable_area": ["0x0", "200x0", "200x200", "0x200"], "printer_model": "Test"}
CUBE = np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], dtype=float)
CUBE_FACES = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                       [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])


@pytest.fixture(scope="module")
def split(tmp_path_factory):
    folder = tmp_path_factory.mktemp("landing")
    return pipeline.run(tower_3mf(folder), 0, folder / "out")


def test_the_project_has_one_plate_per_filament_with_the_dowels_beside_the_base(split, tmp_path):
    plates = landing.as_project(tmp_path / "p.3mf", "tower", split.parts, SETTINGS)
    names = [[split.parts[i].kind for i, _ in plate.spots] for plate in plates]
    assert [plate.filament for plate in plates] == [1, 2]
    assert names == [["base", "dowel"], ["color"]]


def test_the_project_opens_on_the_users_own_settings(split, tmp_path):
    landing.as_project(tmp_path / "p.3mf", "tower", split.parts, SETTINGS)
    assert landing.project_settings(tmp_path / "p.3mf") == SETTINGS


def test_an_export_without_settings_gives_none(tmp_path):
    with zipfile.ZipFile(tmp_path / "bare.3mf", "w") as archive:
        archive.writestr("3D/3dmodel.model", "")
    assert landing.project_settings(tmp_path / "bare.3mf") == {}


def test_plates_say_how_many_there_are_when_a_filament_needs_more_than_one():
    plates = [layout.Plate(1, [], False), layout.Plate(2, [], False), layout.Plate(2, [], False)]
    assert [landing.plate_name(i, plates) for i in range(3)] == [
        "Filament 1", "Filament 2 (1 of 2)", "Filament 2 (2 of 2)"]


def boxes(path):
    for index, _ in threemf.list_objects(path):
        V = threemf.read_object(path, index).V
        yield layout.Rect(*V[:, :2].min(axis=0), *V[:, :2].max(axis=0))


def test_parts_for_the_open_plate_stay_clear_of_what_stands_there(split, tmp_path):
    bed = layout.bed_from_settings(SETTINGS)
    standing = [layout.Rect(80, 80, 120, 120)]
    path = tmp_path / "around.3mf"
    assert landing.on_open_plate(path, "tower", split.parts, standing, bed)
    assert not any(box.overlaps(standing[0]) for box in boxes(path))


def cube(name, side, filament):
    return Part(name, CUBE * side, CUBE_FACES, filament)


def bundles(parts):
    return [[part.name for part in group.parts] for group in groups.grouped(parts)]


def test_no_object_is_small_enough_to_pass_for_inches():
    # 2 mm³ dots: one filament has a large part to join, the other needs the base
    parts = [cube("base", 20, 1), cube("nose", 6, 2), cube("dot", 1.26, 2), cube("eye", 1.26, 3)]
    assert bundles(parts) == [["base", "eye"], ["nose", "dot"]]


def test_small_parts_on_one_filament_stand_together_when_that_is_enough():
    parts = [cube("base", 20, 1), *(cube(f"tooth {n}", 1.7, 2) for n in range(3))]
    assert bundles(parts) == [["base"], ["tooth 0", "tooth 1", "tooth 2"]]


def test_parts_sharing_an_object_keep_their_filament_and_their_distance(tmp_path):
    made = groups.grouped([cube("base", 20, 1), cube("eye", 1.26, 3)])
    assert not made[0].spots[0].grown(layout.GAP_MM / 2).overlaps(made[0].spots[1])
    path = project3mf.write_spots(tmp_path / "g.3mf", "g", made, [layout.Rect(50, 60, 70, 86)])
    config = zipfile.ZipFile(path).read("Metadata/model_settings.config").decode()
    assert re.findall(r'<part.*?key="extruder" value="(\d)"', config, re.S) == ["1", "3"]
    (box,) = boxes(path)
    assert (box.x0, box.y0) == pytest.approx((50, 60), abs=1e-3)


def test_nothing_is_written_for_a_full_plate(split, tmp_path):
    bed = layout.bed_from_settings(SETTINGS)
    path = tmp_path / "full.3mf"
    assert not landing.on_open_plate(path, "tower", split.parts, [bed.area], bed)
    assert not path.exists()


def test_a_file_the_user_may_have_saved_into_is_never_written_again(tmp_path):
    path = landing.file_beside(tmp_path / "cat_split.3mf", "plates")
    assert path == tmp_path / "cat_plates.3mf"
    assert landing.unused(path) == path
    path.touch()
    (tmp_path / "cat_plates_2.3mf").touch()
    assert landing.unused(path) == tmp_path / "cat_plates_3.3mf"
