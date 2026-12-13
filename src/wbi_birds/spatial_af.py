"""Spatial landbird anticipation function on native block state.

This is the native replacement for the raster landscape state used by
``spatial_model20.SpatialBird20``. The fitted neighbourhood covariates are
windowed statistics on a 250 m class grid; the only static object kept here is
the geometry discretisation plus a sparse window operator. Ages, classes and
abundance come from the block state the estate model already carries.

    early_b = (V @ 1[class == early])_b
    edge_b  = (V @ 1[boundary])_b

with ``V[b, c]`` the share of block ``b``'s 8x8 cell window that falls on cell
``c``. ``reset(ages)`` caches the per-block values; ``apply({block: age})``
updates only the changed cells, a one-cell boundary halo and the affected rows
of ``V``.

``SpatialAFModel`` wraps the AF in the interface expected by the ws4 simulated
annealing hook (``current``, ``apply`` with harvest years, ``totals``,
``reset``).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SPECIES = (
    "rebnut",
    "borchi2",
    "gockin",
    "brncre",
    "yerwar",
    "swathr",
    "whtspa",
    "tenwar",
    "yebsap",
)
GUILDS = {
    "mature_conifer": ("rebnut", "borchi2", "gockin", "brncre"),
    "mixedwood": ("yerwar", "swathr"),
    "early_seral": ("whtspa", "tenwar"),
    "cavity": ("yebsap",),
}
HARD = {"AT", "AC", "ACT", "EP"}
RES = 250.0
PAD = 2
EARLY_AGE = 40.0
MATURE_AGE = 80.0
MAX_AGE = 300
PERIOD_WIDTH = 10
PERIODS = 20
YEAR = 199
HALF = 4


def classify(age: np.ndarray) -> np.ndarray:
    return np.where(age >= MATURE_AGE, 2, np.where(age >= EARLY_AGE, 1, 0)).astype(np.int8)


def _volumes(dataset: Path) -> tuple[np.ndarray, np.ndarray]:
    """Softwood and hardwood volume by track and age (m3/ha)."""
    feats = pd.read_parquet(Path(dataset) / "features.parquet")
    curves = pd.read_parquet(Path(dataset) / "curves.parquet")
    mt = int(feats.track_id.max())
    sw = np.zeros((mt + 1, MAX_AGE + 1), np.float32)
    hw = np.zeros((mt + 1, MAX_AGE + 1), np.float32)
    grid = np.arange(MAX_AGE + 1, dtype=float)
    for track, rows in feats.groupby("track_id"):
        for label, cid in zip(rows.label, rows.curve_id, strict=False):
            parts = str(label).split(".")
            if (
                len(parts) == 4
                and parts[0] == "feature"
                and parts[1] == "Yield"
                and parts[3] != "Total"
            ):
                c = curves[curves.curve_id == int(cid)].sort_values("x")
                vals = np.interp(
                    grid,
                    c.x.to_numpy(float),
                    c.y.to_numpy(float),
                    left=0.0,
                    right=float(c.y.iloc[-1]),
                )
                (hw if parts[3] in HARD else sw)[int(track), :] += vals
    return sw, hw


def _block_grid(geoms: list, n_blocks: int) -> np.ndarray:
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    xs = np.array([g.bounds[0] for g in geoms])
    ys = np.array([g.bounds[1] for g in geoms])
    x2 = np.array([g.bounds[2] for g in geoms])
    y2 = np.array([g.bounds[3] for g in geoms])
    left, bottom, right, top = xs.min(), ys.min(), x2.max(), y2.max()
    width = int((right - left) / RES) + 1 + 2 * PAD
    height = int((top - bottom) / RES) + 1 + 2 * PAD
    transform = from_origin(left - PAD * RES, top + PAD * RES, RES, RES)
    return rasterize(
        ((geom, idx) for idx, geom in enumerate(geoms)),
        out_shape=(height, width),
        transform=transform,
        fill=-1,
        dtype="int32",
    )


def window_operator(block_grid: np.ndarray, n_blocks: int):
    """V[b, c] = share of block b's 8x8 window on cell c (edge replication).

    Returns a SciPy CSR matrix; SciPy is imported here so the module itself
    imports without the optional spatial dependencies.
    """
    from scipy import sparse

    h, w = block_grid.shape
    ncell = block_grid.size
    rows, cols = [], []
    ir, ic = np.arange(h), np.arange(w)
    for dr in range(-(HALF - 1), HALF + 1):
        for dc in range(-(HALF - 1), HALF + 1):
            rr = np.clip(ir + dr, 0, h - 1)
            cc = np.clip(ic + dc, 0, w - 1)
            rows.append(block_grid[np.ix_(rr, cc)].ravel())
            cols.append(np.arange(ncell, dtype=np.int64))
    rows = np.concatenate(rows)
    cols = np.concatenate(cols)
    keep = rows >= 0
    counts = np.bincount(block_grid.ravel()[block_grid.ravel() >= 0], minlength=n_blocks).astype(
        np.float64
    )
    v = sparse.coo_matrix(
        (np.ones(int(keep.sum()), dtype=np.float32), (rows[keep], cols[keep])),
        shape=(n_blocks, ncell),
    ).tocsr()
    return v.multiply((1.0 / np.maximum(counts * 64.0, 1.0))[:, None]).tocsr()


def boundary_cells(class_cells: np.ndarray) -> np.ndarray:
    """1 for cells with at least one 4-neighbour in a different class."""
    b = np.zeros(class_cells.shape, dtype=np.float32)
    valid = class_cells >= 0
    b[:-1, :] += valid[:-1, :] & valid[1:, :] & (class_cells[:-1, :] != class_cells[1:, :])
    b[1:, :] += valid[1:, :] & valid[:-1, :] & (class_cells[1:, :] != class_cells[:-1, :])
    b[:, :-1] += valid[:, :-1] & valid[:, 1:] & (class_cells[:, :-1] != class_cells[:, 1:])
    b[:, 1:] += valid[:, 1:] & valid[:, :-1] & (class_cells[:, 1:] != class_cells[:, :-1])
    return (b.ravel() > 0).astype(np.float32)


class BlockSpatialAF:
    """Nine-species spatial-local anticipation function on block state."""

    def __init__(self, dataset: Path, geometry: Path, fits: Path):
        from shapely import wkb

        self.dataset = Path(dataset)
        frag = pd.read_parquet(self.dataset / "fragments.parquet")
        self.n = len(frag)
        self.initial = frag["age"].to_numpy(float)
        self.area = frag["area_ha"].to_numpy(float)
        self.track = frag["track_id"].to_numpy(int)
        self.sw, self.hw = _volumes(self.dataset)
        self.fits = json.loads(Path(fits).read_text())["species"]
        geoms = [wkb.loads(x) for x in pd.read_feather(geometry).geometry]
        self.block_grid = _block_grid(geoms, self.n)
        self.shape = self.block_grid.shape
        self.cells = self._cells()
        self.v = window_operator(self.block_grid, self.n)
        self._vt_rows = self.v.T.tocsr()  # cells x blocks, for incremental deltas
        self.ncell = self.block_grid.size
        self.valid = self.block_grid.ravel() >= 0
        self._flat_valid = self.block_grid.ravel()[self.valid]
        self._state = False

    def _cells(self) -> list[np.ndarray]:
        flat = self.block_grid.ravel()
        order = np.argsort(flat, kind="stable")
        sorted_cells = order[flat[order] >= 0]
        sorted_blocks = flat[sorted_cells]
        lo = np.searchsorted(sorted_blocks, np.arange(self.n), side="left")
        hi = np.searchsorted(sorted_blocks, np.arange(self.n), side="right")
        return [sorted_cells[a:b] for a, b in zip(lo, hi, strict=False)]

    def ages(self, schedule: dict, period: int = PERIODS) -> np.ndarray:
        year = period * PERIOD_WIDTH - 1
        age = np.minimum(self.initial + year, MAX_AGE)
        for block, events in schedule.items():
            years = [int(y) for _, y in events if int(y) <= year]
            if years:
                age[int(block)] = min(max(year - max(years), 0.0), MAX_AGE)
        return age

    def metrics(self, ages: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        classes = classify(ages)
        cells = np.full(self.ncell, -1, dtype=np.int8)
        cells[self.valid] = classes[self._flat_valid]
        early = np.asarray(self.v @ (cells == 0).astype(np.float32)).ravel()
        edge = np.asarray(self.v @ boundary_cells(cells.reshape(self.shape))).ravel()
        return early, edge

    def totals(self, ages: np.ndarray) -> dict[str, float]:
        early, edge = self.metrics(ages)
        values = self._compute_values(ages, early, edge)
        out = {sp: float(values[sp].sum()) for sp in SPECIES}
        for guild, members in GUILDS.items():
            out[guild] = float(sum(out[s] for s in members))
        return out

    def period_totals(self, schedule: dict, periods: int = PERIODS) -> list[dict[str, float]]:
        return [self.totals(self.ages(schedule, p)) for p in range(1, periods + 1)]

    # ---- incremental state ----------------------------------------------
    def reset(self, ages: np.ndarray) -> dict[str, float]:
        ages = np.asarray(ages, dtype=float)
        self._ages = ages.copy()
        self._classes = classify(ages)
        cells = np.full(self.ncell, -1, dtype=np.int8)
        cells[self.valid] = self._classes[self._flat_valid]
        self._class_cells = cells
        self._early_cells = (cells == 0).astype(np.float32)
        self._boundary_cells = boundary_cells(cells.reshape(self.shape))
        self._early = np.asarray(self.v @ self._early_cells).ravel()
        self._edge = np.asarray(self.v @ self._boundary_cells).ravel()
        self._values = self._compute_values(ages, self._early, self._edge)
        self._tot = self._totals_from_values()
        self._state = True
        return dict(self._tot)

    def _blocks_for_cells(self, cells: np.ndarray, delta: np.ndarray):
        """Blocks whose window sees ``cells``, and the metric delta they receive."""
        sub = self._vt_rows[cells]
        if sub.nnz == 0:
            return np.empty(0, dtype=np.int64), np.empty(0)
        lengths = np.diff(sub.indptr)
        affected = np.unique(sub.indices)
        weights = np.repeat(delta, lengths)
        per_block = np.bincount(sub.indices, weights=sub.data * weights, minlength=self.n)
        return affected, per_block[affected]

    def _update_boundary(self, block: int) -> tuple[np.ndarray, np.ndarray]:
        """Recompute the boundary indicator around one block, locally."""
        cells = self.cells[block]
        if cells.size == 0:
            return np.empty(0, dtype=np.int64), np.empty(0)
        h, w = self.shape
        rows, cols = cells // w, cells % w
        r0, r1 = max(0, int(rows.min()) - 3), min(h, int(rows.max()) + 4)
        c0, c1 = max(0, int(cols.min()) - 3), min(w, int(cols.max()) + 4)
        class_grid = self._class_cells.reshape(h, w)
        boundary_grid = self._boundary_cells.reshape(h, w)
        sub = class_grid[r0:r1, c0:c1]
        new = boundary_cells(sub).reshape(sub.shape)
        region = boundary_grid[r0:r1, c0:c1]
        diff = new - region
        local = np.flatnonzero(diff.ravel() != 0.0)
        if local.size == 0:
            return np.empty(0, dtype=np.int64), np.empty(0)
        lr, lc = local // (c1 - c0), local % (c1 - c0)
        cells_global = (r0 + lr) * w + (c0 + lc)
        delta = new.ravel()[local] - region.ravel()[local]
        self._boundary_cells[cells_global] = new.ravel()[local]
        return cells_global, delta

    def apply(self, changes: dict[int, float]) -> dict[str, float]:
        if not self._state:
            raise RuntimeError("call reset() before apply()")
        before = dict(self._tot)
        class_changed = []
        for block, age in changes.items():
            b = int(block)
            self._ages[b] = float(age)
            code = 2 if age >= MATURE_AGE else (1 if age >= EARLY_AGE else 0)
            if code != self._classes[b]:
                self._classes[b] = code
                class_changed.append(b)

        affected = np.array(sorted(int(b) for b in changes), dtype=np.int64)
        if class_changed:
            cells = np.concatenate([self.cells[b] for b in class_changed])
            sizes = [self.cells[b].size for b in class_changed]
            per_cell = np.repeat([self._classes[b] for b in class_changed], sizes)
            old_ind = self._early_cells[cells].copy()
            self._class_cells[cells] = per_cell
            new_ind = (per_cell == 0).astype(np.float32)
            self._early_cells[cells] = new_ind
            early_blocks, early_delta = self._blocks_for_cells(cells, new_ind - old_ind)

            edge_cells, edge_delta_cells = [], []
            for b in class_changed:
                c, d = self._update_boundary(b)
                if c.size:
                    edge_cells.append(c)
                    edge_delta_cells.append(d)
            if edge_cells:
                edge_cells = np.concatenate(edge_cells)
                edge_delta_cells = np.concatenate(edge_delta_cells)
                edge_blocks, edge_delta = self._blocks_for_cells(edge_cells, edge_delta_cells)
            else:
                edge_blocks, edge_delta = np.empty(0, dtype=np.int64), np.empty(0)

            affected = np.unique(np.concatenate([affected, early_blocks, edge_blocks]))
            if early_blocks.size:
                self._early[early_blocks] += early_delta
            if edge_blocks.size:
                self._edge[edge_blocks] += edge_delta

        if affected.size:
            old = {sp: float(self._values[sp][affected].sum()) for sp in SPECIES}
            self._values = self._values_for(affected, self._values)
            for sp in SPECIES:
                self._tot[sp] += float(self._values[sp][affected].sum()) - old[sp]
        for guild, members in GUILDS.items():
            self._tot[guild] = float(sum(self._tot[s] for s in members))
        return {k: self._tot[k] - before[k] for k in self._tot}

    def _compute_values(self, ages, early, edge) -> dict[str, np.ndarray]:
        values = {}
        clip = np.minimum(ages, MAX_AGE).astype(int)
        sw = self.sw[self.track, clip]
        hw = self.hw[self.track, clip]
        for sp in SPECIES:
            c = self.fits[sp]["coefficients"]
            eta = (
                c["intercept"]
                + c["log1p_softwood"] * np.log1p(sw)
                + c["log1p_hardwood"] * np.log1p(hw)
                + c["age"] * ages
                + c["pct_forest_1km"]
                + c["edge_1km"] * edge
                + c["pct_early_500m"] * early
            )
            values[sp] = (self.area * np.exp(np.clip(eta, -30, self.fits[sp]["eta_cap"]))).astype(
                np.float64
            )
        return values

    def _values_for(self, idx, values) -> dict[str, np.ndarray]:
        idx = np.asarray(idx, dtype=int)
        ages = self._ages[idx]
        clip = np.minimum(ages, MAX_AGE).astype(int)
        sw = self.sw[self.track[idx], clip]
        hw = self.hw[self.track[idx], clip]
        e, g = self._early[idx], self._edge[idx]
        for sp in SPECIES:
            c = self.fits[sp]["coefficients"]
            eta = (
                c["intercept"]
                + c["log1p_softwood"] * np.log1p(sw)
                + c["log1p_hardwood"] * np.log1p(hw)
                + c["age"] * ages
                + c["pct_forest_1km"]
                + c["edge_1km"] * g
                + c["pct_early_500m"] * e
            )
            values[sp][idx] = self.area[idx] * np.exp(np.clip(eta, -30, self.fits[sp]["eta_cap"]))
        return values

    def _totals_from_values(self) -> dict[str, float]:
        out = {sp: float(self._values[sp].sum()) for sp in SPECIES}
        for guild, members in GUILDS.items():
            out[guild] = float(sum(out[s] for s in members))
        return out


class SpatialAFModel:
    """Adapter for the ws4 SA spatial hook.

    The hook calls ``current(block)``, ``apply({block: year | None})``,
    ``totals()`` and, before a run, ``reset({block: year})``.
    """

    def __init__(self, af: BlockSpatialAF, species: str):
        self.af = af
        self.species = species
        self.schedule: dict[int, float] = {}

    def current(self, block: int) -> float | None:
        return self.schedule.get(int(block))

    def reset(self, schedule: dict[int, float]) -> dict[str, float]:
        self.schedule = {int(b): float(y) for b, y in schedule.items() if y is not None}
        ages = np.minimum(self.af.initial + YEAR, MAX_AGE)
        for block, year in self.schedule.items():
            ages[block] = min(max(YEAR - year, 0.0), MAX_AGE)
        return self.af.reset(ages)

    def apply(self, changes: dict[int, float | None]) -> dict[str, float]:
        ages = {}
        for block, year in changes.items():
            b = int(block)
            if year is None:
                self.schedule.pop(b, None)
                ages[b] = min(self.af.initial[b] + YEAR, MAX_AGE)
            else:
                self.schedule[b] = float(year)
                ages[b] = min(max(YEAR - float(year), 0.0), MAX_AGE)
        return self.af.apply(ages)

    def totals(self) -> dict[str, float]:
        return dict(self.af._tot)
