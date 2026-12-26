# SPDX-License-Identifier: GPL-3.0-or-later
"""Distances from many points to many surface samples."""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


class Samples:
    """Surface samples to measure distances to. Samples of flat faces share their coordinates
    by the thousand, and there scipy's balanced tree is up to twenty times slower to build and
    ask than the plain one; the distances are the same."""

    def __init__(self, points: np.ndarray):
        self._tree = cKDTree(points, balanced_tree=False, compact_nodes=False)

    def distances(self, points: np.ndarray, up_to: float = np.inf) -> np.ndarray:
        """How far each point is from its nearest sample; infinite beyond ``up_to``."""
        return self._tree.query(points, distance_upper_bound=up_to)[0]
