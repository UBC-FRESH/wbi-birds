## 2026-11-22 — Guild frontier: continue past infeasible 100% points

- `scripts/guild_frontier.py`: a failed e-constraint point no longer aborts the whole
  frontier. The point is recorded as infeasible and the CSV is still written from the
  successful points. The first mature-conifer run lost its 1.00 point to a transient failure
  under load and discarded the whole curve; the point is feasible (0.405 aspatial /
  0.519 spatial) and was re-run.
- Added `--reuse` so a resumed run can assemble from existing point CSVs.
- TSA41 frontiers re-run on the corrected guild accounts; 0.80-0.99 retained, 1.00 reported
  infeasible.

## 2026-11-22 — Prime runners refuse to overwrite; campaign runner is idempotent

- `scripts/prime_until_converged.py` and `scripts/multistart_prime.py` refuse to overwrite an
  existing `--out` unless `--force`. A cancelled convergence run was about to replace the
  staged primes used by the completed five-TSA campaign.
- Rung and multistart work directories now live under the output parent, not `/tmp/opencode`,
  so a server restart does not discard the intermediate schedules.
- `campaigns/.../dual/run-campaign-parallel.sh` skips a point CSV that already has both modes
  and both attainments; the 40/40 campaign completes as a no-op instead of rerunning.

## 2026-12-08 — Native spatial AF from block state

- New `wbi_birds.spatial_af`: `BlockSpatialAF` evaluates the spatial-local landbird AF from the
  block age vector instead of a per-period raster landscape. The only static object is the 250 m
  geometry discretisation; `early_b` and `edge_b` are sparse matvecs through a window operator
  `V[b, c]` built from the polygon rasterisation. `reset(ages)` caches values; `apply({block: age})`
  updates only the changed cells, a one-cell boundary halo and the affected rows of `V`.
- `SpatialAFModel` implements the ws4 SA hook (`reset`, `current`, `apply` with harvest years,
  `totals`). `scripts/native_spatial_sa.py` drives a TSA41 run with it; `scripts/compare_native_raster_sa.py`
  evaluates both saved schedules with both implementations.
- Verification: 55 TSA41/other level-sweep schedules x 13 indicators match the deposited raster
  results to 0.0002% max (median 0.0%); per-block early/edge MAE 3.4e-10/0.0; incremental updates
  equal a full recomputation to 3.6e-9. Two 2,000-iteration TSA41 SA runs (seed 42) evaluated
  cross-model: native schedule max |error| 9e-6%, raster schedule 4e-6%.
  `results/native-spatial-af/verification.json`.
- Tests: `tests/test_spatial_af.py` (window operator vs `uniform_filter`, boundary rule, class
  thresholds; gated TSA41 totals, incremental and adapter checks; env:
  `WBI_TSA41_DATASET`, `WBI_TSA41_GEOMETRY`, `WBI_SPATIAL_FITS`, `WBI_TSA41_SCHEDULE`).
- Not yet the default campaign path; the raster evaluator remains for the existing runs.

 00067be (Add the native block-state spatial bird AF)
