# Innodata Coding Task Factory

A local repository-intelligence and coding-benchmark factory targeting `pallets/click` (version `8.5.1`, baseline commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## 1. Project Overview

The project consists of:
- **Phase 1 (Repository Intelligence & Feature Discovery)** via `main.py`: AST analysis, dependency graph, test analysis, coverage analysis, Git history, feature candidate discovery, feasibility filtering, and duplicate detection.
- **Phase 2 (Specifications & Reference Solution Validation)** via `src/phase2/pipeline.py`: Generates `task_spec.json`, `PROMPT.md`, and `regression_manifest.json` under `tasks/`, and validates reference patches against red/green feature tests, upstream regression tests, and the full baseline suite.
- **Harbor Task Packages** (`harbor_tasks/`): Five Docker-based Harbor 0.25.x benchmark tasks (`FEAT-001` through `FEAT-005`) with `fail_to_pass.json`, `pass_to_pass.json`, and `tests/test.sh`.
- **Local Testing Dashboard** (`app.py`): An optional Streamlit UI for running and inspecting the pipeline locally without modifying CLI behavior.

## 2. Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For Harbor task validation, install Harbor `0.25.x` and ensure Docker is running:

```bash
pip install "harbor>=0.25.0,<0.26.0"
docker info
```

## 3. Click Repository Setup

Clone `pallets/click` and check out the exact baseline commit:

```bash
git clone https://github.com/pallets/click.git repository/click
git -C repository/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

## 4. CLI Execution Commands (Phase 1)

Run the full Repository Intelligence pipeline:

```bash
python main.py --repo repository/click --data-dir data
```

Reuse existing coverage output:

```bash
python main.py --repo repository/click --data-dir data --skip-coverage
```

## 5. Phase 2 Execution Commands

Generate task specifications, prompts, and regression manifests under `tasks/`:

```bash
python -m src.phase2.pipeline --mode specs --repo repository/click --data-dir data --tasks-dir tasks
```

Validate reference solutions against the baseline worktree:

```bash
python -m src.phase2.pipeline --mode validate --repo repository/click --data-dir data --tasks-dir tasks
```

## 6. UI Launch Command

Start the local Streamlit testing dashboard:

```bash
streamlit run app.py
```

## 7. Dashboard Sections

1. **Repository Configuration**: Verifies `repository/click` against the expected baseline commit (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) using `main.verify_baseline()`.
2. **Project Tests**: Runs `python -m pytest -q` and displays the command, return code, and full output.
3. **Repository Intelligence**: Runs `main.run_pipeline()` after warning if the target `data/` directory already contains files, displaying summary metrics and generated JSON file paths.
4. **Task Specification Generation**: Runs `src.phase2.pipeline.run_specs_stage()` to generate `task_spec.json`, `PROMPT.md`, and `regression_manifest.json` (does not generate full Harbor task packages).
5. **Reference Solution Validation**: Runs `src.phase2.pipeline.run_validation_stage()` for selected `FEAT-001`–`FEAT-005` tasks and displays red/green feature, regression, and full-suite results.
6. **Harbor Task Validation**: Checks Harbor CLI and Docker availability, then runs a single `NOP` or `ORACLE` validation into a unique `results/ui-runs/` directory with `--no-delete -y`.
7. **Results Dashboard**: Scans `results/` for Harbor `result.json` and `verifier/test-stdout.txt` files, distinguishing reward verification, feature test verification, regression test verification, environment errors, and `Not Run`.
