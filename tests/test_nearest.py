# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np

from color_split.nearest import Samples


def test_distances_are_the_true_nearest_ones():
    flat = np.stack(np.meshgrid(np.arange(20.0), np.arange(20.0), [0.0]), axis=-1).reshape(-1, 3)
    asked = np.random.default_rng(1).uniform(-5, 25, (200, 3))
    truth = np.linalg.norm(asked[:, None] - flat[None], axis=2).min(axis=1)
    assert np.allclose(Samples(flat).distances(asked), truth)
    near = Samples(flat).distances(asked, up_to=2.0)
    assert np.array_equal(np.isfinite(near), truth < 2.0)
