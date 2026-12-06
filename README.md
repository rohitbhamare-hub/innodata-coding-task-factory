# Innodata Coding Task Factory

A local repository-intelligence and coding-benchmark factory targeting `pallets/click` (version `8.5.1`, baseline commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## 1. Project Overview

The project consists of:
- **Phase 1 (Repository Intelligence & Feature Discovery)** via `main.py`: AST analysis, dependency graph, test analysis, coverage analysis, Git history, feature candidate discovery, feasibility filtering, and duplicate detection.
- **Phase 2 (Specifications & Reference Solution Validation)** via `src/phase2/pipeline.py`: Generates `task_spec.json`, `PROMPT.md`, and `regression_manifest.json` under `tasks/`, and validates reference patches against red/green feature tests, upstream regression tests, and the full baseline suite.
- **Harbor Task Packages** (`harbor_tasks/`): Five Docker-based Harbor 0.25.x benchmark tasks (`FEAT-001` through `FEAT-005`) with `fail_to_pass.json`, `pass_to_pass.json`, and `tests/test.sh`.
- **Local Testing Dashboard** (`app.py`): An optional Streamlit UI for running and inspecting the pipeline locally without modifying CLI behavior.

## 2. First-Time Setup

1. Create and activate the virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install all project dependencies (including `harbor==0.25.*`, `streamlit`, `pytest`, and coverage tools):

```bash
pip install -r requirements.txt
```

3. Verify Harbor installation (or install/verify from the dashboard's **Setup** tab):

```bash
harbor --version
```

4. Install or open Docker Desktop, then verify the daemon is running:

```bash
docker info
```

5. Set up the Click baseline repository (`pallets/click` at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`). You can do this via the **SET UP / VERIFY CLICK REPOSITORY** button in the dashboard, or manually:

```bash
git clone https://github.com/pallets/click.git repository/click
git -C repository/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

6. Launch the Streamlit application:

```bash
streamlit run app.py
```

## 3. CLI Execution Commands (Phase 1)

Run the full Repository Intelligence pipeline:

```bash
python main.py --repo repository/click --data-dir data
```

Reuse existing coverage output:

```bash
python main.py --repo repository/click --data-dir data --skip-coverage
```

## 4. Phase 2 Execution Commands

Generate task specifications, prompts, and regression manifests under `tasks/`:

```bash
python -m src.phase2.pipeline --mode specs --repo repository/click --data-dir data --tasks-dir tasks
```

Validate reference solutions against the baseline worktree:

```bash
python -m src.phase2.pipeline --mode validate --repo repository/click --data-dir data --tasks-dir tasks
```

## 5. UI Launch Command

Start the local Streamlit testing dashboard:

```bash
streamlit run app.py
```

## 6. Dashboard Sections

1. **Setup**: Automatic Click repository setup/reuse (`ensure_click_repository()`), Harbor `0.25.x` detection/installation (`check_harbor_installation()` / `install_harbor()`), Docker status (`docker info`), and project-level `pytest` runner.
2. **Pipeline**: Run Phase 1 Repository Intelligence (`main.run_pipeline()`), Phase 2 Task Specification Generation (`run_specs_stage()`), and Phase 2 Reference Solution Validation (`run_validation_stage()`), with expandable advanced configuration.
3. **Harbor Validation**: Task selector (`FEAT-001`–`FEAT-005`), agent selector (`NOP` or `ORACLE`), prerequisite checks, and single **Run Validation** execution into `results/ui-runs/`.
4. **Results**: Summary table of Harbor `result.json` and `verifier/test-stdout.txt` outcomes distinguishing `Verified Pass`, `Failed`, `Env Error`, and `Not Run`.
