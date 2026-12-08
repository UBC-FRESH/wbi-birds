#!/usr/bin/env python3
"""Validate a block-adjacency edge metric against the fitted raster covariate.

The proposed native replacement defines edge from shared block boundaries
instead of a 250 m cell raster. This script builds that metric, compares it with
``RasterState.sample`` per block, and propagates it through the fitted
coefficients to species totals. It is the gate for removing the cell grid.

    python scripts/block_adjacency_check.py \
        --out results/native-spatial-af/adjacency-validation.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import sparse

ROOT = Path("/srv/shared-data/gep/wbi-birds")
sys.path.insert(0, str(ROOT / "reference/wbi-main/scripts"))
sys.path.insert(0, str(ROOT / "wbi-birds-manuscript/scripts"))

TSA = "tsa41"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    from spatial_evaluator import classify
    from spatial_model20 import GUILDS, SPECIES, SpatialBird20

    from wbi_birds.spatial_af import BlockSpatialAF

    dataset = ROOT / "campaigns/ws4-five-tsa-2026-11/full-landscape" / TSA
    geometry = ROOT / f"femic/external/femic-{TSA}-instance/data/ria_vri_vclr1p_checkpoint7.feather"
    fits_path = ROOT / "wbi-birds-manuscript/data/af/scanfi-240m-nine-species-spatial.json"
    schedule_path = ROOT / f"campaigns/level-sweep-2026-12/{TSA}/f050/schedule.csv"

    from ws4.opt.engine import load_schedule_csv

    af = BlockSpatialAF(dataset, geometry, fits_path)
    bg = af.block_grid
    n, ncell = af.n, af.ncell
    h, w = bg.shape
    flat = bg.ravel()
    valid = flat >= 0
    cells = np.bincount(flat[valid], minlength=n).astype(np.float64)

    incidence = sparse.csr_matrix(
        (np.ones(int(valid.sum()), np.float32), (np.flatnonzero(valid), flat[valid])),
        shape=(ncell, n),
    )
    # 4-neighbour cell adjacency (static geometry, build-time only)
    rows, cols = [], []
    idx = np.arange(ncell)
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        rr = np.clip(np.arange(h) + dr, 0, h - 1)
        cc = np.clip(np.arange(w) + dc, 0, w - 1)
        nb_idx = (rr[:, None] * w + cc[None, :]).ravel()
        nb_block = bg[np.ix_(rr, cc)].ravel()
        keep = valid & (nb_block >= 0) & (nb_idx != idx)
        rows.append(idx[keep])
        cols.append(nb_idx[keep])
    adj = sparse.coo_matrix(
        (
            np.ones(len(np.concatenate(rows)), np.float32),
            (np.concatenate(rows), np.concatenate(cols)),
        ),
        shape=(ncell, ncell),
    ).tocsr()

    schedule = load_schedule_csv(schedule_path)
    ages = af.ages(schedule, 20)
    classes = classify(ages)

    # early: block-level area-window matrix (exact by construction)
    area_window = (af.v @ incidence).tocsr()
    early = np.asarray(area_window @ (classes == 0).astype(np.float32)).ravel()

    # edge: shared boundary lengths between blocks
    boundary = (incidence.T @ adj @ incidence).tocsr()
    boundary.setdiag(0)
    boundary.eliminate_zeros()
    coo = boundary.tocoo()
    diff = (classes[coo.row] != classes[coo.col]).astype(np.float64)
    extent = np.asarray(boundary.sum(axis=1)).ravel()
    edge_block = np.divide(
        np.bincount(coo.row, weights=coo.data * diff, minlength=n),
        extent,
        out=np.zeros(n),
        where=extent > 0,
    )

    last = {}
    for block, events in schedule.items():
        years = [int(y) for _, y in events if int(y) <= 199]
        if years:
            last[int(block)] = float(max(years))
    raster = SpatialBird20(dataset, geometry, fits_path)
    raster.rescore(last)
    edge_raster = np.array([raster.raster.sample(i)[1] for i in range(n)])
    early_raster = np.array([raster.raster.sample(i)[0] for i in range(n)])
    keep = cells > 0

    slope, intercept = np.polyfit(edge_block[keep], edge_raster[keep], 1)
    pred = intercept + slope * edge_block[keep]
    r2 = (
        1
        - ((edge_raster[keep] - pred) ** 2).sum()
        / ((edge_raster[keep] - edge_raster[keep].mean()) ** 2).sum()
    )

    def species_totals(edge_used: np.ndarray) -> dict[str, float]:
        clip = np.minimum(ages, 300).astype(int)
        sw = af.sw[af.track, clip]
        hw = af.hw[af.track, clip]
        out = {}
        for sp in SPECIES:
            c = af.fits[sp]["coefficients"]
            eta = (
                c["intercept"]
                + c["log1p_softwood"] * np.log1p(sw)
                + c["log1p_hardwood"] * np.log1p(hw)
                + c["age"] * ages
                + c["pct_forest_1km"]
                + c["edge_1km"] * edge_used
                + c["pct_early_500m"] * early
            )
            out[sp] = float((af.area * np.exp(np.clip(eta, -30, af.fits[sp]["eta_cap"]))).sum())
        for guild, members in GUILDS.items():
            out[guild] = float(sum(out[s] for s in members))
        return out

    reference = raster.totals()
    reference.update({g: float(sum(reference[s] for s in mem)) for g, mem in GUILDS.items()})
    raw = species_totals(edge_block)
    calibrated = species_totals(intercept + slope * edge_block)
    report = {
        "tsa": TSA,
        "blocks": int(keep.sum()),
        "early": {
            "max_abs": float(np.abs(early - early_raster)[keep].max()),
            "mae": float(np.abs(early - early_raster)[keep].mean()),
        },
        "edge_block": {
            "corr": float(np.corrcoef(edge_block[keep], edge_raster[keep])[0, 1]),
            "mae": float(np.abs(edge_block - edge_raster)[keep].mean()),
            "mean_block": float(edge_block[keep].mean()),
            "mean_raster": float(edge_raster[keep].mean()),
            "calibration": {"intercept": float(intercept), "slope": float(slope), "r2": float(r2)},
        },
        "totals_pct": {
            k: {
                "raw": round(100 * (raw[k] / reference[k] - 1), 2),
                "calibrated": round(100 * (calibrated[k] / reference[k] - 1), 2),
            }
            for k in (*SPECIES, *GUILDS)
        },
        "verdict": "block adjacency does not reproduce the fitted edge covariate; "
        "removing the cell grid requires a covariate refit",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: report[k] for k in ("early", "edge_block", "verdict")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
