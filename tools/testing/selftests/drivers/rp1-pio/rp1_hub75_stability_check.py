#!/usr/bin/env python3
"""Check repeatability of RP1 HUB75 measurement directories."""

import argparse
import json
import re
import statistics
from dataclasses import dataclass
from pathlib import Path


REMOTE_FPS_RE = re.compile(
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
TRIPLE_RE = r"(?P<min>[0-9.]+)/(?P<med>[0-9.]+)/(?P<max>[0-9.]+)"
CLK_HIGH_RE = re.compile(r"CLK high_ns=" + TRIPLE_RE)
CLK_LOW_RE = re.compile(r"CLK low_ns=" + TRIPLE_RE)
CLK_IN_ROW_RE = re.compile(r"CLK in_row_rise_period_ns=" + TRIPLE_RE)
CLK_IN_ROW_OVER_RE = re.compile(
    r"CLK in_row_rise_period_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
CLK_IN_ROW_HIGH_OVER_RE = re.compile(
    r"CLK in_row_high_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
CLK_IN_ROW_LOW_OVER_RE = re.compile(
    r"CLK in_row_low_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
CLK_COUNT_RE = re.compile(
    r"clocks_between_lat_non_nominal=expected:(?P<expected>\d+) "
    r"count:(?P<count>\d+) total:(?P<total>\d+)"
)
EDGE_RATIO_RE = re.compile(
    r"edge_ratio_per_lat_edge=A:(?P<a>[0-9.]+) B:(?P<b>[0-9.]+) "
    r"C:(?P<c>[0-9.]+) D:(?P<d>[0-9.]+)"
)
CONTROL_RE = re.compile(r"control_check=(?P<verdict>\w+)")
CONTROL_INT_RE = re.compile(r"^(?P<key>[a-z0-9_]+)=(?P<value>\d+)$", re.MULTILINE)
CONTROL_FLOAT_RE = re.compile(r"^(?P<key>min_[a-z0-9_]+_ns)=(?P<value>[0-9.]+)$", re.MULTILINE)


@dataclass
class Triple:
    min: float
    med: float
    max: float


@dataclass
class Measurement:
    path: Path
    remote_verdict: str
    per_panel_fps: float
    aggregate_fps: float
    clk_high_ns: Triple | None
    clk_low_ns: Triple | None
    clk_in_row_ns: Triple | None
    in_row_rise_over_100: int | None
    in_row_rise_over_400: int | None
    in_row_high_over_100: int | None
    in_row_low_over_100: int | None
    non_nominal_clk_rows: int | None
    edge_ratios: dict[str, float]
    control_verdict: str | None
    control_ints: dict[str, int]
    control_floats: dict[str, float]


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def parse_triple(pattern: re.Pattern[str], text: str) -> Triple | None:
    match = pattern.search(text)
    if not match:
        return None
    return Triple(
        min=float(match.group("min")),
        med=float(match.group("med")),
        max=float(match.group("max")),
    )


def parse_measurement(path: Path) -> Measurement:
    remote = read_text(path / "remote.txt")
    stats = read_text(path / "stats.txt")
    control = read_text(path / "control.txt")

    remote_match = REMOTE_FPS_RE.search(remote)
    if not remote_match:
        raise ValueError(f"{path}: missing remote FPS line")

    edge_ratios = {}
    edge_match = EDGE_RATIO_RE.search(stats)
    if edge_match:
        edge_ratios = {
            "A": float(edge_match.group("a")),
            "B": float(edge_match.group("b")),
            "C": float(edge_match.group("c")),
            "D": float(edge_match.group("d")),
        }

    in_row_match = CLK_IN_ROW_OVER_RE.search(stats)
    in_row_high_match = CLK_IN_ROW_HIGH_OVER_RE.search(stats)
    in_row_low_match = CLK_IN_ROW_LOW_OVER_RE.search(stats)
    clk_count_match = CLK_COUNT_RE.search(stats)
    control_match = CONTROL_RE.search(control)
    control_ints = {
        match.group("key"): int(match.group("value"))
        for match in CONTROL_INT_RE.finditer(control)
    }
    control_floats = {
        match.group("key"): float(match.group("value"))
        for match in CONTROL_FLOAT_RE.finditer(control)
    }

    return Measurement(
        path=path,
        remote_verdict=remote_match.group("verdict"),
        per_panel_fps=float(remote_match.group("per")),
        aggregate_fps=float(remote_match.group("agg")),
        clk_high_ns=parse_triple(CLK_HIGH_RE, stats),
        clk_low_ns=parse_triple(CLK_LOW_RE, stats),
        clk_in_row_ns=parse_triple(CLK_IN_ROW_RE, stats),
        in_row_rise_over_100=int(in_row_match.group("over100")) if in_row_match else None,
        in_row_rise_over_400=int(in_row_match.group("over400")) if in_row_match else None,
        in_row_high_over_100=int(in_row_high_match.group("over100")) if in_row_high_match else None,
        in_row_low_over_100=int(in_row_low_match.group("over100")) if in_row_low_match else None,
        non_nominal_clk_rows=int(clk_count_match.group("count")) if clk_count_match else None,
        edge_ratios=edge_ratios,
        control_verdict=control_match.group("verdict") if control_match else None,
        control_ints=control_ints,
        control_floats=control_floats,
    )


def find_measurements(root: Path) -> list[Path]:
    if (root / "remote.txt").exists():
        return [root]
    return sorted(path for path in root.iterdir() if (path / "remote.txt").exists())


def span(values: list[float]) -> float:
    return max(values) - min(values) if values else 0.0


def fail(failures: list[str], path: Path, message: str) -> None:
    failures.append(f"{path}: {message}")


def check_measurement(args: argparse.Namespace, item: Measurement, failures: list[str]) -> None:
    if item.remote_verdict != "PASS":
        fail(failures, item.path, f"remote verdict {item.remote_verdict}")
    if item.aggregate_fps < args.min_aggregate_fps:
        fail(failures, item.path, f"aggregate FPS {item.aggregate_fps:.3f} below {args.min_aggregate_fps:.3f}")
    if item.per_panel_fps < args.min_per_panel_fps:
        fail(failures, item.path, f"per-panel FPS {item.per_panel_fps:.3f} below {args.min_per_panel_fps:.3f}")
    if item.per_panel_fps > args.max_per_panel_fps:
        fail(failures, item.path, f"per-panel FPS {item.per_panel_fps:.3f} above {args.max_per_panel_fps:.3f}")

    if item.control_verdict != "PASS":
        fail(failures, item.path, f"control verdict {item.control_verdict or 'missing'}")

    for key in (
        "rows_bad_clock_count",
        "lat_not_while_oe_blank",
        "bad_addr_sequence_mod16",
        "bad_first_clk_addr_sequence_mod16",
        "addr_edges_while_oe_active",
        "clk_edges_while_oe_active",
        "rows_missing_oe_edges",
        "rows_without_oe_active_period",
        "rows_with_addr_change_during_64_clks",
    ):
        value = item.control_ints.get(key)
        if value is None:
            fail(failures, item.path, f"missing control metric {key}")
        elif value:
            fail(failures, item.path, f"{key}={value}")

    if item.non_nominal_clk_rows is None:
        fail(failures, item.path, "missing clocks_between_lat_non_nominal")
    elif item.non_nominal_clk_rows:
        fail(failures, item.path, f"non-nominal clock rows={item.non_nominal_clk_rows}")

    for name, value, limit in (
        ("in-row CLK rise periods >100 ns", item.in_row_rise_over_100, args.max_in_row_rise_over_100),
        ("in-row CLK high widths >100 ns", item.in_row_high_over_100, args.max_in_row_high_over_100),
        ("in-row CLK low widths >100 ns", item.in_row_low_over_100, args.max_in_row_low_over_100),
    ):
        if value is None:
            fail(failures, item.path, f"missing {name}")
        elif value > limit:
            fail(failures, item.path, f"{name}: {value} above {limit}")

    for label, triple, value, max_ns in (
        (
            "CLK high max",
            item.clk_high_ns,
            item.clk_high_ns.max if item.clk_high_ns else None,
            args.max_clk_high_ns,
        ),
        (
            "CLK low median",
            item.clk_low_ns,
            item.clk_low_ns.med if item.clk_low_ns else None,
            args.max_clk_low_median_ns,
        ),
        (
            "in-row CLK period max",
            item.clk_in_row_ns,
            item.clk_in_row_ns.max if item.clk_in_row_ns else None,
            args.max_in_row_period_ns,
        ),
    ):
        if triple is None:
            fail(failures, item.path, f"missing {label} triple")
        elif value is not None and value > max_ns:
            fail(failures, item.path, f"{label} {value:.1f} ns above {max_ns:.1f} ns")

    min_addr_setup = item.control_floats.get("min_addr_to_first_clk_ns")
    if min_addr_setup is None:
        fail(failures, item.path, "missing min_addr_to_first_clk_ns")
    elif min_addr_setup < args.min_addr_to_first_clk_ns:
        fail(
            failures,
            item.path,
            f"min_addr_to_first_clk_ns {min_addr_setup:.1f} below {args.min_addr_to_first_clk_ns:.1f}",
        )

    for signal, limit in args.max_edge_ratio:
        value = item.edge_ratios.get(signal)
        if value is None:
            fail(failures, item.path, f"missing edge ratio for {signal}")
        elif value > limit:
            fail(failures, item.path, f"edge ratio {signal}={value:.3f} above {limit:.3f}")


def check_stability(args: argparse.Namespace, items: list[Measurement], failures: list[str]) -> None:
    if len(items) < 2:
        return

    fps_values = [item.per_panel_fps for item in items]
    fps_span = span(fps_values)
    if fps_span > args.max_per_panel_fps_span:
        failures.append(
            f"repeatability: per-panel FPS span {fps_span:.3f} above {args.max_per_panel_fps_span:.3f} "
            f"values={','.join(f'{value:.3f}' for value in fps_values)}"
        )

    for label, getter, limit in (
        ("CLK high median", lambda item: item.clk_high_ns.med if item.clk_high_ns else None, args.max_clk_median_span_ns),
        ("CLK low median", lambda item: item.clk_low_ns.med if item.clk_low_ns else None, args.max_clk_median_span_ns),
        (
            "in-row CLK period median",
            lambda item: item.clk_in_row_ns.med if item.clk_in_row_ns else None,
            args.max_clk_period_median_span_ns,
        ),
    ):
        values = [value for item in items if (value := getter(item)) is not None]
        if len(values) == len(items) and span(values) > limit:
            failures.append(
                f"repeatability: {label} span {span(values):.1f} ns above {limit:.1f} ns "
                f"values={','.join(f'{value:.1f}' for value in values)}"
            )


def parse_edge_ratio(value: str) -> tuple[str, float]:
    signal, sep, limit = value.partition(":")
    if not sep:
        raise argparse.ArgumentTypeError("edge ratio must be SIGNAL:LIMIT")
    signal = signal.upper()
    if signal not in ("A", "B", "C", "D"):
        raise argparse.ArgumentTypeError(f"unknown address signal {signal!r}")
    return signal, float(limit)


def triple_dict(value: Triple | None) -> dict[str, float] | None:
    return value.__dict__ if value else None


def measurement_dict(item: Measurement) -> dict:
    return {
        "path": str(item.path),
        "remote_verdict": item.remote_verdict,
        "per_panel_fps": item.per_panel_fps,
        "aggregate_fps": item.aggregate_fps,
        "clk_high_ns": triple_dict(item.clk_high_ns),
        "clk_low_ns": triple_dict(item.clk_low_ns),
        "clk_in_row_ns": triple_dict(item.clk_in_row_ns),
        "in_row_rise_over_100": item.in_row_rise_over_100,
        "in_row_rise_over_400": item.in_row_rise_over_400,
        "in_row_high_over_100": item.in_row_high_over_100,
        "in_row_low_over_100": item.in_row_low_over_100,
        "non_nominal_clk_rows": item.non_nominal_clk_rows,
        "edge_ratios": item.edge_ratios,
        "control_verdict": item.control_verdict,
        "control_ints": item.control_ints,
        "control_floats": item.control_floats,
    }


def result_dict(root: str, verdict: str, items: list[Measurement], failures: list[str]) -> dict:
    fps_values = [item.per_panel_fps for item in items]
    result = {
        "schema": "rp1-hub75-stability-check-v1",
        "measurement_root": root,
        "verdict": verdict,
        "measurements": [measurement_dict(item) for item in items],
        "failures": failures,
        "summary": {
            "runs": len(items),
            "failure_count": len(failures),
        },
    }
    if fps_values:
        result["summary"].update(
            {
                "per_panel_fps_min": min(fps_values),
                "per_panel_fps_median": statistics.median(fps_values),
                "per_panel_fps_max": max(fps_values),
                "per_panel_fps_span": span(fps_values),
            }
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement_root", help="measurement dir, or root containing repeat dirs")
    parser.add_argument("--min-aggregate-fps", type=float, default=1200.0)
    parser.add_argument("--min-per-panel-fps", type=float, default=299.5)
    parser.add_argument("--max-per-panel-fps", type=float, default=302.0)
    parser.add_argument("--max-per-panel-fps-span", type=float, default=1.5)
    parser.add_argument("--max-clk-median-span-ns", type=float, default=4.0)
    parser.add_argument("--max-clk-period-median-span-ns", type=float, default=4.0)
    parser.add_argument("--max-clk-high-ns", type=float, default=40.0)
    parser.add_argument("--max-clk-low-median-ns", type=float, default=40.0)
    parser.add_argument("--max-in-row-period-ns", type=float, default=80.0)
    parser.add_argument("--max-in-row-rise-over-100", type=int, default=0)
    parser.add_argument("--max-in-row-high-over-100", type=int, default=0)
    parser.add_argument("--max-in-row-low-over-100", type=int, default=0)
    parser.add_argument("--min-addr-to-first-clk-ns", type=float, default=40.0)
    parser.add_argument(
        "--max-edge-ratio",
        type=parse_edge_ratio,
        action="append",
        default=[],
        help="maximum allowed edge ratio, e.g. A:0.55. Repeat for B/C/D.",
    )
    parser.add_argument("--json-output", help="write a machine-readable verdict to this path")
    args = parser.parse_args()

    paths = find_measurements(Path(args.measurement_root))
    if not paths:
        print(f"stability_check=FAIL reason=no_measurements root={args.measurement_root}")
        return 1

    failures: list[str] = []
    items: list[Measurement] = []
    for path in paths:
        try:
            item = parse_measurement(path)
        except ValueError as err:
            failures.append(str(err))
            continue
        items.append(item)
        check_measurement(args, item, failures)

    check_stability(args, items, failures)

    verdict = "PASS" if not failures else "FAIL"
    print(f"stability_check={verdict}")
    print(f"measurements={len(items)}")
    if items:
        fps_values = [item.per_panel_fps for item in items]
        print(
            "per_panel_fps="
            f"min:{min(fps_values):.3f} med:{statistics.median(fps_values):.3f} "
            f"max:{max(fps_values):.3f} span:{span(fps_values):.3f}"
        )
        for label, getter in (
            ("clk_high_med_ns", lambda item: item.clk_high_ns.med if item.clk_high_ns else None),
            ("clk_low_med_ns", lambda item: item.clk_low_ns.med if item.clk_low_ns else None),
            ("clk_in_row_period_med_ns", lambda item: item.clk_in_row_ns.med if item.clk_in_row_ns else None),
        ):
            values = [value for item in items if (value := getter(item)) is not None]
            if values:
                print(
                    f"{label}=min:{min(values):.1f} med:{statistics.median(values):.1f} "
                    f"max:{max(values):.1f} span:{span(values):.1f}"
                )
    for failure in failures:
        print(f"failure={failure}")
    if args.json_output:
        Path(args.json_output).write_text(
            json.dumps(result_dict(args.measurement_root, verdict, items, failures),
                       indent=2, sort_keys=True) + "\n"
        )
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
