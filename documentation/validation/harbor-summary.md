# Harbor Validation Summary

## 1. Project and Baseline Information

- **Target repository**: `pallets/click`
- **Baseline version**: `8.5.1`
- **Baseline commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Harbor version**: `0.25.0`
- **Test environment**: Docker (`python:3.12-slim`)

## 2. Project-Level Tests

- **Previous baseline** (`documentation/validation/project-tests.txt`): `28 passed in 3.53s`
- **Current run** (`.venv/bin/python -m pytest -q`, after Phase 2 `FEAT-005` identity mapping fix and new unit test): `29 passed in 3.91s`

## 3. Previously Recorded Validation vs. New Harbor Validation

- **Previously recorded Phase 2 validation** (`tasks/phase2_summary.json` and `tasks/FEAT-00*/validation_report.json`): Verified all five tasks (`FEAT-001` through `FEAT-005`) against the Click worktree, recording red-phase feature failures, green-phase feature passes, upstream regression passes, and full-suite green counts (`2353`–`2360` passed, `108` skipped, `31000` deselected, `1` xfailed).
- **Previously recorded Harbor runs** (`results/feat-00*-{nop,oracle}/`): Recorded `0.0` for NOP and `1.0` for Oracle with `0` Harbor exceptions, but `FEAT-001` through `FEAT-004` only executed feature tests (no `fail_to_pass.json`/`pass_to_pass.json` manifests or regression runs in `test.sh`).
- **New Harbor task-package validation** (`results/final-validation/`): Executed after adding `fail_to_pass.json` and `pass_to_pass.json` manifests for `FEAT-001`–`FEAT-004` and updating all `tests/test.sh` runners to execute both feature tests and upstream regression tests separately.

## 4. Final Harbor Validation Matrix (`results/final-validation/`)

| Task | Feature Tests (fail_to_pass) | Regression Tests (pass_to_pass) | NOP Feature / Regress | NOP Reward | Oracle Feature / Regress | Oracle Reward | Harbor Exceptions | Final Status |
|---|---|---|---|---:|---|---:|---:|---|
| `FEAT-001` (`feat-001-choice-suggestions`) | 7 | 10 node IDs (26 pytest cases) | 7 failed / 26 passed | `0.0` | 7 passed / 26 passed | `1.0` | 0 | PASS |
| `FEAT-002` (`feat-002-group-aliases`) | 10 | 18 node IDs (30 pytest cases) | 10 failed / 30 passed | `0.0` | 10 passed / 30 passed | `1.0` | 0 | PASS |
| `FEAT-003` (`feat-003-progressbar-rate`) | 6 | 7 node IDs (27 pytest cases) | 6 failed / 27 passed | `0.0` | 6 passed / 27 passed | `1.0` | 0 | PASS |
| `FEAT-004` (`feat-004`) | 8 | 5 node IDs (21 pytest cases) | 8 failed / 21 passed | `0.0` | 8 passed / 21 passed | `1.0` | 0 | PASS |
| `FEAT-005` (`feat-005-new-feature`) | 3 | 6 node IDs (11 pytest cases) | 3 failed / 11 passed | `0.0` | 3 passed / 11 passed | `1.0` | 0 | PASS |

## 5. Result Folder Paths

### New Final Validation Runs (`results/final-validation/`)

- **FEAT-001 NOP**: `results/final-validation/feat-001-nop/2026-12-06__16-07-31/`
- **FEAT-001 Oracle**: `results/final-validation/feat-001-oracle/2026-12-06__16-10-46/`
- **FEAT-002 NOP**: `results/final-validation/feat-002-nop/2026-12-06__16-11-05/`
- **FEAT-002 Oracle**: `results/final-validation/feat-002-oracle/2026-12-06__16-11-22/`
- **FEAT-003 NOP**: `results/final-validation/feat-003-nop/2026-12-06__16-11-39/`
- **FEAT-003 Oracle**: `results/final-validation/feat-003-oracle/2026-12-06__16-11-55/`
- **FEAT-004 NOP**: `results/final-validation/feat-004-nop/2026-12-06__16-12-12/`
- **FEAT-004 Oracle**: `results/final-validation/feat-004-oracle/2026-12-06__16-12-28/`
- **FEAT-005 NOP**: `results/final-validation/feat-005-nop/2026-12-06__16-12-44/`
- **FEAT-005 Oracle**: `results/final-validation/feat-005-oracle/2026-12-06__16-13-01/`

### Preserved Prior Harbor Runs

- `results/feat-001-nop/`, `results/feat-001-oracle/`
- `results/feat-002-nop/`, `results/feat-002-oracle/`
- `results/feat-003-nop/`, `results/feat-003-oracle/`
- `results/feat-004-nop/`, `results/feat-004-oracle/`
- `results/feat-005-nop/`, `results/feat-005-oracle/`

## 6. Task-by-Task Final Status

1. **FEAT-001 (Choice close-match suggestions)**: **PASS** — NOP fails all 7 feature tests and passes all 26 regression cases (`reward=0.0`); Oracle passes all 7 feature tests and all 26 regression cases (`reward=1.0`); 0 exceptions.
2. **FEAT-002 (Group command aliases)**: **PASS** — NOP fails all 10 feature tests and passes all 30 regression cases (`reward=0.0`); Oracle passes all 10 feature tests and all 30 regression cases (`reward=1.0`); 0 exceptions.
3. **FEAT-003 (ProgressBar throughput rate)**: **PASS** — NOP fails all 6 feature tests and passes all 27 regression cases (`reward=0.0`); Oracle passes all 6 feature tests and all 27 regression cases (`reward=1.0`); 0 exceptions.
4. **FEAT-004 (DateTime timezone support)**: **PASS** — NOP fails all 8 feature tests and passes all 21 regression cases (`reward=0.0`); Oracle passes all 8 feature tests and all 21 regression cases (`reward=1.0`); 0 exceptions.
5. **FEAT-005 (HelpFormatter ordering and JSON export)**: **PASS** — NOP fails all 3 feature tests and passes all 11 regression cases (`reward=0.0`); Oracle passes all 3 feature tests and all 11 regression cases (`reward=1.0`); 0 exceptions.
