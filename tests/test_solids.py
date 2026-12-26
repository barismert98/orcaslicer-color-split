import manifold3d
import numpy as np
import pytest

from color_split import solids
from color_split.solids import to_mesh


def _box_mesh(size=10.0):
    mesh = manifold3d.Manifold.cube([size] * 3).to_mesh()
    return np.asarray(mesh.vert_properties, dtype=float)[:, :3], np.asarray(mesh.tri_verts, dtype=np.int64)


_FLAT_CRUMB = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
_CRUMB_FACES = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 1], [1, 3, 2]])


def test_a_shell_that_encloses_nothing_does_not_stop_the_model():
    """Unions in modeling programs leave such crumbs: four triangles lying in one plane."""
    V, F = _box_mesh()
    solid = solids.object_manifold(np.vstack([V, _FLAT_CRUMB + 3]), np.vstack([F, _CRUMB_FACES + len(V)]))
    assert solid.volume() == pytest.approx(1000)


def test_a_model_that_encloses_nothing_is_still_refused():
    with pytest.raises(solids.NotManifoldError):
        solids.object_manifold(_FLAT_CRUMB, _CRUMB_FACES)
    with pytest.raises(solids.NotManifoldError):
        solids.object_manifold(np.vstack([_FLAT_CRUMB, _FLAT_CRUMB + 3]),
                               np.vstack([_CRUMB_FACES, _CRUMB_FACES + 4]))


def test_a_loose_painted_piece_left_on_the_base_joins_its_color():
    stem = manifold3d.Manifold.cylinder(10, 6, 6, 32)
    cap = manifold3d.Manifold.cylinder(4, 12, 12, 48).translate((0, 0, 10))
    obj = (stem + cap).refine_to_length(1.0)
    V, F = to_mesh(obj)
    states = np.where(V[F].mean(axis=1)[:, 2] > 9.99, 2, 0)
    rim = cap - manifold3d.Manifold.cylinder(20, 10, 10, 48).translate((0, 0, 5))
    inlays = {2: cap - rim}
    base = solids._loose_pieces_to_their_color(obj, stem + rim, V, F, states, inlays)
    assert len(base.decompose()) == 1 and base.volume() == pytest.approx(stem.volume(), rel=1e-3)
    assert inlays[2].volume() == pytest.approx(cap.volume(), rel=1e-3)


def test_a_loose_unpainted_piece_stays_on_the_base():
    blocks = [manifold3d.Manifold.cube((10, 10, size)).translate((20 * i, 0, 0))
              for i, size in enumerate((10, 5))]
    obj = manifold3d.Manifold.cube((30, 10, 5)) + blocks[0]
    V, F = to_mesh(obj)
    middle = obj - blocks[0] - blocks[1]
    inlays = {2: middle}
    states = np.zeros(len(F), dtype=int)
    base = solids._loose_pieces_to_their_color(obj, obj - middle, V, F, states, inlays)
    assert len(base.decompose()) == 2 and inlays[2] is middle
