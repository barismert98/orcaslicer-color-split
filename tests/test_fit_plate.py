import importlib.util
import zipfile
from pathlib import Path

import pytest

from color_split import dowels

TOOL = Path(__file__).resolve().parent.parent / "tools" / "make_fit_plate.py"
if not TOOL.is_file():  # a copy of the project without the test-print tools
    pytest.skip("tools/make_fit_plate.py is not in this copy", allow_module_level=True)

spec = importlib.util.spec_from_file_location("make_fit_plate", TOOL)
make_fit_plate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_fit_plate)

BORE_LEVEL_MM = 2.0  # below the widened mouth, above the hole's floor


def bore_areas(bar, level):
    """Hole cross-sections of ``bar`` at height ``level``, in the order Snug, Normal, Loose."""
    length, width, _ = make_fit_plate.BAR_MM
    holes = (make_fit_plate.manifold3d.Manifold.cube((length, width / 2, 0.2)).translate((0, width / 4, level))
             - bar).decompose()
    return [h.volume() / 0.2 for h in sorted(holes, key=lambda h: h.bounding_box()[0])]


def test_each_bar_has_a_hole_per_fit_and_looser_holes_are_wider():
    up, bed = make_fit_plate.bars()
    height = make_fit_plate.BAR_MM[2]
    for areas in (bore_areas(up, height - BORE_LEVEL_MM), bore_areas(bed, BORE_LEVEL_MM)):
        assert len(areas) == len(make_fit_plate.FIT_ORDER)
        assert areas[0] < areas[1] < areas[2]
        normal_radius = dowels.DOWEL_DIAMETER_MM / 2 + dowels.FITS_MM["normal"]
        assert areas[1] == pytest.approx(3.14159 * normal_radius ** 2, rel=0.02)


def test_the_bed_bar_has_its_holes_on_the_bed_and_the_up_bar_on_top():
    up, bed = make_fit_plate.bars()
    height = make_fit_plate.BAR_MM[2]
    assert len(bore_areas(bed, 0.3)) == 3 and len(bore_areas(bed, height - 0.5)) == 0
    assert len(bore_areas(up, height - 0.5)) == 3 and len(bore_areas(up, 0.3)) == 0


def test_the_plate_holds_two_bars_and_a_dowel_for_every_hole(tmp_path):
    plate = make_fit_plate.write(tmp_path / "fit.3mf")
    with zipfile.ZipFile(plate) as archive:
        model = archive.read("3D/3dmodel.model").decode("utf-8")
    assert model.count("<object ") == 3
    dowel_count = len(make_fit_plate.FIT_ORDER) + make_fit_plate.SPARE_DOWELS
    pins = dowels.pins([make_fit_plate.HOLE_DEPTH_MM] * dowel_count)
    assert len(pins.decompose()) == 2 * len(make_fit_plate.FIT_ORDER)
