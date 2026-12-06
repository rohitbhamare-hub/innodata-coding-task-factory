"""Streamlit local testing dashboard for Coding Task Factory."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from main import DEFAULT_BASELINE_COMMIT
from ui.adapter import (
    ALL_TASK_IDS,
    HARBOR_TASKS,
    check_harbor_prerequisites,
    check_repository_status,
    generate_task_specifications,
    list_existing_data_files,
    load_harbor_results,
    run_harbor_validation,
    run_phase2_validation,
    run_project_tests,
    run_repository_analysis,
)

st.set_page_config(
    page_title="Coding Task Factory — Testing Dashboard",
    layout="wide",
)

st.title("Coding Task Factory — Testing Dashboard")

with st.sidebar:
    st.header("Navigation")
    section_choice = st.radio(
        "Jump to section",
        [
            "All Sections",
            "1. Repository Configuration",
            "2. Project Tests",
            "3. Repository Intelligence",
            "4. Task Specification Generation",
            "5. Reference Solution Validation",
            "6. Harbor Task Validation",
            "7. Results Dashboard",
        ],
    )
    st.divider()
    st.caption("Local developer testing tool. No cloud services or API keys required.")

if "repo_path" not in st.session_state:
    st.session_state["repo_path"] = "repository/click"
if "expected_commit" not in st.session_state:
    st.session_state["expected_commit"] = DEFAULT_BASELINE_COMMIT
if "data_dir" not in st.session_state:
    st.session_state["data_dir"] = "data"

# Top summary banner
col1, col2, col3, col4 = st.columns(4)
col1.metric("Project", "Coding Task Factory")
col2.metric("Repository", "pallets/click")
col3.metric("Expected Commit", DEFAULT_BASELINE_COMMIT[:10])
col4.metric("Current Repo Path", st.session_state["repo_path"])


def _show(name: str) -> bool:
    return section_choice == "All Sections" or section_choice == name


# ---------------------------------------------------------------------------
# SECTION 1: REPOSITORY CONFIGURATION
# ---------------------------------------------------------------------------
if _show("1. Repository Configuration"):
    st.header("1. Repository Configuration")
    c1, c2, c3 = st.columns(3)
    repo_path = c1.text_input("Repository path", key="repo_path")
    expected_commit = c2.text_input("Expected commit", key="expected_commit")
    data_dir = c3.text_input("Data output directory", key="data_dir")

    if st.button("VERIFY REPOSITORY"):
        status = check_repository_status(repo_path, expected_commit)
        st.session_state["repo_status"] = status

    status = st.session_state.get("repo_status")
    if status:
        if status["verified"]:
            st.success("Repository verified against expected baseline commit.")
        else:
            st.error(f"Repository verification failed: {status['error']}")

        m1, m2, m3 = st.columns(3)
        m1.write(f"**Repository found:** {'Yes' if status['exists'] else 'Missing'}")
        m1.write(f"**Git repository:** {'Yes' if status['is_git'] else 'No'}")
        m2.write(f"**src/ exists:** {'Yes' if status['has_src'] else 'No'}")
        m2.write(f"**tests/ exists:** {'Yes' if status['has_tests'] else 'No'}")
        m3.write(f"**Commit match:** {'Yes' if status['commit_match'] else 'No'}")
        m3.write(f"**Describe:** `{status['describe'] or 'N/A'}`")

        st.code(
            f"Actual commit:   {status['actual_commit'] or 'N/A'}\n"
            f"Expected commit: {status['expected_commit'] or 'N/A'}",
            language="text",
        )

        if not status["exists"] or not status["commit_match"]:
            st.info(
                "To set up the Click baseline repository locally:\n\n"
                "```bash\n"
                "git clone https://github.com/pallets/click.git repository/click\n"
                f"git -C repository/click checkout {DEFAULT_BASELINE_COMMIT}\n"
                "```"
            )

# ---------------------------------------------------------------------------
# SECTION 2: PROJECT TESTS
# ---------------------------------------------------------------------------
if _show("2. Project Tests"):
    st.header("2. Project Tests")
    if st.button("RUN PROJECT TESTS"):
        with st.spinner("Running python -m pytest -q..."):
            st.session_state["project_test_res"] = run_project_tests()

    test_res = st.session_state.get("project_test_res")
    if test_res:
        if test_res["passed"]:
            st.success(f"PASSED (return code {test_res['returncode']})")
        else:
            st.error(f"FAILED (return code {test_res['returncode']})")
        st.write(f"**Command:** `{test_res['command']}`")
        with st.expander("Project Test Output", expanded=not test_res["passed"]):
            st.code(test_res["output"] or "<no output>", language="text")

# ---------------------------------------------------------------------------
# SECTION 3: REPOSITORY INTELLIGENCE PIPELINE
# ---------------------------------------------------------------------------
if _show("3. Repository Intelligence"):
    st.header("3. Repository Intelligence")
    data_dir_val = st.session_state["data_dir"]
    existing_files = list_existing_data_files(data_dir_val)
    confirm_overwrite = True
    if existing_files:
        st.warning(
            f"Output directory `{data_dir_val}` already contains {len(existing_files)} file(s). "
            "Re-running Repository Analysis will overwrite existing Phase 1 JSON artifacts in that folder."
        )
        confirm_overwrite = st.checkbox(
            "I understand and want to overwrite existing files in this data directory",
            value=False,
            key="confirm_data_overwrite",
        )
    skip_cov = st.checkbox(
        "Reuse existing coverage_analysis.json (--skip-coverage)",
        value=False,
        key="skip_cov_chk",
    )

    if st.button("RUN REPOSITORY ANALYSIS", disabled=bool(existing_files and not confirm_overwrite)):
        with st.spinner("Running Repository Intelligence pipeline..."):
            st.session_state["pipeline_res"] = run_repository_analysis(
                repo_root=st.session_state["repo_path"],
                data_dir=data_dir_val,
                expected_commit=st.session_state["expected_commit"],
                skip_coverage=skip_cov,
            )

    pipe_res = st.session_state.get("pipeline_res")
    if pipe_res:
        if pipe_res["success"]:
            st.success("Repository Intelligence pipeline completed successfully.")
            s = pipe_res["summary"]
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Parsed Source Files", str(s.get("parsed_files", "N/A")))
            r1.metric("Classes / Functions", f"{s.get('classes', 0)} / {s.get('functions', 0)}")
            r2.metric(
                "Internal Dependencies",
                f"{s.get('internal_modules', 0)} mods / {s.get('internal_edges', 0)} edges",
            )
            r2.metric(
                "Test Suite",
                f"{s.get('test_files', 0)} files / {s.get('test_functions', 0)} funcs",
            )
            r3.metric("Coverage %", f"{s.get('coverage_percent', 'N/A')}%")
            r3.metric(
                "Git History",
                f"{s.get('commits_inspected', 0)} commits / {s.get('active_source_modules', 0)} mods",
            )
            r4.metric("Discovered Candidates", s.get("discovered_candidates", 0))
            r4.metric(
                "Approved / Removed / Final",
                f"{s.get('approved_features', 0)} / {s.get('duplicates_removed', 0)} / {s.get('final_unique_features', 0)}",
            )

            if s.get("final_feature_list"):
                st.subheader("Final Unique Approved Features")
                st.table(s["final_feature_list"])

            st.subheader("Produced JSON Files")
            for fname, fpath in sorted(s.get("files", {}).items()):
                st.write(f"- `{fname}`: `{fpath}`")
        else:
            st.error(f"Pipeline failed: {pipe_res['error']}")

        with st.expander("Pipeline Terminal Output", expanded=not pipe_res["success"]):
            combined_out = "\n".join(
                p for p in (pipe_res.get("stdout", ""), pipe_res.get("stderr", "")) if p
            )
            st.code(combined_out or "<no output>", language="text")

# ---------------------------------------------------------------------------
# SECTION 4: PHASE 2 SPECIFICATION GENERATION
# ---------------------------------------------------------------------------
if _show("4. Task Specification Generation"):
    st.header("4. Task Specification Generation")
    st.info(
        "This stage generates `task_spec.json`, `PROMPT.md`, and `regression_manifest.json` under `tasks/`. "
        "It does not automatically generate complete Harbor task packages."
    )
    tasks_dir_input = st.text_input("Tasks directory", value="tasks", key="tasks_dir_specs")

    if st.button("GENERATE TASK SPECIFICATIONS"):
        with st.spinner("Generating Phase 2 specifications and regression manifests..."):
            st.session_state["specs_res"] = generate_task_specifications(
                repo_root=st.session_state["repo_path"],
                data_dir=st.session_state["data_dir"],
                tasks_root=tasks_dir_input,
            )

    specs_res = st.session_state.get("specs_res")
    if specs_res:
        if specs_res["success"]:
            data = specs_res["result"]
            gen_specs = data.get("generated_specs", {})
            reg_manifests = data.get("regression_manifests", {})
            st.success(f"Generated specifications for {len(gen_specs)} task(s).")
            st.write(f"**Generated task IDs:** {', '.join(gen_specs.keys())}")
            rows = []
            for tid, paths in gen_specs.items():
                rows.append(
                    {
                        "Task ID": tid,
                        "task_spec.json": paths.get("task_spec", ""),
                        "PROMPT.md": paths.get("prompt", ""),
                        "regression_manifest.json": reg_manifests.get(tid, ""),
                    }
                )
            st.table(rows)
        else:
            st.error(f"Specification generation failed: {specs_res['error']}")

# ---------------------------------------------------------------------------
# SECTION 5: PHASE 2 VALIDATION
# ---------------------------------------------------------------------------
if _show("5. Reference Solution Validation"):
    st.header("5. Reference Solution Validation")
    selected_tasks = st.multiselect(
        "Select tasks to validate",
        options=ALL_TASK_IDS,
        default=ALL_TASK_IDS,
    )
    run_full_suite = st.checkbox("Run full baseline suite", value=True)

    if st.button("RUN PHASE 2 VALIDATION"):
        with st.spinner("Running Phase 2 reference-solution validation (this may take a while)..."):
            st.session_state["p2_val_res"] = run_phase2_validation(
                task_ids=selected_tasks,
                repo_root=st.session_state["repo_path"],
                data_dir=st.session_state["data_dir"],
                run_full_baseline_check=run_full_suite,
            )

    p2_res = st.session_state.get("p2_val_res")
    if p2_res:
        if p2_res["success"]:
            summary = p2_res["result"]
            if summary.get("all_passed"):
                st.success("All selected Phase 2 validations PASSED.")
            else:
                st.error("One or more Phase 2 validations FAILED.")

            val_rows = []
            for tid, rep in summary.get("reports", {}).items():
                checks = rep.get("checks", {})
                val_rows.append(
                    {
                        "Task ID": tid,
                        "Overall Status": rep.get("overall_status", "UNKNOWN"),
                        "Red Feature Failed": checks.get("red_feature_tests_failed"),
                        "Red Regression Passed": checks.get("red_upstream_regression_passed"),
                        "Green Feature Passed": checks.get("green_feature_tests_passed"),
                        "Green Regression Passed": checks.get("green_upstream_regression_passed"),
                        "Green Full Suite Passed": checks.get("green_full_suite_passed"),
                        "Report Path": str(Path("tasks") / tid / "validation_report.json"),
                    }
                )
            st.table(val_rows)
            st.write("Summary report: `tasks/phase2_summary.json`")
        else:
            st.error(f"Phase 2 validation failed: {p2_res['error']}")

# ---------------------------------------------------------------------------
# SECTION 6: HARBOR VALIDATION
# ---------------------------------------------------------------------------
if _show("6. Harbor Task Validation"):
    st.header("6. Harbor Task Validation")
    h_col1, h_col2 = st.columns(2)
    harbor_task_id = h_col1.selectbox("Select Harbor task", options=list(HARBOR_TASKS.keys()))
    harbor_task_path = HARBOR_TASKS[harbor_task_id]
    h_col1.caption(f"Task folder: `{harbor_task_path}`")
    harbor_agent = h_col2.radio("Select agent", options=["NOP", "ORACLE"], horizontal=True)

    prereq = check_harbor_prerequisites(harbor_task_path)
    p_col1, p_col2, p_col3, p_col4 = st.columns(4)
    p_col1.write(f"**Harbor CLI:** {'Installed' if prereq['harbor_installed'] else 'Missing'}")
    p_col2.write(f"**Docker:** {'Accessible' if prereq['docker_accessible'] else 'Unavailable'}")
    p_col3.write(f"**Task folder:** {'Found' if prereq['task_exists'] else 'Missing'}")
    p_col4.write(f"**task.toml:** {'Found' if prereq['task_toml_exists'] else 'Missing'}")

    if not prereq["docker_accessible"]:
        st.warning(f"Docker check: {prereq['docker_message']}")

    if st.button("RUN HARBOR VALIDATION", disabled=not prereq["ready"]):
        with st.spinner(f"Running Harbor validation for {harbor_task_id} ({harbor_agent})..."):
            st.session_state["harbor_run_res"] = run_harbor_validation(
                task_id=harbor_task_id,
                task_path=harbor_task_path,
                agent=harbor_agent,
            )

    h_res = st.session_state.get("harbor_run_res")
    if h_res:
        if h_res["success"]:
            st.success(f"Harbor command finished (return code {h_res['returncode']}).")
        else:
            st.error(f"Harbor command failed: {h_res['error']}")
        if h_res.get("command"):
            st.write(f"**Command:** `{h_res['command']}`")
        if h_res.get("results_dir"):
            st.write(f"**Results directory:** `{h_res['results_dir']}`")
        with st.expander("Harbor Execution Output", expanded=not h_res["success"]):
            out_txt = "\n".join(
                p for p in (h_res.get("stdout", ""), h_res.get("stderr", "")) if p
            )
            st.code(out_txt or "<no output>", language="text")

# ---------------------------------------------------------------------------
# SECTION 7: RESULTS DASHBOARD
# ---------------------------------------------------------------------------
if _show("7. Results Dashboard"):
    st.header("7. Results Dashboard")
    results_dir_input = st.text_input("Results directory to scan", value="results", key="results_scan_dir")
    rows = load_harbor_results(results_dir_input)
    if not rows:
        st.info("Not Run — no Harbor `result.json` files found in the selected directory.")
    else:
        st.dataframe(rows, use_container_width=True)
