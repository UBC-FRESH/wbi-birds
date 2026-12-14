#!/usr/bin/env python3
"""Build the native-AF sweep inspection view for the portal.

Reads the deposited campaign (points.json), the native-AF sweep results on Fir and
Rorqual, and the acceptance-screen output, and writes ui/data/sweep.json.

Each rung carries what a reader needs to judge it at a glance:
  - the deposited bird and harvest, and the sweep's
  - whether the sweep met the bird floor, and by how much
  - which anticipation function actually ran (raster results cannot fake 'native')
  - the realised even-flow band from period_profile.py, where it has been measured
  - a status: ok / short (within 5 % of floor) / shortfall (>5 % below) / missing

    python build_sweep_data.py
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("/srv/shared-data/gep/wbi-birds")
POINTS = ROOT / "wbi-birds-manuscript/data/corrected-campaign/points.json"
OUT = HERE / "ui" / "data" / "sweep.json"
CLUSTERS = {"fir": "/scratch/gep/wbi-birds", "rorqual": "/scratch/gep/wbi-birds"}
RESULT_ROOT = "results/native-sweep-v5"
SHORTFALL_ROOT = "results/native-sweep-v5-shortfall"

DUMP = """
import json, glob, os
rows = []
for f in glob.glob("{root}/{sub}/*/*/*/result.json"):
    try:
        d = json.load(open(f))
    except Exception:
        continue
    leaf = f.split("/")[-2]
    b, fr = leaf.rsplit("-", 1)
    st = {{s["stage"]: s for s in d.get("stages", [])}}
    rows.append({{
        "tsa": d["tsa"], "mode": d["mode"], "bird": b, "fraction": round(float(fr), 2),
        "epsilon": d.get("epsilon"), "bird_p20": d.get("bird_p20"),
        "harvest": d.get("harvest_M_m3_yr"), "converged": d.get("converged"),
        "spatial_af": d.get("spatial_af"),
        "iterations": (st.get("level", {{}}).get("iterations") or 0)
                      + (st.get("evenflow", {{}}).get("iterations") or 0),
    }})
print(json.dumps(rows))
"""


def ssh(cluster: str, cmd: str) -> str:
    p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", cluster, cmd],
                       capture_output=True, text=True, timeout=1800)
    return p.stdout


def pull_rows(cluster: str, root: str, sub: str) -> list[dict]:
    out = ssh(cluster, f"python3 - <<'PY'\n{DUMP.format(root=root, sub=sub)}\nPY")
    for line in reversed(out.splitlines()):
        if line.strip().startswith("["):
            return json.loads(line)
    return []


def pull_screen(cluster: str, root: str) -> dict:
    out = ssh(cluster, f"cat {root}/screen-v5.json 2>/dev/null")
    try:
        data = json.loads(out)
    except Exception:
        return {}
    return {(r["tsa"], r["mode"], r["bird"], round(float(r["fraction"]), 2)): r
            for r in data.get("rows", [])}


def main() -> int:
    pts = json.loads(POINTS.read_text())["points"]
    deposit = {(p["tsa"], p["mode"], p["bird"], round(p["fraction"], 2)): p for p in pts}

    ours, shortfall, screen = {}, {}, {}
    for cluster, root in CLUSTERS.items():
        for r in pull_rows(cluster, root, RESULT_ROOT):
            ours[(r["tsa"], r["mode"], r["bird"], r["fraction"])] = r
        for r in pull_rows(cluster, root, SHORTFALL_ROOT):
            shortfall[(r["tsa"], r["mode"], r["bird"], r["fraction"])] = r
        screen.update(pull_screen(cluster, root))

    rows = []
    for key, p in deposit.items():
        r = ours.get(key)
        sf = shortfall.get(key)
        sc = screen.get(key, {})
        row = {"tsa": p["tsa"], "mode": p["mode"], "bird": p["bird"],
               "fraction": round(p["fraction"], 2), "epsilon": p["epsilon"],
               "deposit_bird": p["bird_p20"], "deposit_harvest": p["harvest_M_m3_yr"],
               "deposit_feasible": p.get("feasible", True),
               "deposit_within_tolerance": p.get("within_tolerance", True)}
        if r:
            row.update({"our_bird": r["bird_p20"], "our_harvest": r["harvest"],
                        "converged": r["converged"], "spatial_af": r["spatial_af"],
                        "iterations": r["iterations"],
                        "band_relative_range": sc.get("relative_range"),
                        "band_within": sc.get("within_band")})
            floor = (r["bird_p20"] - p["epsilon"]) / p["epsilon"] * 100 if p["epsilon"] else None
            harv = ((r["harvest"] - p["harvest_M_m3_yr"]) / p["harvest_M_m3_yr"] * 100
                    if p["harvest_M_m3_yr"] else None)
            row["floor_pct"] = floor
            row["harvest_pct"] = harv
            if floor is not None and floor < -5:
                row["status"] = "shortfall"
            elif floor is not None and floor < -0.1:
                row["status"] = "short"
            else:
                row["status"] = "ok"
        elif sf:
            row.update({"our_bird": sf["bird_p20"], "our_harvest": sf["harvest"],
                        "converged": sf["converged"], "spatial_af": sf["spatial_af"],
                        "status": "shortfall (preserved, re-running)"})
        else:
            row["status"] = "missing"
        rows.append(row)

    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    af_bad = sum(1 for r in rows if r["mode"] == "spatial" and r.get("spatial_af") not in (None, "native"))
    band_bad = sum(1 for r in rows if r.get("band_within") is False)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": f"{RESULT_ROOT} on Fir and Rorqual (numpy 2.4.2, the campaign stack)",
        "driver": "ws4_epsilon_tiered.py with --spatial-af native, archived in deploy/native-sweep/reference",
        "rungs": len(rows),
        "status_counts": counts,
        "spatial_rungs_without_native_af": af_bad,
        "rungs_outside_band": band_bad,
        "caveat": ("A rung is 'ok' when the sweep's period-20 bird is at or above the floor "
                   "(-0.1 % tolerance); 'short' is within 5 % of the floor, the campaign's "
                   "ceiling tolerance; 'shortfall' is more than 5 % below and is being re-run. "
                   "The deposit's own infeasible rungs are shown with deposit_feasible=false."),
        "rows": sorted(rows, key=lambda r: (r["tsa"], r["mode"], r["bird"], r["fraction"])),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"wrote {OUT} ({OUT.stat().st_size/1024:.0f} KB), {len(rows)} rungs, status {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
