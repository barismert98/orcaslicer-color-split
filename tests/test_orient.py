import manifold3d
import numpy as np
import pytest

from color_split import dowels, orient
from color_split.solids import to_mesh


def height(V) -> float:
    return float(V[:, 2].max() - V[:, 2].min())


def test_an_upright_slab_is_laid_on_its_big_face():
    V, F = to_mesh(manifold3d.Manifold.cube((20, 0.6, 10)))
    assert height(orient.lay_flat(V, F)) == pytest.approx(0.6, abs=1e-6)


def test_a_part_already_lying_well_is_left_as_it_is():
    V, F = to_mesh(manifold3d.Manifold.cube((10, 10, 3)))
    assert orient.lay_flat(V, F) is V


def test_the_face_that_met_the_base_goes_down():
    base = manifold3d.Manifold.cube((20, 20, 20))
    V, F = to_mesh(manifold3d.Manifold.cube((3, 10, 10)).translate((20.02, 5, 5)))  # on the +x wall
    flat = orient.lay_flat(V, F, base)
    on_wall = np.isclose(V[:, 0], 20.02)
    assert np.allclose(flat[on_wall, 2], flat[:, 2].min())
    assert height(flat) == pytest.approx(3, abs=1e-6)


def test_turning_keeps_the_shape():
    base = manifold3d.Manifold.cube((20, 20, 20))
    V, F = to_mesh(manifold3d.Manifold.cube((3, 10, 12)).translate((20.02, 5, 5)))
    flat = orient.lay_flat(V, F, base)
    edges = lambda P: np.sort(np.linalg.norm(P[F[:, 0]] - P[F[:, 1]], axis=1))
    assert edges(flat) == pytest.approx(edges(V))
    signed = lambda P: np.einsum("ij,ij->i", P[F[:, 0]], np.cross(P[F[:, 1]], P[F[:, 2]])).sum() / 6
    assert signed(flat) == pytest.approx(3 * 10 * 12)  # not mirrored: the faces still point out


def test_a_mushroom_stands_on_its_cap_not_its_stem():
    base = manifold3d.Manifold.cube((20, 20, 10))
    stem = manifold3d.Manifold.cube((4, 4, 4)).translate((8, 8, 10.02))
    cap = manifold3d.Manifold.cube((12, 12, 2)).translate((4, 4, 14.02))
    V, F = to_mesh(stem + cap)
    flat = orient.lay_flat(V, F, base)
    cap_top = np.isclose(V[:, 2], 16.02)
    assert np.allclose(flat[cap_top, 2], flat[:, 2].min())  # no overhang under the cap


def test_a_ball_has_nothing_to_stand_on_and_stays():
    V, F = to_mesh(manifold3d.Manifold.sphere(20, 48))
    assert orient.lay_flat(V, F) is V


def test_dowel_holes_do_not_flip_a_piece_off_its_contact_face():
    base = manifold3d.Manifold.cube((20, 20, 10))
    piece = manifold3d.Manifold.cube((16, 16, 8)).translate((2, 2, 10.02))
    found = dowels.find(piece, base)
    assert len(found) == 2
    base, piece = dowels.drill(base, piece, found)
    V, F = to_mesh(piece)
    assert orient.lay_flat(V, F, base) is V


def cup_over_a_ball():
    """A cap whose underside is the hollow a ball left: it touches the bed at its rim only."""
    cap = manifold3d.Manifold.sphere(5, 48)
    return cap - manifold3d.Manifold.sphere(9, 48).translate((0, 0, -9))


def on_two_posts(gap: float):
    """A bar carried by one post at its end; ``gap`` is how far a second one stops above the bed."""
    bar = manifold3d.Manifold.cube((20, 4, 2)).translate((0, 0, 8))
    first = manifold3d.Manifold.cube((4, 4, 8.5))
    second = manifold3d.Manifold.cube((4, 4, 8.5 - gap)).translate((16, 0, gap))
    return bar + first + second


def test_a_part_that_stands_on_a_face_needs_no_supports():
    assert not orient.needs_supports(*to_mesh(manifold3d.Manifold.cube((10, 10, 4))))
    assert not orient.needs_supports(*to_mesh(on_two_posts(gap=0)))


def test_a_part_with_an_all_but_empty_first_layer_needs_supports():
    assert orient.needs_supports(*to_mesh(manifold3d.Manifold.sphere(5, 48)))
    assert orient.needs_supports(*to_mesh(cup_over_a_ball().rotate((15, 0, 0))))


def test_a_part_with_a_piece_starting_in_mid_air_needs_supports():
    assert orient.needs_supports(*to_mesh(on_two_posts(gap=3)))


def test_where_the_part_stands_in_the_model_does_not_matter():
    V, F = to_mesh(on_two_posts(gap=0))
    assert not orient.needs_supports(V + [100, -50, 37], F)
