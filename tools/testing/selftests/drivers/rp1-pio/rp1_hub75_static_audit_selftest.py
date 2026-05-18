#!/usr/bin/env python3
"""Regression tests for rp1_hub75_static_audit.py parsing and drift checks."""

import tempfile
from pathlib import Path

import rp1_hub75_static_audit as audit


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def write(path: Path, text: str) -> None:
    path.write_text(text)


def render_candidate_lists(lists: dict[str, list[str]]) -> str:
    lines = []
    for list_name, items in lists.items():
        lines.append(f"{list_name} = [")
        lines.extend(f'    "{item}",' for item in items)
        lines.append("]")
        lines.append("")
    return "\n".join(lines)


def test_live_tree_passes_baseline_checks(root: Path) -> None:
    require(not audit.makefile_manifest_failures(root), "live tree manifest audit failed")
    require(
        not audit.measure_suite_candidate_failures(root),
        "live tree measure-suite audit failed",
    )


def test_live_tree_passes_extended_static_checks(root: Path) -> None:
    require(not audit.kconfig_metadata_failures(root), "live tree config metadata audit failed")
    require(not audit.si_matrix_profile_failures(root), "live tree si-matrix audit failed")
    require(not audit.archived_candidate_failures(root), "live tree archive audit failed")


def test_makefile_manifest_reports_missing_entry() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        missing = "rp1_hub75_static_audit_selftest.py"
        present = sorted((audit.REQUIRED_TEST_FILES | audit.audited_candidate_sources()) - {missing})
        write(root / "Makefile", "\n".join(present) + "\n")

        failures = audit.makefile_manifest_failures(root)

        require(len(failures) == 1, f"expected one manifest failure, got {failures!r}")
        require(missing in failures[0], f"missing manifest entry not reported: {failures!r}")


def test_makefile_manifest_reports_missing_candidate_source() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        missing = sorted(audit.audited_candidate_sources())[0]
        present = sorted((audit.REQUIRED_TEST_FILES | audit.audited_candidate_sources()) - {missing})
        write(root / "Makefile", "\n".join(present) + "\n")

        failures = audit.makefile_manifest_failures(root)

        require(len(failures) == 1, f"expected one manifest failure, got {failures!r}")
        require(missing in failures[0], f"missing candidate source not reported: {failures!r}")


def test_kconfig_metadata_reports_missing_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        failures = audit.kconfig_metadata_failures(root)

        require(len(failures) == 1, f"expected one config failure, got {failures!r}")
        require("missing kselftest kernel config metadata" in failures[0],
                f"missing config file not reported clearly: {failures!r}")


def test_kconfig_metadata_reports_missing_entry() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write(root / "config", "CONFIG_RP1_PIO=m\n")

        failures = audit.kconfig_metadata_failures(root)

        require(len(failures) == 1, f"expected one config failure, got {failures!r}")
        require("CONFIG_RP1_HUB75=m" in failures[0],
                f"missing config entry not reported clearly: {failures!r}")


def test_measure_suite_reports_unsupported_candidate() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bad_candidate = sorted(audit.UNSUPPORTED_MEASURE_SUITE_CANDIDATES)[0]
        lists = dict(audit.EXPECTED_MEASURE_SUITE_PROFILE_CANDIDATES)
        lists["ADDRSETUP_SIGNAL_CANDIDATES"] = [
            bad_candidate,
            "still-supported-candidate",
        ]
        write(
            root / "rp1_hub75_measure_suite.py",
            render_candidate_lists(lists),
        )

        failures = audit.measure_suite_candidate_failures(root)

        require(len(failures) == 1, f"expected one suite failure, got {failures!r}")
        require("ADDRSETUP_SIGNAL_CANDIDATES" in failures[0], f"list name missing: {failures!r}")
        require(bad_candidate in failures[0], f"candidate missing from failure: {failures!r}")


def test_measure_suite_reports_frontier_profile_drift() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        expected = audit.EXPECTED_MEASURE_SUITE_PROFILE_CANDIDATES["ROWHOLD_FRONTIER_CANDIDATES"]
        lists = dict(audit.EXPECTED_MEASURE_SUITE_PROFILE_CANDIDATES)
        lists["ROWHOLD_FRONTIER_CANDIDATES"] = expected[:-1]
        write(
            root / "rp1_hub75_measure_suite.py",
            render_candidate_lists(lists),
        )

        failures = audit.expected_profile_candidate_failures(
            root / "rp1_hub75_measure_suite.py",
            {"ROWHOLD_FRONTIER_CANDIDATES": expected},
        )

        require(len(failures) == 1, f"expected one profile drift failure, got {failures!r}")
        require("ROWHOLD_FRONTIER_CANDIDATES" in failures[0], f"list name missing: {failures!r}")


def test_si_matrix_reports_missing_frontier_profile() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write(root / "rp1_hub75_si_matrix.py", 'FAST_SI_CANDIDATES = ["alpha"]\n')

        failures = audit.expected_profile_candidate_failures(
            root / "rp1_hub75_si_matrix.py",
            {
                "BLANKHOLD_FRONTIER_CANDIDATES": audit.EXPECTED_SI_MATRIX_PROFILE_CANDIDATES[
                    "BLANKHOLD_FRONTIER_CANDIDATES"
                ]
            },
        )

        require(len(failures) == 1, f"expected one missing profile failure, got {failures!r}")
        require("missing profile candidate list BLANKHOLD_FRONTIER_CANDIDATES" in failures[0],
                f"missing profile failure not reported clearly: {failures!r}")


def test_si_matrix_reports_fast_si_profile_drift() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        expected = audit.EXPECTED_SI_MATRIX_PROFILE_CANDIDATES["FAST_SI_CANDIDATES"]
        lists = {"FAST_SI_CANDIDATES": expected[:-1]}
        write(
            root / "rp1_hub75_si_matrix.py",
            render_candidate_lists(lists),
        )

        failures = audit.expected_profile_candidate_failures(
            root / "rp1_hub75_si_matrix.py",
            {"FAST_SI_CANDIDATES": expected},
        )

        require(len(failures) == 1, f"expected one profile drift failure, got {failures!r}")
        require("FAST_SI_CANDIDATES" in failures[0], f"list name missing: {failures!r}")


def test_si_matrix_reports_promotion_profile_drift() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        expected = audit.EXPECTED_SI_MATRIX_PROFILE_CANDIDATES["PROMOTION_CANDIDATES"]
        lists = {"PROMOTION_CANDIDATES": expected[1:]}
        write(
            root / "rp1_hub75_si_matrix.py",
            render_candidate_lists(lists),
        )

        failures = audit.expected_profile_candidate_failures(
            root / "rp1_hub75_si_matrix.py",
            {"PROMOTION_CANDIDATES": expected},
        )

        require(len(failures) == 1, f"expected one profile drift failure, got {failures!r}")
        require("PROMOTION_CANDIDATES" in failures[0], f"list name missing: {failures!r}")


def test_archived_candidates_report_active_references() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archived_candidates = {
            "archived-alpha": "archive/alpha.s",
        }
        original_candidates = audit.ARCHIVED_CANDIDATES

        try:
            audit.ARCHIVED_CANDIDATES = archived_candidates
            first_name, first_source = next(iter(archived_candidates.items()))

            for archived_source in archived_candidates.values():
                archive_source_path = root / audit.ARCHIVE_DIR / archived_source
                archive_source_path.parent.mkdir(parents=True, exist_ok=True)
                write(archive_source_path, ".equ STATUS_MAGIC, 0x1\n")

            write(root / first_source, ".equ STATUS_MAGIC, 0x2\n")
            write(root / "Makefile", f"{first_source}\n")
            write(
                root / "rp1_hub75_run_candidate.sh",
                f"{first_name})\nbin=\"test.bin\"\n;;\n",
            )
            write(
                root / "rp1_hub75_measure_suite.py",
                render_candidate_lists({"PROMOTION_CANDIDATES": [first_name]}),
            )

            failures = audit.archived_candidate_failures(root)
        finally:
            audit.ARCHIVED_CANDIDATES = original_candidates

        require(len(failures) == 4, f"expected four archive failures, got {failures!r}")
        require(any("still exists in active root" in failure for failure in failures),
                f"active-root failure missing: {failures!r}")
        require(any("still in TEST_FILES" in failure for failure in failures),
                f"Makefile failure missing: {failures!r}")
        require(any("still runnable" in failure for failure in failures),
                f"runner failure missing: {failures!r}")
        require(any("still includes archived candidate" in failure for failure in failures),
                f"suite-list failure missing: {failures!r}")


def test_parse_runner_extracts_case_assignments() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        runner = Path(tmp) / "rp1_hub75_run_candidate.sh"
        write(
            runner,
            "\n".join(
                [
                    'alpha-case)',
                    'bin="alpha.bin"',
                    'status_magic="0xaaaa"',
                    'seed_prog="alpha-seed"',
                    ';;',
                    'beta.case-2)',
                    'bin="beta.bin"',
                    'seed_stride="8192"',
                    ';;',
                    '',
                ]
            ),
        )

        cases = audit.parse_runner(runner)

        require(cases["alpha-case"]["bin"] == "alpha.bin", f"alpha bin parse failed: {cases!r}")
        require(
            cases["alpha-case"]["status_magic"] == "0xaaaa",
            f"alpha status parse failed: {cases!r}",
        )
        require(cases["beta.case-2"]["bin"] == "beta.bin", f"beta bin parse failed: {cases!r}")
        require(
            cases["beta.case-2"]["seed_stride"] == "8192",
            f"beta seed stride parse failed: {cases!r}",
        )


def test_status_magic_detects_duplicates() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        first = root / "first.s"
        second = root / "second.s"
        write(first, ".equ STATUS_MAGIC, 0x1234\n")
        write(second, ".equ STATUS_MAGIC, 0x1234\n")

        failures = audit.status_magic_failures([first, second])

        require(len(failures) == 1, f"expected one duplicate status failure, got {failures!r}")
        require("duplicate STATUS_MAGIC 0x1234" in failures[0], f"bad duplicate report: {failures!r}")


def main() -> int:
    root = Path(__file__).resolve().parent
    test_live_tree_passes_baseline_checks(root)
    test_live_tree_passes_extended_static_checks(root)
    test_makefile_manifest_reports_missing_entry()
    test_makefile_manifest_reports_missing_candidate_source()
    test_kconfig_metadata_reports_missing_file()
    test_kconfig_metadata_reports_missing_entry()
    test_measure_suite_reports_unsupported_candidate()
    test_measure_suite_reports_frontier_profile_drift()
    test_si_matrix_reports_missing_frontier_profile()
    test_si_matrix_reports_fast_si_profile_drift()
    test_si_matrix_reports_promotion_profile_drift()
    test_archived_candidates_report_active_references()
    test_parse_runner_extracts_case_assignments()
    test_status_magic_detects_duplicates()
    print("rp1_hub75_static_audit_selftest=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
