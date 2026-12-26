"""The 3D picture: every triangle in its own color, pieces that move off the base."""
import base64

import numpy as np
import pytest

from color_split import pieces, pipeline, view
from tests.test_pipeline import tower_3mf


@pytest.fixture(scope="module")
def parts(tmp_path_factory):
    folder = tmp_path_factory.mktemp("view")
    return pipeline.run(tower_3mf(folder), 0, folder / "out").parts


def corners(scene):
    raw = np.frombuffer(scene.corners, dtype="<u2").reshape(-1, 3)
    return raw / view.STEPS * scene.about["side"] + scene.about["origin"]


def test_the_painted_model_is_one_piece_with_a_run_per_color():
    leaves = np.arange(27, dtype=float).reshape(3, 3, 3)
    scene = view.of_painted("cube", leaves, np.array([0, 2, 0]), base=1)
    [piece] = scene.about["pieces"]
    assert piece["runs"] == [{"filament": 1, "first": 0, "count": 2},
                             {"filament": 2, "first": 2, "count": 1}]
    assert np.allclose(corners(scene)[6:], leaves[1], atol=1e-3)


def test_pieces_are_drawn_where_they_sit(parts):
    scene = view.of_pieces(parts)
    points = corners(scene)
    everything = np.vstack([p.assembled for p in parts])
    assert np.allclose(points.min(axis=0), everything.min(axis=0), atol=1e-3)
    assert np.allclose(points.max(axis=0), everything.max(axis=0), atol=1e-3)


def test_a_piece_moves_clear_of_the_base_and_its_dowel_half_as_far(parts):
    base, tower, dowel = view.of_pieces(parts).about["pieces"]
    assert base["away"] == [0, 0, 0]
    assert tower["away"][2] > np.ptp(parts[1].assembled[:, 2])
    assert dowel["away"] == pytest.approx([v / 2 for v in tower["away"]], abs=1e-3)


def test_the_chunks_join_to_the_coordinates(parts, monkeypatch):
    monkeypatch.setattr(view, "CHUNK_BYTES", 300)
    scene = view.of_pieces(parts)
    assert len(scene.chunks()) > 1
    assert base64.b64decode("".join(scene.chunks())) == scene.corners


def test_a_heavy_model_is_thinned_to_what_the_picture_can_turn(monkeypatch):
    monkeypatch.setattr(view, "MAX_TRIANGLES", 500)
    n = 40
    x, y = np.meshgrid(np.arange(n), np.arange(n))
    at = np.stack([x, y, np.zeros_like(x)], axis=-1).reshape(-1, 3).astype(float)
    leaves = np.concatenate([np.stack([at, at + [1, 0, 0], at + [0, 1, 0]], axis=1),
                             np.stack([at + [1, 0, 0], at + [1, 1, 0], at + [0, 1, 0]], axis=1)])
    scene = view.of_painted("sheet", leaves, np.zeros(len(leaves), dtype=int), base=1)
    assert 0 < scene.about["triangles"] <= 500
    assert np.allclose(np.ptp(corners(scene), axis=0), [n, n, 0], atol=0.1)
