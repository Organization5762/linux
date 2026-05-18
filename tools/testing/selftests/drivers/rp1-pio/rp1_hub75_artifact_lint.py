#!/usr/bin/env python3
"""Validate RP1 HUB75 measurement artifacts before timing analysis."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import rp1_hub75_stability_check as stability


REMOTE_STATUS_RE = re.compile(r"status=(0x[0-9a-fA-F]+)")
REMOTE_BIN_RE = re.compile(r"loading (?P<bin>\S+) to")
REMOTE_SEED_RE = re.compile(r"seeded-(?P<seed_type>rgb6-bytes|state32) (?P<seed>.+)")
CHANNELS_RE = re.compile(r"channels=(?P<channels>[0-9,]+)")
REQUIRED_CONTROL_INTS = (
    "rows_bad_clock_count",
    "lat_not_while_oe_blank",
    "bad_addr_sequence_mod16",
    "bad_first_clk_addr_sequence_mod16",
    "addr_edges_while_oe_active",
    "clk_edges_while_oe_active",
    "rows_missing_oe_edges",
    "rows_without_oe_active_period",
    "rows_with_addr_change_during_64_clks",
)


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def parse_channels(value: str) -> list[int]:
    return [int(item, 0) for item in value.split(",") if item != ""]


def fail(failures: list[str], path: Path, message: str) -> None:
    failures.append(f"{path}: {message}")


def csv_signal_columns(path: Path) -> int | None:
    try:
        with path.open(newline="") as f:
            header = next(csv.reader(f))
    except (FileNotFoundError, StopIteration, OSError):
        return None
    return max(0, len(header) - 1)


def lint_measurement(args: argparse.Namespace, path: Path, failures: list[str]) -> dict:
    summary = {
        "path": str(path),
        "status_magic": None,
        "loaded_bin": None,
        "seed_type": None,
        "seed": None,
        "csv_signal_columns": None,
        "channels": None,
    }

    required_files = ["remote.txt", "stats.txt", "digital.csv"]
    if not args.timing_only:
        required_files.append("control.txt")
    for name in required_files:
        if not (path / name).exists():
            fail(failures, path, f"missing {name}")

    remote = read_text(path / "remote.txt")
    status = REMOTE_STATUS_RE.search(remote)
    loaded_bin = REMOTE_BIN_RE.search(remote)
    seed = REMOTE_SEED_RE.search(remote)
    summary["status_magic"] = status.group(1) if status else None
    summary["loaded_bin"] = loaded_bin.group("bin") if loaded_bin else None
    summary["seed_type"] = seed.group("seed_type") if seed else None
    summary["seed"] = seed.group("seed") if seed else None

    if args.expect_status_magic:
        expected = args.expect_status_magic.lower()
        actual = summary["status_magic"].lower() if summary["status_magic"] else None
        if actual != expected:
            fail(failures, path, f"status_magic {actual or 'missing'} != expected {expected}")

    if args.expect_bin and summary["loaded_bin"] != args.expect_bin:
        fail(failures, path, f"loaded_bin {summary['loaded_bin']!r} != expected {args.expect_bin!r}")

    channels_txt = read_text(path / "channels.txt")
    channels_match = CHANNELS_RE.search(channels_txt)
    if channels_match:
        channels = parse_channels(channels_match.group("channels"))
        summary["channels"] = channels
        if channels != args.expected_channels:
            fail(failures, path, f"channels {channels} != expected {args.expected_channels}")
    elif args.require_channels_txt:
        fail(failures, path, "missing channels.txt")

    columns = csv_signal_columns(path / "digital.csv")
    summary["csv_signal_columns"] = columns
    if columns is None:
        fail(failures, path, "digital.csv has no readable header")
    elif columns < len(args.expected_channels):
        fail(
            failures,
            path,
            f"digital.csv has {columns} signal columns, expected at least {len(args.expected_channels)}",
        )

    try:
        item = stability.parse_measurement(path)
    except ValueError as err:
        fail(failures, path, str(err))
        return summary

    if item.clk_high_ns is None:
        fail(failures, path, "stats.txt missing CLK high_ns")
    if item.clk_low_ns is None:
        fail(failures, path, "stats.txt missing CLK low_ns")
    if item.clk_in_row_ns is None:
        fail(failures, path, "stats.txt missing CLK in_row_rise_period_ns")
    if item.non_nominal_clk_rows is None:
        fail(failures, path, "stats.txt missing clocks_between_lat_non_nominal")
    if not args.timing_only and not item.edge_ratios:
        fail(failures, path, "stats.txt missing edge_ratio_per_lat_edge")
    if not args.timing_only and item.control_verdict is None:
        fail(failures, path, "control.txt missing control_check")

    if not args.timing_only:
        for key in REQUIRED_CONTROL_INTS:
            if key not in item.control_ints:
                fail(failures, path, f"control.txt missing {key}")
        if "min_addr_to_first_clk_ns" not in item.control_floats:
            fail(failures, path, "control.txt missing min_addr_to_first_clk_ns")

    if args.require_control_pass and item.control_verdict != "PASS":
        fail(failures, path, f"control verdict {item.control_verdict or 'missing'}")

    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement_root", help="measurement dir, or root containing repeat dirs")
    parser.add_argument("--expected-channels", default="0,1,2,3,4,5,6")
    parser.add_argument("--require-channels-txt", action="store_true")
    parser.add_argument("--expect-status-magic")
    parser.add_argument("--expect-bin")
    parser.add_argument(
        "--timing-only",
        action="store_true",
        help="lint reduced-channel timing artifacts that do not include full control.txt",
    )
    parser.add_argument("--require-control-pass", action="store_true")
    parser.add_argument("--json-output")
    args = parser.parse_args()
    args.expected_channels = parse_channels(args.expected_channels)

    paths = stability.find_measurements(Path(args.measurement_root))
    failures: list[str] = []
    if not paths:
        failures.append(f"{args.measurement_root}: no measurement directories found")

    measurements = [lint_measurement(args, path, failures) for path in paths]
    verdict = "PASS" if not failures else "FAIL"
    result = {
        "schema": "rp1-hub75-artifact-lint-v1",
        "measurement_root": args.measurement_root,
        "verdict": verdict,
        "measurements": measurements,
        "failures": failures,
        "summary": {
            "runs": len(measurements),
            "failure_count": len(failures),
        },
    }

    print(f"artifact_lint={verdict}")
    print(f"measurements={len(measurements)}")
    for failure in failures:
        print(f"failure={failure}")
    if args.json_output:
        Path(args.json_output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
