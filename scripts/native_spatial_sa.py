#!/usr/bin/env python3
"""Run a short TSA41 SA with the native spatial AF account.

The spatial hook in ws4's ``run_state_sa`` calls ``current``, ``apply``,
``totals`` and the pre-run ``reset``. This script drives one run with the
native ``SpatialAFModel`` and, optionally, the same run with the raster
``SpatialBird20`` for a schedule-for-schedule comparison.

    python scripts/native_spatial_sa.py --model native --iterations 3000

Requires the campaign workspace paths (dataset, geometry, fits) and the
``ws4-gpu`` package on PYTHONPATH.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path("/srv/shared-data/gep/wbi-birds")
sys.path.insert(0, str(ROOT / "reference/wbi-main/scripts"))

HARVEST = "product.HarvestedVolume.managed.Total.CC"
STOCK = "feature.Yield.managed.Total"
PERIOD_WIDTH = 10
SPECIES = "mature_conifer"


def last_year(events):
    if not events:
        return None
    years = [int(y) for _, y in events if int(y) <= 199]
    return float(max(years)) if years else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=("native", "raster"), required=True)
    ap.add_argument("--iterations", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    from ws4.opt.engine import OptimizeConfig, Optimizer, load_schedule_csv
    from ws4.opt.model2_index import CandidateIndex
    from ws4.opt.model2_trajectory import BlockAccountState, TrackTrajectory, run_state_sa
    from ws4.opt.objective import load_targets

    from wbi_birds.spatial_af import BlockSpatialAF, SpatialAFModel

    tsa = "tsa41"
    dataset = ROOT / "campaigns/ws4-five-tsa-2026-11/full-landscape" / tsa
    geometry = ROOT / f"femic/external/femic-{tsa}-instance/data/ria_vri_vclr1p_checkpoint7.feather"
    fits = ROOT / "wbi-birds-manuscript/data/af/scanfi-240m-nine-species-spatial.json"
    start_path = ROOT / f"campaigns/level-sweep-2026-12/{tsa}/f050/schedule.csv"
    start = load_schedule_csv(start_path)
    start_last = {int(b): last_year(ev) for b, ev in start.items() if last_year(ev) is not None}

    af = BlockSpatialAF(dataset, geometry, fits)
    if a.model == "native":
        model = SpatialAFModel(af, SPECIES)
    else:
        from spatial_model20 import SpatialBird20

        model = SpatialBird20(dataset, geometry, fits, guild=SPECIES)
    model.reset(start_last)
    floor = float(model.totals()[SPECIES]) * 1.001

    base = yaml.safe_load(
        (ROOT / f"campaigns/level-sweep-2026-12/{tsa}/f050/targets.yaml").read_text()
    )
    base["targets"].append(
        {
            "account": f"feature.Bird.{SPECIES}",
            "period_width": PERIOD_WIDTH,
            "minimum": floor,
            "min_weight": 1e7,
            "shape": "non_linear",
            "period": 20,
        }
    )
    targets_path = a.out.parent / f"targets-{a.model}.yaml"
    a.out.parent.mkdir(parents=True, exist_ok=True)
    targets_path.write_text(yaml.safe_dump(base))

    opt = Optimizer.from_dataset(
        dataset, OptimizeConfig(years=200, targets_path=str(targets_path), iterations=1, threads=1)
    )
    sim = opt.simulator()
    blocks = sorted(int(b) for b in sim.fragments["block_id"].unique())
    accounts = (HARVEST, STOCK, f"feature.Bird.{SPECIES}")
    state = BlockAccountState(
        TrackTrajectory.build(sim, 200, accounts),
        blocks,
        accounts,
        years=200,
        period_width=PERIOD_WIDTH,
        skip_empty=False,
    )
    state.set_schedule(start)
    index = CandidateIndex.load(dataset / "cache" / "candidates.npz")
    keep = {b: v for b, v in index.to_candidates().items() if v}
    if len(keep) != len(index.blocks):
        index = CandidateIndex.build(keep)

    schedule, objective = run_state_sa(
        state,
        index,
        load_targets(targets_path),
        iterations=a.iterations,
        seed=a.seed,
        initial=start,
        spatial_model=model,
        spatial_account=f"feature.Bird.{SPECIES}",
        spatial_period=19,
        spatial_year=last_year,
    )
    total = float(model.totals()[SPECIES])
    result = {
        "model": a.model,
        "iterations": a.iterations,
        "seed": a.seed,
        "floor": floor,
        "objective": float(objective),
        "bird_p20": total,
        "blocks_assigned": len(schedule),
        "schedule": {str(b): [[t, int(o)] for t, o in ev] for b, ev in schedule.items()},
    }
    a.out.write_text(json.dumps(result, indent=1) + "\n")
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("model", "iterations", "objective", "bird_p20", "blocks_assigned")
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
