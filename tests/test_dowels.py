import manifold3d
import numpy as np
import pytest

from color_split import dowels


def block_and_tower(side=6.0, height=8.0):
    """A 20x20x10 base and a side x side x height color piece standing on its top."""
    base = manifold3d.Manifold.cube((20, 20, 10))
    corner = (20 - side) / 2
    piece = manifold3d.Manifold.cube((side, side, height)).translate((corner, corner, 10.02))
    return base, piece


def test_a_wide_piece_gets_a_dowel_in_the_middle_of_its_contact():
    base, piece = block_and_tower(side=6.0)
    [dowel] = dowels.find(piece, base)
    assert dowel.point[:2] == pytest.approx([10, 10], abs=0.8)
    assert dowel.axis == pytest.approx([0, 0, -1], abs=1e-6)  # from the piece into the base


def test_a_large_contact_gets_two_dowels_so_the_piece_cannot_turn():
    base, piece = block_and_tower(side=16.0, height=8.0)
    found = dowels.find(piece, base)
    assert len(found) == 2
    assert np.linalg.norm(found[0].point - found[1].point) >= dowels.MIN_SPACING_MM


def test_a_piece_too_narrow_or_too_thin_gets_none():
    base, narrow = block_and_tower(side=4.0)
    assert dowels.find(narrow, base) == []
    base, thin = block_and_tower(side=12.0, height=2.0)
    assert dowels.find(thin, base) == []


def test_drilling_leaves_holes_the_dowel_fits_with_clearance():
    base, piece = block_and_tower(side=6.0)
    found = dowels.find(piece, base)
    new_base, new_piece = dowels.drill(base, piece, found)
    hole_radius = dowels.DOWEL_DIAMETER_MM / 2 + dowels.CLEARANCE_MM
    hole_depth = found[0].depth + dowels.RELIEF_MM
    lead, wide = dowels.LEAD_IN_MM, hole_radius + dowels.LEAD_IN_MM
    mouth = (np.pi * lead / 3 * (wide ** 2 + wide * hole_radius + hole_radius ** 2)
             - np.pi * hole_radius ** 2 * lead)  # what the widened mouth adds to the bore
    hole = np.pi * hole_radius ** 2 * hole_depth + mouth
    assert base.volume() - new_base.volume() == pytest.approx(hole, rel=0.03)
    assert piece.volume() - new_piece.volume() == pytest.approx(hole, rel=0.03)
    assert found[0].depth == max(dowels.DEPTHS_MM)


def section_area(solid, z: float) -> float:
    return float(solid.slice(z).area())


def test_hole_mouths_are_widened_so_a_squashed_first_layer_does_not_block_the_dowel():
    base, piece = block_and_tower(side=6.0)
    new_base, _ = dowels.drill(base, piece, dowels.find(piece, base))
    radius = dowels.DOWEL_DIAMETER_MM / 2 + dowels.CLEARANCE_MM
    at_mouth = 400 - section_area(new_base, 10 - 0.01)
    below_mouth = 400 - section_area(new_base, 10 - dowels.LEAD_IN_MM - 0.05)
    assert at_mouth == pytest.approx(np.pi * (radius + dowels.LEAD_IN_MM) ** 2, rel=0.04)
    assert below_mouth == pytest.approx(np.pi * radius ** 2, rel=0.03)


def test_a_looser_fit_drills_wider_holes():
    base, piece = block_and_tower(side=6.0)
    found = dowels.find(piece, base)
    snug, _ = dowels.drill(base, piece, found, dowels.FITS_MM["snug"])
    loose, _ = dowels.drill(base, piece, found, dowels.FITS_MM["loose"])
    assert loose.volume() < snug.volume()
    assert dowels.FITS_MM["snug"] < dowels.FITS_MM["normal"] < dowels.FITS_MM["loose"]
    assert dowels.CLEARANCE_MM == dowels.FITS_MM["normal"]


def test_a_dowel_lies_on_a_flat_so_it_prints_strong_and_does_not_tip_over():
    """Upright, a 3 mm pin stands on a spot and snaps between layers; lying down, its layers
    run along it. A flat below gives it a bed face, the one above leaves air a way out."""
    pin = dowels.pins([4.0])
    lo, hi = np.array(pin.bounding_box()[:3]), np.array(pin.bounding_box()[3:])
    across = dowels.DOWEL_DIAMETER_MM
    assert lo[2] == pytest.approx(0, abs=1e-6)
    assert hi - lo == pytest.approx([across, 8.0, across - 2 * dowels.FLAT_MM], abs=0.01)
    flat_width = 2 * np.sqrt((across / 2) ** 2 - (across / 2 - dowels.FLAT_MM) ** 2)
    assert section_area(pin, 0.01) > 0.8 * flat_width * 8.0  # it rests on a strip, not a line
    assert len(dowels.pins([4.0, 3.0, 2.5]).decompose()) == 3


def test_join_drills_every_color_piece_and_counts_the_dowels():
    base, piece = block_and_tower(side=6.0)
    _, narrow = block_and_tower(side=4.0)
    narrow = narrow.translate((-7, -7, 0))  # a second piece, too narrow for a dowel
    joined = dowels.join(base, {2: piece + narrow})
    assert joined.count == 1
    assert joined.base.volume() < base.volume()
    assert len(joined.inlays[2].decompose()) == 2
    assert len(joined.pins.decompose()) == 1


def test_a_piece_whose_face_touches_the_base_exactly_is_found():
    """The cut can leave the piece's face on the base's own surface, with no gap."""
    base, piece = block_and_tower(side=6.0)
    piece = piece.translate((0, 0, -0.02))
    assert len(dowels.find(piece, base)) == 1


def test_a_thin_base_gets_a_shallower_hole():
    """A 5 mm plate cannot take a 4 mm hole with its wall, but a 3 mm one."""
    base = manifold3d.Manifold.cube((20, 20, 5))
    piece = manifold3d.Manifold.cube((8, 8, 8)).translate((6, 6, 5.02))
    [dowel] = dowels.find(piece, base)
    assert dowel.depth == 3.0


@pytest.mark.parametrize("joined_by", [dowels.join, dowels.unjoined])
def test_leftover_shells_too_small_to_print_take_no_number(joined_by):
    base = manifold3d.Manifold.cube([40, 40, 10])
    shell = manifold3d.Manifold.cube([0.01, 0.01, 0.01]).translate([5, 5, 30])
    tower = manifold3d.Manifold.cube([20, 20, 20]).translate([10, 10, 10])
    joined = joined_by(base, {2: manifold3d.Manifold.compose([shell, tower])})
    assert len(joined.joints) == 1
