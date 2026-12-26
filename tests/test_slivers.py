"""Paint too narrow to print does not stay behind on a part."""
import numpy as np

from color_split import paint, slivers

RED, BLUE, OWN = 2, 3, 1
RED_CODE, BLUE_CODE = "8", "0C"


def strip(width, length=10.0):
    V = np.array([[0, 0, 0], [length, 0, 0], [length, width, 0], [0, width, 0]], dtype=float)
    return V, np.array([[0, 1, 2], [0, 2, 3]])


def test_a_hair_thin_strip_is_unpainted():
    V, F = strip(0.05)
    assert slivers.removed(V, F, [RED_CODE] * 2, OWN) is None


def test_a_stripe_that_prints_stays_as_painted():
    V, F = strip(0.45)
    assert slivers.removed(V, F, [RED_CODE] * 2, OWN) == [RED_CODE] * 2


def test_a_speck_as_small_as_a_stray_brush_click_is_unpainted():
    V, F = strip(0.4, length=0.7)
    assert slivers.removed(V, F, [RED_CODE] * 2, OWN) is None


def test_a_thin_strip_goes_while_a_stripe_elsewhere_stays():
    thin, F = strip(0.05)
    wide, _ = strip(2.0)
    V, F = np.vstack([thin, wide + [0, 50, 0]]), np.vstack([F, F + 4])
    assert slivers.removed(V, F, [RED_CODE] * 4, OWN) == [None, None, RED_CODE, RED_CODE]


def test_paint_in_the_part_s_own_filament_is_no_paint():
    V, F = strip(2.0)
    assert slivers.removed(V, F, ["4", None], OWN) is None


def test_only_the_named_filament_leaves_a_mixed_triangle():
    # a triangle split in four: unpainted, red, blue, high filament 20 (escaped nibble)
    children = [[0x0], [0x8], [0xC, 0x0], [0xC, 0xF, 0x2]]
    stream = [3] + [n for child in reversed(children) for n in child]
    code = "".join(format(n, "X") for n in reversed(stream))
    corners = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float)
    assert paint.leaf_triangles(corners, code)[1].tolist() == [0, RED, BLUE, 20]
    left = slivers.without(code, RED)
    assert paint.leaf_triangles(corners, left)[1].tolist() == [0, 0, BLUE, 20]
    assert slivers.without(slivers.without(left, BLUE), 20) is None
