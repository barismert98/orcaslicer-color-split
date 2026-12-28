# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the parts land: apart, on the bed, off its blocked corner, one plate per filament."""
import itertools

import numpy as np
import pytest

from color_split import layout
from color_split.layout import Bed, Rect

X1C = Bed(Rect(0, 0, 256, 256), blocked=(Rect(0, 0, 18, 28),), tower=Rect(160, 200, 230, 255))


def _apart(spots, gap=layout.GAP_MM):
    return all(not a.grown(gap - 0.01).overlaps(b) for a, b in itertools.combinations(spots, 2))


def test_bed_is_read_from_project_settings():
    bed = layout.bed_from_settings({
        "printable_area": ["0x0", "256x0", "256x256", "0x256"],
        "bed_exclude_area": ["0x0", "18x0", "18x28", "0x28"],
        "enable_prime_tower": "1", "wipe_tower_x": ["165"], "wipe_tower_y": ["220"],
        "prime_tower_width": "35"})
    assert bed.area == Rect(0, 0, 256, 256)
    assert bed.blocked == (Rect(0, 0, 18, 28),)
    assert bed.tower == Rect(160, 215, 205, 270)


@pytest.mark.parametrize("settings", [{}, {"printable_area": []}, {"printable_area": ["0x0"]},
                                      {"printable_area": ["what"], "wipe_tower_x": []}])
def test_missing_bed_settings_fall_back(settings):
    assert layout.bed_from_settings(settings).area == layout.DEFAULT_BED.area


def test_unset_exclude_area_blocks_nothing():
    bed = layout.bed_from_settings({"printable_area": ["0x0", "200x0", "200x200", "0x200"],
                                    "bed_exclude_area": ["0x0"]})
    assert bed.blocked == ()


def test_each_filament_gets_its_own_plate_the_base_first_then_by_number():
    plates = layout.by_filament([(80, 60), (20, 20), (20, 20), (15, 10), (10, 10)], [2, 4, 4, 3, 1], X1C)
    assert [p.filament for p in plates] == [2, 1, 3, 4]
    assert [sorted(i for i, _ in p.spots) for p in plates] == [[0], [4], [3], [1, 2]]
    for plate in plates:
        spots = [spot for _, spot in plate.spots]
        assert _apart(spots) and all(X1C.usable.holds(spot) for spot in spots)


def test_a_lone_part_stands_in_the_middle():
    (plate,) = layout.by_filament([(80, 60)], [1], X1C)
    assert plate.spots[0][1].middle == pytest.approx((128, 128))


def test_full_plate_spills_to_another_of_the_same_filament():
    plates = layout.by_filament([(200, 200), (150, 150), (30, 30)], [2, 2, 2], X1C)
    assert [p.filament for p in plates] == [2, 2]
    assert sorted(i for p in plates for i, _ in p.spots) == [0, 1, 2]


def test_part_larger_than_the_bed_still_gets_a_plate():
    plates = layout.by_filament([(400, 90), (30, 30)], [1, 1], X1C)
    assert sorted(i for p in plates for i, _ in p.spots) == [0, 1]


def test_painted_part_leaves_the_tower_its_room():
    plates = layout.by_filament([(120, 120), (40, 40), (30, 30)], [1, 1, 1], X1C, painted={0})
    assert plates[0].swaps
    assert not any(spot.overlaps(X1C.tower) for _, spot in plates[0].spots)


def test_only_the_plate_that_carries_the_paint_swaps():
    plates = layout.by_filament([(150, 150), (150, 150)], [2, 2], X1C, painted={1})
    assert [p.filament for p in plates] == [2, 2]
    assert {i: p.swaps for p in plates for i, _ in p.spots} == {0: False, 1: True}


def test_around_keeps_clear_of_the_model_and_stays_centered():
    standing = [Rect(100, 100, 156, 156)]
    sizes = [(56, 56), (30, 20), (18, 18), (6, 6)]
    spots = layout.around(sizes, standing, X1C)
    assert _apart([*spots, *standing])
    assert all(X1C.usable.holds(spot) and not spot.overlaps(X1C.blocked[0]) for spot in spots)
    assert np.allclose([(s.width, s.depth) for s in spots], sizes)
    group = Rect(min(s.x0 for s in spots), min(s.y0 for s in spots),
                 max(s.x1 for s in spots), max(s.y1 for s in spots))
    assert group.middle == pytest.approx(X1C.area.middle)  # OrcaSlicer centers the group


def test_around_says_when_there_is_no_room():
    assert layout.around([(200, 200), (90, 90)], [Rect(60, 60, 200, 200)], X1C) is None


def test_one_part_goes_to_the_middle_or_nowhere():
    """OrcaSlicer centers what it imports, so a single part has no other place."""
    (spot,) = layout.around([(20, 20)], [Rect(20, 20, 60, 60)], X1C)
    assert spot.middle == pytest.approx((128, 128))
    assert layout.around([(20, 20)], [Rect(100, 100, 150, 150)], X1C) is None


def test_rows_break_where_the_next_part_would_not_fit():
    spots = layout.rows([(60, 10), (60, 30), (60, 20)], gap=5, row_width=130)
    assert spots == [Rect(0, 45, 60, 55), Rect(65, 25, 125, 55), Rect(0, 0, 60, 20)]
    assert layout.rows([], gap=5, row_width=130) == []


def test_a_part_wider_than_the_row_still_gets_one_of_its_own():
    assert len(layout.rows([(200, 10), (20, 10)], gap=5, row_width=130)) == 2


def test_around_leaves_the_prime_tower_its_room():
    bed = Bed(Rect(0, 0, 180, 180), tower=Rect(35, 110, 75, 165))
    model = Rect(70, 70, 110, 110)
    spots = layout.around([(40, 40), (40, 40)], [model], bed)
    assert spots is not None
    assert not any(spot.overlaps(bed.tower) or spot.overlaps(model) for spot in spots)


def test_a_painted_part_that_only_fits_at_the_very_edge_still_leaves_the_tower_its_room():
    """Too wide for the bed less its margin, but the bed itself has a free place for it."""
    bed = Bed(Rect(0, 0, 180, 180), tower=Rect(60, 130, 120, 170))
    (plate,) = layout.by_filament([(170, 100)], [1], bed, painted={0})
    (_, spot), = plate.spots
    assert not spot.overlaps(bed.tower)
