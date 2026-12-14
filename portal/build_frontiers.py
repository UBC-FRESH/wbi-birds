#!/usr/bin/env python3
"""Build the tradeoff frontiers from the corrected campaign and the native-AF sweep.

The portal's tradeoff page previously rendered a single TSA41/RBNU pilot from an older
campaign, so the 1,536-rung corrected campaign - the point of the project - never appeared.

This writes ui/data/frontiers.json with one curve per TSA x indicator. Each curve carries
up to three series, all plotted as harvest against period-20 abundance:

  aspatial        the deposited campaign, aspatial anticipation
  spatial         the deposited campaign, spatial-local (raster) anticipation
  spatial_native  the native-AF sweep (results/native-sweep-v5 on Fir and Rorqual)

Abundance is expressed as a percentage of the indicator's attainable maximum M (from
anchors.json), and each point carries its ladder position f as `target`, so the table can
compare the two spatial implementations at matched attainment.

    python build_frontiers.py
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("/srv/shared-data/gep/wbi-birds")
DATA = ROOT / "wbi-birds-manuscript/data/corrected-campaign"
OUT = HERE / "ui" / "data" / "frontiers.json"

TSAS = ("tsa08", "tsa16", "tsa24", "tsa40", "tsa41")
GUILDS = {"mature_conifer", "mixedwood", "early_seral", "cavity"}
LABEL = {"borchi2": "BOCH", "brncre": "BRCR", "gockin": "GCKI", "rebnut": "RBNU",
         "swathr": "SWTH", "tenwar": "TEWA", "whtspa": "WTSP", "yebsap": "YBSA",
         "yerwar": "YRWA", "mature_conifer": "Mature conifer", "mixedwood": "Mixedwood",
         "early_seral": "Early seral", "cavity": "Cavity"}
CLUSTERS = {"fir": "/scratch/gep/wbi-birds", "rorqual": "/scratch/gep/wbi-birds"}
NATIVE_ROOT = "results/native-sweep-v5"
NATIVE_FALLBACK = "results/native-sweep-v5-shortfall"

DUMP = """
import json, glob
rows = []
for f in glob.glob("{root}/{sub}/*/*/*/result.json"):
    try:
        d = json.load(open(f))
    except Exception:
        continue
    leaf = f.split("/")[-2]
    b, fr = leaf.rsplit("-", 1)
    rows.append([d["tsa"], d["mode"], b, round(float(fr), 2), d.get("bird_p20"),
                 d.get("harvest_M_m3_yr"), d.get("spatial_af")])
print(json.dumps(rows))
"""


def ssh(cluster: str, cmd: str) -> str:
    p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", cluster, cmd],
                       capture_output=True, text=True, timeout=1800)
    return p.stdout


def native_rows() -> dict:
    out = {}
    for sub in (NATIVE_FALLBACK, NATIVE_ROOT):   # current results win over preserved ones
        for cluster, root in CLUSTERS.items():
            text = ssh(cluster, f"python3 - <<'PY'\n{DUMP.format(root=root, sub=sub)}\nPY")
            for line in reversed(text.splitlines()):
                if line.strip().startswith("["):
                    for r in json.loads(line):
                        out[(r[0], r[1], r[2], r[3])] = r
                    break
    return out


def main() -> int:
    pts = json.loads((DATA / "points.json").read_text())["points"]
    anchors = json.loads((DATA / "anchors.json").read_text())
    nat = native_rows()

    deposit = {}
    for p in pts:
        deposit[(p["tsa"], p["mode"], p["bird"], round(p["fraction"], 2))] = p

    def M_of(tsa: str, mode: str, bird: str) -> float | None:
        block = anchors.get(tsa, {}).get(f"{mode}.{bird}")
        return float(block["M"]) if block else None

    curves = []
    for tsa in TSAS:
        keys = sorted(anchors.get(tsa, {}).keys(), key=lambda k: (k.split(".")[0], k.split(".")[1]))
        for key in keys:
            mode, bird = key.split(".", 1)
            if mode != "aspatial":
                continue      # one curve per indicator; series carry the mode
            series = {}
            M_by_mode = {m: M_of(tsa, m, bird) for m in ("aspatial", "spatial")}
            if not all(M_by_mode.values()):
                continue
            # each mode is expressed against its own attainable maximum, the campaign's
            # own convention for matched relative attainment
            for m in ("aspatial", "spatial"):
                M = M_by_mode[m]
                rows = []
                for f in (0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
                    p = deposit.get((tsa, m, bird, round(f, 2)))
                    if not p or not p.get("bird_p20"):
                        continue
                    rows.append({"harvest": round(float(p["harvest_M_m3_yr"]), 6),
                                 "relative": round(float(p["bird_p20"]) / M, 4),
                                 "target": round(f, 2)})
                rows.sort(key=lambda r: r["harvest"])
                series[m] = rows
            rows = []
            M = M_by_mode["spatial"]
            for f in (0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
                r = nat.get((tsa, "spatial", bird, round(f, 2)))
                if not r or not r[4]:
                    continue
                # rungs more than 5 % below the floor are rejected schedules (being re-run);
                # plotting them would draw a flat ceiling line that looks like a result
                eps = deposit.get((tsa, "spatial", bird, round(f, 2)), {}).get("epsilon")
                if eps and (float(r[4]) - eps) / eps * 100 < -5:
                    continue
                rows.append({"harvest": round(float(r[5]), 6),
                             "relative": round(float(r[4]) / M, 4),
                             "target": round(f, 2)})
            rows.sort(key=lambda r: r["harvest"])
            if rows:
                series["spatial_native"] = rows
            if not any(series.values()):
                continue
            curves.append({
                "tsa": tsa, "indicator": bird, "label": LABEL.get(bird, bird.upper()),
                "kind": "guild" if bird in GUILDS else "species",
                "status": "converged", "baseline": f"own attainable maximum (aspatial {M_by_mode['aspatial']:,.0f}, spatial {M_by_mode['spatial']:,.0f})",
                "note": "Deposit curves from points.json; spatial_native from the native-AF sweep.",
                "modes": series,
            })

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "corrected campaign + native-AF sweep",
        "baseline": "period-20 abundance as a percentage of the attainable maximum M",
        "curves": curves,
        "guild_frontier": [], "guild_response": [], "points": [], "seeds": [], "impact": [],
        "verdict": {
            "rule": "matched ladder position f; abundance relative to each indicator's attainable maximum",
            "result": f"{len(curves)} indicator curves across five TSAs, with a third series for the native spatial AF",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, separators=(",", ":")))
    n_nat = sum(1 for c in curves if c["modes"].get("spatial_native"))
    print(f"wrote {OUT}: {len(curves)} curves, {n_nat} with a native series, "
          f"{OUT.stat().st_size/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
