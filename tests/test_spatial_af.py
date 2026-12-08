"""Native block-state spatial AF: operator, metrics and integration checks."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage as ndi

from wbi_birds.spatial_af import (
    BlockSpatialAF,
    SpatialAFModel,
    boundary_cells,
    classify,
    window_operator,
)


def _strip_grid(h: int = 40, w: int = 40) -> np.ndarray:
    # Interior blocks: the 8-cell window then has no edge-replication effects.
    grid = np.full((h, w), -1, dtype=np.int32)
    grid[10:30, 10:20] = 0
    grid[10:30, 20:25] = 1
    grid[10:30, 25:30] = 2
    return grid


def test_window_operator_matches_uniform_filter() -> None:
    grid = _strip_grid()
    n = int(grid.max()) + 1
    v = window_operator(grid, n)
    rng = np.random.default_rng(0)
    x = rng.random(grid.size).astype(np.float32)
    got = np.asarray(v @ x).ravel()
    filtered = ndi.uniform_filter(x.reshape(grid.shape), size=8, mode="nearest")
    want = np.array([filtered.ravel()[grid.ravel() == b].mean() for b in range(n)])
    assert np.allclose(got, want, atol=1e-6)


def test_boundary_matches_four_neighbour_rule() -> None:
    grid = _strip_grid()
    b = boundary_cells(grid.reshape(grid.shape)).reshape(grid.shape) > 0
    manual = np.zeros(grid.shape, dtype=bool)
    h, w = grid.shape
    for i in range(h):
        for j in range(w):
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ni, nj = i + di, j + dj
                if (
                    0 <= ni < h
                    and 0 <= nj < w
                    and grid[i, j] >= 0
                    and grid[ni, nj] >= 0
                    and grid[ni, nj] != grid[i, j]
                ):
                    manual[i, j] = True
    assert np.array_equal(b, manual)


def test_classify_thresholds() -> None:
    ages = np.array([0.0, 39.9, 40.0, 79.9, 80.0, 300.0])
    assert classify(ages).tolist() == [0, 0, 1, 1, 2, 2]


def _integration_paths() -> tuple[Path, Path, Path, Path] | None:
    keys = ("WBI_TSA41_DATASET", "WBI_TSA41_GEOMETRY", "WBI_SPATIAL_FITS", "WBI_TSA41_SCHEDULE")
    values = [os.environ.get(key) for key in keys]
    if not all(values):
        return None
    paths = tuple(Path(v) for v in values if v is not None)
    if not all(p.exists() for p in paths):
        return None
    return paths  # type: ignore[return-value]


@pytest.mark.skipif(_integration_paths() is None, reason="TSA41 workspace paths not set")
def test_tsa41_period20_totals_and_incremental_updates() -> None:
    from ws4.opt.engine import load_schedule_csv

    dataset, geometry, fits, schedule_path = _integration_paths()  # type: ignore[misc]
    af = BlockSpatialAF(dataset, geometry, fits)
    schedule = load_schedule_csv(schedule_path)
    ages = af.ages(schedule, 20)
    totals = af.totals(ages)
    # Raster reference for TSA41 f=0.50 (data/level-sweep/points.json).
    expected = {
        "mature_conifer": 3_951_282.4,
        "mixedwood": 4_295_129.0,
        "early_seral": 1_909_226.8,
        "cavity": 234_188.0,
    }
    for key, value in expected.items():
        assert totals[key] == pytest.approx(value, rel=1e-4)

    af.reset(ages)
    rng = np.random.default_rng(3)
    blocks = np.flatnonzero(np.array([len(c) for c in af.cells]))
    changed = ages.copy()
    for block in rng.choice(blocks, size=30, replace=False):
        new_age = float(rng.uniform(0, 120))
        af.apply({int(block): new_age})
        changed[int(block)] = new_age
    full = af.totals(changed)
    for key, value in full.items():
        assert af._tot[key] == pytest.approx(value, rel=1e-6)


@pytest.mark.skipif(_integration_paths() is None, reason="TSA41 workspace paths not set")
def test_adapter_interface() -> None:
    dataset, geometry, fits, schedule_path = _integration_paths()  # type: ignore[misc]
    from ws4.opt.engine import load_schedule_csv

    af = BlockSpatialAF(dataset, geometry, fits)
    schedule = load_schedule_csv(schedule_path)
    last = {}
    for block, events in schedule.items():
        years = [int(y) for _, y in events if int(y) <= 199]
        if years:
            last[int(block)] = float(max(years))
    model = SpatialAFModel(af, "mature_conifer")
    model.reset(last)
    base = model.totals()["mature_conifer"]
    block = next(iter(last))
    delta = model.apply({block: None})["mature_conifer"]
    assert model.current(block) is None
    assert model.totals()["mature_conifer"] == pytest.approx(base + delta, rel=1e-9)
