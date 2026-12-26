"""The record of a split: every printed piece knows its number, its place and its way out."""
import numpy as np
import pytest

from color_split import pieces, pipeline
from color_split.stl import mesh_volume
from color_split.solids import to_mesh
from tests.test_pipeline import tower_3mf


@pytest.fixture(scope="module")
def split(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pieces")
    return pipeline.run(tower_3mf(folder), 0, folder / "out")


def middle(V):
    return (V.min(axis=0) + V.max(axis=0)) / 2


def test_the_record_lists_the_base_then_the_colour_pieces_then_their_dowels(split):
    assert [(p.kind, p.number) for p in split.parts] == [
        (pieces.BASE, 0), (pieces.COLOUR, 1), (pieces.DOWEL, 1)]


def test_a_tower_on_a_block_comes_off_upwards(split):
    _, tower, _ = split.parts
    assert np.allclose(tower.pull, [0, 0, 1], atol=1e-6)


def test_a_piece_turned_for_printing_still_knows_where_it_sits(split):
    base, tower, _ = split.parts
    assert tower.assembled[:, 2].min() == pytest.approx(base.assembled[:, 2].max(), abs=0.1)


def test_a_dowel_is_shown_in_its_hole_half_in_each_part(split):
    base, _, dowel = split.parts
    contact = base.assembled[:, 2].max()
    low, high = dowel.assembled[:, 2].min(), dowel.assembled[:, 2].max()
    assert (low + high) / 2 == pytest.approx(contact, abs=0.1)
    assert high - low == pytest.approx(dowel.dowel_lengths[0])


def test_the_dowel_keeps_its_size_when_it_is_moved_to_its_hole(split):
    dowel = split.parts[2]
    assert mesh_volume(dowel.assembled, dowel.part.F) == pytest.approx(dowel.volume)


def test_a_piece_without_a_joint_still_gets_a_number_of_its_own():
    V = np.array([[0.0, 0, 0], [2, 2, 2]])
    joints = pieces.Joints([])
    assert [joints.take(2, V)[0], joints.take(2, V)[0]] == [1, 2]
