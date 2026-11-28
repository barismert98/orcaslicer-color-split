import numpy as np
import pytest

from color_split import features, memguard


def test_memory_is_read():
    status = memguard.memory()
    assert status is not None
    available, total = status
    assert 0 < available <= total


def test_small_allocation_passes():
    memguard.ensure(1024, "a test")


def test_allocation_past_free_memory_is_refused():
    available, total = memguard.memory()
    with pytest.raises(memguard.MemoryBudgetError, match="a test would need"):
        memguard.ensure(total, "a test")


def test_no_reading_means_no_guard(monkeypatch):
    monkeypatch.setattr(memguard, "memory", lambda: None)
    memguard.ensure(1e18, "a test")


def test_budget_error_stops_conform_before_it_allocates(monkeypatch):
    monkeypatch.setattr(memguard, "memory", lambda: (3 * 2**30, 16 * 2**30))  # 1 GB to spare
    monkeypatch.setattr(memguard, "RESERVE_MIN", 2 * 2**30)
    leaves = np.tile(np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float), (10, 1, 1))
    features.conform(leaves)  # no T-junction: nothing to allocate
    from test_basepaint import grid_leaves
    monkeypatch.setattr(memguard, "memory", lambda: (2 * 2**30, 16 * 2**30))  # nothing to spare
    with pytest.raises(memguard.MemoryBudgetError):
        features.conform(grid_leaves(20))


def test_used_is_reported():
    used = memguard.used()
    assert used is None or used > 0


def test_errors_are_value_errors():
    # both are reported by the tab and the dialog as "Split failed: ..."
    assert issubclass(memguard.MemoryBudgetError, ValueError)
    assert issubclass(features.MeshTooComplexError, ValueError)
