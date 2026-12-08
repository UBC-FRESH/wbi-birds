#!/usr/bin/env python3
"""Compare the native and raster spatial AF on the two SA result schedules.

For each saved schedule (native-model run and raster-model run) evaluate the
period-20 totals with both implementations and record the relative differences.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path("/srv/shared-data/gep/wbi-birds")
sys.path.insert(0, str(ROOT / "reference/wbi-main/scripts"))
sys.path.insert(0, str(ROOT / "wbi-birds-manuscript/scripts"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--native", type=Path, required=True)
    ap.add_argument("--raster", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    from spatial_model20 import GUILDS, SPECIES, SpatialBird20

    from wbi_birds.spatial_af import BlockSpatialAF

    tsa = "tsa41"
    dataset = ROOT / "campaigns/ws4-five-tsa-2026-11/full-landscape" / tsa
    geometry = ROOT / f"femic/external/femic-{tsa}-instance/data/ria_vri_vclr1p_checkpoint7.feather"
    fits = ROOT / "wbi-birds-manuscript/data/af/scanfi-240m-nine-species-spatial.json"
    af = BlockSpatialAF(dataset, geometry, fits)
    raster = SpatialBird20(dataset, geometry, fits)

    report = {"tsa": tsa, "runs": {}}
    for tag, path in (("native", a.native), ("raster", a.raster)):
        data = json.loads(path.read_text())
        schedule = {int(b): tuple((t, int(o)) for t, o in ev) for b, ev in data["schedule"].items()}
        native = af.totals(af.ages(schedule, 20))
        last = {}
        for block, events in schedule.items():
            years = [int(y) for _, y in events if int(y) <= 199]
            if years:
                last[int(block)] = float(max(years))
        raster.rescore(last)
        ras = raster.totals()
        ras.update({g: float(sum(ras[s] for s in mem)) for g, mem in GUILDS.items()})
        errs = {k: 100.0 * (native[k] / ras[k] - 1.0) for k in (*SPECIES, *GUILDS)}
        report["runs"][tag] = {
            "iterations": data["iterations"],
            "seed": data["seed"],
            "bird_p20_native": round(native["mature_conifer"], 3),
            "bird_p20_raster": round(ras["mature_conifer"], 3),
            "max_abs_pct": round(float(max(abs(v) for v in errs.values())), 6),
            "mature_conifer_pct": round(errs["mature_conifer"], 6),
        }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
