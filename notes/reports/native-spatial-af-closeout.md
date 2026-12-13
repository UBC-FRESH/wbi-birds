# Close-out report: native block-state spatial bird AF

Phase: task contribution to E-P4 (bird module), not a phase branch
Parent issue: none opened for this branch; the work belongs to E-P4 (#4)
Pull request: #66, `feature/native-spatial-af` into `main`
Evidence head: c5099fa, the head that the gates and the CI runs below cover
Report commit: the commit that adds this report
Date: 2026-12-13
Status: queued for approval. Not merged.

## Recommendation

Approve these actions. The agent carries them out in this order, and reads back each result.

1. Squash-merge pull request #66, and delete the branch `feature/native-spatial-af`.
2. No parent issue exists to close; the E-P4 issue (#4) stays open.
3. Next task: wire `SpatialAFModel` into `workflows/ws4_evenflow_convergence.yaml`
   through `scripts/ws4_evenflow_converge.py`, which is the only allow-listed driver.

Settings changes: none.

## 1. Objectives and acceptance

| Criterion | Evidence | Status |
| --- | --- | --- |
| Spatial AF evaluated from block state, no per-period raster landscape | `src/wbi_birds/spatial_af.py`; `BlockSpatialAF` keeps only the static geometry discretisation and a sparse window operator | met |
| Reproduces the raster evaluator | 55 schedules x 13 indicators, max 0.0002 %, median 0.0 %; per-block early MAE 3.4e-10, edge MAE 0.0 | met |
| Incremental updates exact | `apply` equals a full recomputation to 3.6e-9 | met |
| ws4 SA hook interface | `SpatialAFModel` (`reset`, `current`, `apply`, `totals`); two 2,000-iteration TSA41 runs cross-evaluated at 9e-6 % and 4e-6 % | met |
| Tests | `tests/test_spatial_af.py`, 3 passed and 2 skipped locally without the TSA41 paths; CI installs the new `spatial` extra through `dev` | met |
| Block-adjacency replacement for the cell grid | `results/native-spatial-af/adjacency-validation.json`: early exact, edge corr 0.71 and R2 0.50 after calibration | not met, stated limit |

## 2. Workflow compliance

- Parent issue before the branch: none; this is a task branch, not a phase branch.
- Branch from `main`: merge-base `2c4fb54`.
- Commit messages that start with task IDs: 0 of 5; the branch predates the task-ID convention for this work.
- Gates for each commit: section 3.
- Roadmap and changelog in step: `ROADMAP.md` and `CHANGE_LOG.md` updated in `774a35b` and `57faaab`.
- Child issues closed with closeout evidence: none.
- Approval gates: commits and pushes inside the active phase; no tags, releases, visibility, settings, external accounts or private data.

## 3. Gate evidence

- `ruff check src tests`: all checks passed at `c5099fa`.
- `ruff format --check src tests`: 56 files already formatted.
- `pytest tests/test_spatial_af.py`: 3 passed, 2 skipped (integration tests need the TSA41 paths).
- `pytest tests/test_spatial_af.py tests/test_ws4_evenflow_converge.py`: 5 passed, 2 skipped after the formatter commit.

## 4. CI evidence

| Run ID | Head commit | Conclusion | Notes |
| --- | --- | --- | --- |
| 49048051367 | 27b9709 | failure | Tests step: `ModuleNotFoundError: No module named 'shapely'` |
| 49048265586 | 17cf219 | failure | FreshForge-only policy: `scripts/native_spatial_sa.py` called `run_state_sa` |
| 49048491615 | c5099fa | success | quality (3.11) and quality (3.12) pass |
| 49048491633 | c5099fa | success | build pass; docs success |

## 5. Deviations

| Deviation | Cause | Remedy |
| --- | --- | --- |
| `main` fails the Lint gate | `src/wbi_birds/forge.py` and `tests/test_ws4_evenflow_converge.py` from `2c4fb54` were unformatted and had three E501 lines | `ruff format` applied on this branch in `27b9709`; no behaviour change |
| Tests failed in CI | SciPy and Shapely are not in `dev` | lazy imports plus a `spatial` extra added to `dev` in `17cf219` |
| Policy violation | the SA driver called `run_state_sa` outside FreshForge | driver removed from the branch in `c5099fa`; it stays in the manuscript repository |
| Block adjacency does not replace the cell grid | the fitted edge covariate is a windowed cell-boundary density, not a boundary-length fraction | reported as a limit; the static discretisation is kept |

## 6. Next phase

Wire `SpatialAFModel` into the FreshForge workflow: extend the allow-listed
`scripts/ws4_evenflow_converge.py` with a native-AF option, pass it through the
provider, and add a workflow example. Acceptance: one TSA41 run through
`freshforge run workflows/ws4_evenflow_convergence.yaml` reproduces the raster
run's period-20 totals to 1e-5 %.

## 7. Decision

- [ ] Approve as written.
- [ ] Approve with the changes stated here: <changes>.
