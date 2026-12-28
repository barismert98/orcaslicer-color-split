import importlib.util
import math
import sys
import zipfile
from pathlib import Path

import manifold3d
import pytest

from color_split import dowels, fit_test

TOOL = Path(__file__).resolve().parent.parent / "tools" / "make_fit_plate.py"

BORE_LEVEL_MM = 2.0  # below the widened mouth, above the hole's floor
SLAB_MM = 0.2        # thickness of the slices the cross-sections are measured in
HOLE_BAND_MM = (3.0, 9.0)     # across the bar: the holes with their mouths, no notch or letter
LETTER_BAND_MM = (9.0, 15.5)  # across the bar: the letters, no hole


def cut_out(bar, band, level):
    """What is missing from a slice of ``bar`` at height ``level``, piece by piece along x."""
    near, far = band
    slab = manifold3d.Manifold.cube((fit_test.BAR_MM[0], far - near, SLAB_MM)).translate((0, near, level))
    return sorted((slab - bar).decompose(), key=lambda piece: piece.bounding_box()[0])


def bore_areas(bar, level):
    """Hole cross-sections of ``bar`` at height ``level``, in the order Snug, Normal, Loose."""
    return [hole.volume() / SLAB_MM for hole in cut_out(bar, HOLE_BAND_MM, level)]


def test_each_bar_has_a_hole_per_fit_and_looser_holes_are_wider():
    up, bed = fit_test.bars()
    height = fit_test.BAR_MM[2]
    for areas in (bore_areas(up, height - BORE_LEVEL_MM), bore_areas(bed, BORE_LEVEL_MM)):
        assert len(areas) == len(fit_test.FIT_ORDER)
        for area, fit in zip(areas, fit_test.FIT_ORDER, strict=True):
            radius = dowels.DOWEL_DIAMETER_MM / 2 + dowels.FITS_MM[fit]
            assert area == pytest.approx(math.pi * radius ** 2, rel=0.02)
        assert areas[0] < areas[1] < areas[2]


def test_the_bed_bar_has_its_holes_on_the_bed_and_the_up_bar_on_top():
    up, bed = fit_test.bars()
    height = fit_test.BAR_MM[2]
    assert len(bore_areas(bed, 0.3)) == 3 and len(bore_areas(bed, height - 0.5)) == 0
    assert len(bore_areas(up, height - 0.5)) == 3 and len(bore_areas(up, 0.3)) == 0


def test_each_bar_is_one_closed_piece_of_the_planned_size():
    for bar in fit_test.bars():
        assert bar.status() == manifold3d.Error.NoError
        assert len(bar.decompose()) == 1
        assert bar.bounding_box() == pytest.approx((0, 0, 0, *fit_test.BAR_MM))


def test_every_hole_has_its_letter_cut_into_the_top():
    height = fit_test.BAR_MM[2]
    for bar in fit_test.bars():
        letters = cut_out(bar, LETTER_BAND_MM, height - fit_test.LETTER_DEPTH_MM / 2)
        assert len(letters) == len(fit_test.FIT_ORDER)
        for index, (letter, fit) in enumerate(zip(letters, fit_test.FIT_ORDER, strict=True)):
            left, near, _, right, _, _ = letter.bounding_box()
            assert (left + right) / 2 == pytest.approx(fit_test.hole_x(index), abs=0.05)
            assert near >= fit_test.LETTER_Y_MM - 1e-6
            pixels = "".join(fit_test.LETTERS[fit]).count("#")
            assert letter.volume() / SLAB_MM == pytest.approx(pixels * fit_test.PIXEL_MM ** 2, rel=0.06)
        below = height - fit_test.LETTER_DEPTH_MM - 2 * SLAB_MM
        assert cut_out(bar, LETTER_BAND_MM, below) == []


def test_the_letters_read_from_above_and_not_mirrored():
    """An L has its foot toward the notches and its stem on the left."""
    up, _ = fit_test.bars()
    x = fit_test.hole_x(fit_test.FIT_ORDER.index("loose"))
    top = fit_test.LETTER_Y_MM + 6.5 * fit_test.PIXEL_MM
    foot = fit_test.LETTER_Y_MM + 0.5 * fit_test.PIXEL_MM
    side = 2 * fit_test.PIXEL_MM

    def is_cut(at_x, at_y):
        probe = manifold3d.Manifold.cube((0.1, 0.1, 0.1), True).translate((at_x, at_y, fit_test.BAR_MM[2] - 0.2))
        return (up ^ probe).is_empty()
    assert is_cut(x - side, top) and is_cut(x - side, foot) and is_cut(x + side, foot)
    assert not is_cut(x + side, top)


def test_the_notches_count_one_two_three():
    for bar in fit_test.bars():
        notches = cut_out(bar, (0.0, fit_test.NOTCH_MM[1] / 2), fit_test.BAR_MM[2] / 2)
        centers = [(n.bounding_box()[0] + n.bounding_box()[3]) / 2 for n in notches]
        half_pitch = fit_test.HOLE_PITCH_MM / 2
        assert [sum(abs(center - fit_test.hole_x(index)) < half_pitch for center in centers)
                for index in range(len(fit_test.FIT_ORDER))] == [1, 2, 3]


def test_the_plate_holds_two_bars_and_a_dowel_for_every_hole(tmp_path):
    plate = fit_test.write(tmp_path / "new folder" / "fit.3mf")
    with zipfile.ZipFile(plate) as archive:
        model = archive.read("3D/3dmodel.model").decode("utf-8")
        assert not [name for name in archive.namelist() if "gcode" in name.lower()]
    assert model.count("<object ") == 3
    pins = fit_test.pins()
    assert len(pins.decompose()) == 2 * len(fit_test.FIT_ORDER)
    _, _, bottom, _, _, top = pins.bounding_box()
    assert bottom == pytest.approx(0) and top <= dowels.DOWEL_DIAMETER_MM  # they lie down


@pytest.mark.skipif(not TOOL.is_file(), reason="a copy of the project without the test-print tools")
def test_the_tool_writes_the_same_plate(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("make_fit_plate", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.DEFAULT_OUT == TOOL.parent.parent / "out" / "color-split-dowel-fit-test.3mf"
    wanted = tmp_path / "fit.3mf"
    monkeypatch.setattr(sys, "argv", ["make_fit_plate.py", "--out", str(wanted)])
    assert tool.main() == 0
    assert wanted.is_file()
