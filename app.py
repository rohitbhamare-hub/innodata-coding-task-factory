"""Streamlit local testing dashboard for Coding Task Factory."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from main import DEFAULT_BASELINE_COMMIT
from ui.adapter import (
    ALL_TASK_IDS,
    CLICK_REPO_PATH,
    HARBOR_TASKS,
    check_docker_status,
    check_harbor_installation,
    check_harbor_prerequisites,
    check_repository_status,
    ensure_click_repository,
    generate_task_specifications,
    install_harbor,
    list_existing_data_files,
    load_harbor_results,
    run_harbor_validation,
    run_phase2_validation,
    run_project_tests,
    run_repository_analysis,
)

st.set_page_config(
    page_title="Coding Task Factory",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Compact, responsive developer-utility styling
st.markdown(
    """
    <style>
    .block-container {
        max-width: 1120px;
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }
    .stApp, .stApp * {
        box-sizing: border-box;
    }
    [data-testid="stVerticalBlock"],
    [data-testid="column"],
    .element-container,
    .stMarkdown,
    .stAlert,
    .stCode,
    pre,
    code {
        min-width: 0;
        max-width: 100%;
        overflow-wrap: anywhere;
        word-break: break-word;
    }
    h1.ctf-title {
        font-size: 1.55rem;
        font-weight: 600;
        margin: 0 0 0.2rem 0;
        line-height: 1.25;
    }
    p.ctf-subtitle {
        font-size: 0.88rem;
        opacity: 0.78;
        margin: 0 0 1rem 0;
    }
    h2.ctf-section {
        font-size: 1.12rem;
        font-weight: 600;
        margin: 0.6rem 0 0.4rem 0;
        line-height: 1.3;
    }
    h3.ctf-sub {
        font-size: 0.96rem;
        font-weight: 600;
        margin: 0.4rem 0 0.25rem 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<h1 class="ctf-title">Coding Task Factory</h1>', unsafe_allow_html=True)
st.markdown(
    '<p class="ctf-subtitle">Local repository intelligence, task generation, and Harbor validation dashboard.</p>',
    unsafe_allow_html=True,
)

if "repo_path" not in st.session_state:
    st.session_state["repo_path"] = CLICK_REPO_PATH
if "expected_commit" not in st.session_state:
    st.session_state["expected_commit"] = DEFAULT_BASELINE_COMMIT
if "data_dir" not in st.session_state:
    st.session_state["data_dir"] = "data"

tab_setup, tab_pipeline, tab_harbor, tab_results = st.tabs(
    ["Setup", "Pipeline", "Harbor Validation", "Results"]
)


# ---------------------------------------------------------------------------
# 1. SETUP
# ---------------------------------------------------------------------------
with tab_setup:
    st.markdown('<h2 class="ctf-section">Click Repository</h2>', unsafe_allow_html=True)

    if st.button("SET UP / VERIFY CLICK REPOSITORY", key="btn_setup_click"):
        with st.spinner("Checking / setting up Click repository..."):
            st.session_state["repo_setup_res"] = ensure_click_repository(
                repo_root=st.session_state["repo_path"],
                expected_commit=st.session_state["expected_commit"],
            )

    repo_res = st.session_state.get("repo_setup_res") or check_repository_status(
        st.session_state["repo_path"],
        st.session_state["expected_commit"],
    )

    if repo_res.get("ok") or (repo_res.get("verified") and repo_res.get("remote_match")):
        st.success(repo_res.get("message") or "Click repository verified and ready.")
    elif not repo_res.get("exists"):
        st.warning("Click repository not found locally. Click 'SET UP / VERIFY CLICK REPOSITORY' to clone it.")
    else:
        st.error(repo_res.get("error") or repo_res.get("message") or "Repository verification failed.")

    info_rows = [
        {"Field": "Repository Status", "Value": repo_res.get("status", "verified" if repo_res.get("verified") else "not_ready")},
        {"Field": "Local Path", "Value": repo_res.get("repo_path", CLICK_REPO_PATH)},
        {"Field": "Actual Commit", "Value": repo_res.get("actual_commit") or "N/A"},
        {"Field": "Expected Commit", "Value": repo_res.get("expected_commit") or DEFAULT_BASELINE_COMMIT},
        {"Field": "Working Tree Status", "Value": repo_res.get("working_tree_status", "N/A")},
    ]
    st.table(info_rows)

    if repo_res.get("changed_files"):
        with st.expander("Changed files in working tree", expanded=True):
            st.code("\n".join(repo_res["changed_files"]), language="text")

    if repo_res.get("can_checkout"):
        if st.button("Checkout Expected Baseline Commit", key="btn_checkout_commit"):
            with st.spinner("Checking out baseline commit..."):
                st.session_state["repo_setup_res"] = ensure_click_repository(
                    repo_root=st.session_state["repo_path"],
                    expected_commit=st.session_state["expected_commit"],
                    checkout_if_clean=True,
                )
            st.rerun()

    st.divider()
    st.markdown('<h2 class="ctf-section">Harbor & Docker Environment</h2>', unsafe_allow_html=True)

    col_h, col_d = st.columns(2)

    with col_h:
        st.markdown('<h3 class="ctf-sub">Harbor CLI (0.25.x)</h3>', unsafe_allow_html=True)
        if st.button("CHECK / INSTALL HARBOR", key="btn_check_harbor"):
            st.session_state["harbor_check_res"] = check_harbor_installation()
            st.session_state.pop("harbor_install_res", None)

        harbor_info = st.session_state.get("harbor_check_res") or check_harbor_installation()
        if harbor_info["compatible"]:
            st.success(f"Ready: Harbor `{harbor_info['version']}`")
        elif harbor_info["status"] == "missing":
            st.warning(harbor_info["message"])
        else:
            st.error(harbor_info["message"])

        st.caption(f"Python: `{harbor_info['python_executable']}`")
        if not harbor_info["compatible"]:
            if st.button("Install harbor==0.25.*", key="btn_install_harbor"):
                with st.spinner("Installing harbor==0.25.* in active Python environment..."):
                    install_res = install_harbor()
                    st.session_state["harbor_install_res"] = install_res
                    st.session_state["harbor_check_res"] = install_res["verification"]

        install_res = st.session_state.get("harbor_install_res")
        if install_res:
            if install_res["success"]:
                st.success(f"Installed and verified Harbor `{install_res['verification']['version']}`.")
            else:
                st.error(f"Harbor installation failed: {install_res['error']}")
            with st.expander("Harbor Installation Output", expanded=not install_res["success"]):
                out_txt = "\n".join(
                    p for p in (install_res.get("stdout", ""), install_res.get("stderr", "")) if p
                )
                st.code(out_txt or "<no output>", language="text")

    with col_d:
        st.markdown('<h3 class="ctf-sub">Docker</h3>', unsafe_allow_html=True)
        if st.button("Check Docker Status", key="btn_check_docker"):
            st.session_state["docker_check_res"] = check_docker_status()

        docker_info = st.session_state.get("docker_check_res") or check_docker_status()
        if docker_info["available"]:
            st.success("Docker available (daemon running).")
        elif docker_info["status"] == "unavailable":
            st.warning(docker_info["message"])
        else:
            st.error(f"Docker daemon not running: {docker_info['message']}")

    st.divider()
    st.markdown('<h2 class="ctf-section">Project Tests</h2>', unsafe_allow_html=True)
    if st.button("Run Project Tests", key="btn_run_pytest"):
        with st.spinner("Running python -m pytest -q..."):
            st.session_state["project_test_res"] = run_project_tests()

    test_res = st.session_state.get("project_test_res")
    if test_res:
        if test_res["passed"]:
            st.success(f"PASSED (exit code {test_res['returncode']})")
        else:
            st.error(f"FAILED (exit code {test_res['returncode']})")
        with st.expander("Project Test Output", expanded=not test_res["passed"]):
            st.code(test_res["output"] or "<no output>", language="text")


# ---------------------------------------------------------------------------
# 2. PIPELINE
# ---------------------------------------------------------------------------
with tab_pipeline:
    st.markdown('<h2 class="ctf-section">1. Repository Intelligence (Phase 1)</h2>', unsafe_allow_html=True)
    st.caption("Prerequisite: verified Click repository.")

    with st.expander("Advanced Configuration", expanded=False):
        c1, c2, c3 = st.columns(3)
        c1.text_input("Repository path", key="repo_path")
        c2.text_input("Expected commit", key="expected_commit")
        c3.text_input("Data output directory", key="data_dir")
        skip_cov = st.checkbox(
            "Reuse existing coverage_analysis.json (--skip-coverage)",
            value=False,
            key="skip_cov_chk",
        )

    data_dir_val = st.session_state["data_dir"]
    existing_files = list_existing_data_files(data_dir_val)
    confirm_overwrite = True
    if existing_files:
        st.warning(f"`{data_dir_val}` contains {len(existing_files)} existing file(s).")
        confirm_overwrite = st.checkbox(
            "Overwrite existing Phase 1 files",
            value=False,
            key="confirm_data_overwrite",
        )

    if st.button(
        "Run Repository Intelligence",
        key="btn_run_phase1",
        disabled=bool(existing_files and not confirm_overwrite),
    ):
        with st.spinner("Running Repository Intelligence pipeline..."):
            st.session_state["pipeline_res"] = run_repository_analysis(
                repo_root=st.session_state["repo_path"],
                data_dir=data_dir_val,
                expected_commit=st.session_state["expected_commit"],
                skip_coverage=st.session_state.get("skip_cov_chk", False),
            )

    pipe_res = st.session_state.get("pipeline_res")
    if pipe_res:
        if pipe_res["success"]:
            st.success("Repository Intelligence completed.")
            s = pipe_res["summary"]
            summary_rows = [
                {"Metric": "Parsed Source Files", "Value": str(s.get("parsed_files", "N/A"))},
                {"Metric": "Classes / Functions", "Value": f"{s.get('classes', 0)} / {s.get('functions', 0)}"},
                {"Metric": "Internal Modules / Edges", "Value": f"{s.get('internal_modules', 0)} / {s.get('internal_edges', 0)}"},
                {"Metric": "Test Files / Functions", "Value": f"{s.get('test_files', 0)} / {s.get('test_functions', 0)}"},
                {"Metric": "Coverage %", "Value": f"{s.get('coverage_percent', 'N/A')}%"},
                {"Metric": "Approved / Final Unique", "Value": f"{s.get('approved_features', 0)} / {s.get('final_unique_features', 0)}"},
            ]
            st.table(summary_rows)
            if s.get("final_feature_list"):
                with st.expander("Final Unique Approved Features", expanded=False):
                    st.table(s["final_feature_list"])
        else:
            st.error(f"Pipeline failed: {pipe_res['error']}")

        with st.expander("Pipeline Terminal Output", expanded=not pipe_res["success"]):
            combined_out = "\n".join(
                p for p in (pipe_res.get("stdout", ""), pipe_res.get("stderr", "")) if p
            )
            st.code(combined_out or "<no output>", language="text")

    st.divider()
    st.markdown('<h2 class="ctf-section">2. Task Specification Generation (Phase 2)</h2>', unsafe_allow_html=True)
    st.caption("Prerequisite: Phase 1 outputs in data directory.")

    with st.expander("Advanced Configuration", expanded=False):
        tasks_dir_input = st.text_input("Tasks directory", value="tasks", key="tasks_dir_specs")

    if st.button("Generate Task Specifications", key="btn_gen_specs"):
        with st.spinner("Generating task specifications and regression manifests..."):
            st.session_state["specs_res"] = generate_task_specifications(
                repo_root=st.session_state["repo_path"],
                data_dir=st.session_state["data_dir"],
                tasks_root=st.session_state.get("tasks_dir_specs", "tasks"),
            )

    specs_res = st.session_state.get("specs_res")
    if specs_res:
        if specs_res["success"]:
            data = specs_res["result"]
            gen_specs = data.get("generated_specs", {})
            reg_manifests = data.get("regression_manifests", {})
            st.success(f"Generated specifications for {len(gen_specs)} task(s).")
            rows = [
                {
                    "Task ID": tid,
                    "task_spec.json": paths.get("task_spec", ""),
                    "PROMPT.md": paths.get("prompt", ""),
                    "regression_manifest.json": reg_manifests.get(tid, ""),
                }
                for tid, paths in gen_specs.items()
            ]
            st.table(rows)
        else:
            st.error(f"Specification generation failed: {specs_res['error']}")

    st.divider()
    st.markdown('<h2 class="ctf-section">3. Reference Solution Validation (Phase 2)</h2>', unsafe_allow_html=True)
    st.caption("Prerequisite: verified Click repository and generated task specifications.")

    selected_tasks = st.multiselect(
        "Tasks to validate",
        options=ALL_TASK_IDS,
        default=ALL_TASK_IDS,
        key="p2_selected_tasks",
    )
    with st.expander("Advanced Configuration", expanded=False):
        run_full_suite = st.checkbox("Run full baseline suite", value=True, key="p2_full_suite")

    if st.button("Run Reference Validation", key="btn_run_p2_val"):
        with st.spinner("Running Phase 2 reference solution validation..."):
            st.session_state["p2_val_res"] = run_phase2_validation(
                task_ids=selected_tasks,
                repo_root=st.session_state["repo_path"],
                data_dir=st.session_state["data_dir"],
                run_full_baseline_check=st.session_state.get("p2_full_suite", True),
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
                        "Status": rep.get("overall_status", "UNKNOWN"),
                        "Red Feature Failed": checks.get("red_feature_tests_failed"),
                        "Red Regression Passed": checks.get("red_upstream_regression_passed"),
                        "Green Feature Passed": checks.get("green_feature_tests_passed"),
                        "Green Regression Passed": checks.get("green_upstream_regression_passed"),
                        "Green Full Suite": checks.get("green_full_suite_passed"),
                    }
                )
            st.table(val_rows)
        else:
            st.error(f"Phase 2 validation failed: {p2_res['error']}")


# ---------------------------------------------------------------------------
# 3. HARBOR VALIDATION
# ---------------------------------------------------------------------------
with tab_harbor:
    st.markdown('<h2 class="ctf-section">Harbor Task Validation</h2>', unsafe_allow_html=True)

    h_col1, h_col2 = st.columns(2)
    harbor_task_id = h_col1.selectbox(
        "Task",
        options=list(HARBOR_TASKS.keys()),
        key="harbor_task_select",
    )
    harbor_task_path = HARBOR_TASKS[harbor_task_id]
    harbor_agent = h_col2.radio(
        "Agent",
        options=["NOP", "ORACLE"],
        horizontal=True,
        key="harbor_agent_select",
    )

    prereq = check_harbor_prerequisites(
        harbor_task_path,
        repo_root=st.session_state["repo_path"],
    )

    prereq_rows = [
        {
            "Harbor 0.25.*": "Ready" if prereq["harbor_installed"] else prereq["harbor_status"],
            "Docker": "Available" if prereq["docker_accessible"] else prereq["docker_status"],
            "Click Repo": "Verified" if prereq["repo_verified"] else "Not Ready",
            "Task Dir": "Found" if prereq["task_exists"] else "Missing",
            "task.toml": "Found" if prereq["task_toml_exists"] else "Missing",
        }
    ]
    st.table(prereq_rows)

    if not prereq["ready"]:
        missing_msgs = []
        if not prereq["harbor_installed"]:
            missing_msgs.append(prereq["harbor_message"])
        if not prereq["docker_accessible"]:
            missing_msgs.append(f"Docker: {prereq['docker_message']}")
        if not prereq["repo_verified"]:
            missing_msgs.append(f"Click repository: {prereq['repo_error']}")
        if not prereq["task_exists"] or not prereq["task_toml_exists"]:
            missing_msgs.append(f"Task package missing or incomplete at `{harbor_task_path}`.")
        st.warning("Prerequisites missing: " + " | ".join(missing_msgs))

    if st.button("Run Validation", key="btn_run_harbor", disabled=not prereq["ready"]):
        with st.spinner(f"Running Harbor {harbor_agent} for {harbor_task_id}..."):
            st.session_state["harbor_run_res"] = run_harbor_validation(
                task_id=harbor_task_id,
                task_path=harbor_task_path,
                agent=harbor_agent,
                repo_root=st.session_state["repo_path"],
            )

    h_res = st.session_state.get("harbor_run_res")
    if h_res:
        if h_res["success"]:
            st.success(f"Harbor run finished (exit code {h_res['returncode']}).")
        else:
            st.error(f"Harbor run failed: {h_res['error']}")
        if h_res.get("results_dir"):
            st.write(f"**Result directory:** `{h_res['results_dir']}`")
        with st.expander("Harbor Execution Output", expanded=not h_res["success"]):
            if h_res.get("command"):
                st.code(h_res["command"], language="text")
            out_txt = "\n".join(
                p for p in (h_res.get("stdout", ""), h_res.get("stderr", "")) if p
            )
            st.code(out_txt or "<no output>", language="text")


# ---------------------------------------------------------------------------
# 4. RESULTS
# ---------------------------------------------------------------------------
with tab_results:
    st.markdown('<h2 class="ctf-section">Harbor Validation Results</h2>', unsafe_allow_html=True)

    with st.expander("Results Directory", expanded=False):
        results_dir_input = st.text_input("Directory to scan", value="results", key="results_scan_dir")

    scan_dir = st.session_state.get("results_scan_dir", "results")
    rows = load_harbor_results(scan_dir)

    if not rows:
        st.info("Not Run — no Harbor `result.json` files found.")
    else:
        display_rows = []
        pass_count = 0
        fail_count = 0
        err_count = 0
        for r in rows:
            agent = r["agent"]
            reward = r["reward"]
            env_err = r["environment_error"]

            if reward == "Not Run":
                status_label = "Not Run"
            elif env_err:
                status_label = "Env Error"
                err_count += 1
            elif (agent == "ORACLE" and reward == 1.0) or (agent == "NOP" and reward == 0.0):
                status_label = "Verified Pass"
                pass_count += 1
            else:
                status_label = "Failed"
                fail_count += 1

            display_rows.append(
                {
                    "Task": r["task_id"],
                    "Agent": agent,
                    "Status": status_label,
                    "NOP Reward": reward if agent == "NOP" else "-",
                    "Oracle Reward": reward if agent == "ORACLE" else "-",
                    "Exceptions": r["exceptions"],
                    "Feature Tests": r["feature_result"],
                    "Regression Tests": r["regression_result"],
                    "Result Path": r["result_path"],
                }
            )

        st.caption(
            f"Total runs: {len(display_rows)} | Verified Pass: {pass_count} | Failed: {fail_count} | Env Error: {err_count}"
        )
        st.dataframe(display_rows, use_container_width=True, hide_index=True)
