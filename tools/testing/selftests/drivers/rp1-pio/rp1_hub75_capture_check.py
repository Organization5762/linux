#!/usr/bin/env python3
"""Validate HUB75 Saleae CSV structure and solid-colour RGB content."""

import argparse
import bisect
import csv
from pathlib import Path
from typing import Optional


DEFAULT_MAP = {
    "CLK": 0,
    "LAT": 1,
    "OE": 2,
    "A": 3,
    "B": 4,
    "C": 5,
    "D": 6,
    "E": 7,
    "R1": 8,
    "G1": 9,
    "B1": 10,
    "R2": 11,
    "G2": 12,
    "B2": 13,
}
ADDR_SIGNALS = ("A", "B", "C", "D", "E")
RGB_SIGNALS = ("R1", "G1", "B1", "R2", "G2", "B2")


def parse_signal_map(value: str) -> dict[str, int]:
    mapping = DEFAULT_MAP.copy()
    if not value:
        return mapping
    for item in value.split(","):
        name, sep, raw_column = item.partition(":")
        if not sep:
            raise argparse.ArgumentTypeError(
                f"bad map item {item!r}, expected NAME:CSV_COLUMN"
            )
        name = name.upper()
        if name not in mapping:
            raise argparse.ArgumentTypeError(f"unknown signal {name!r}")
        mapping[name] = int(raw_column, 0)
    return mapping


def parse_int(value: str) -> int:
    return int(value, 0)


def parse_expected_rgb(value: str) -> Optional[int]:
    if value.lower() in ("any", "none", "skip"):
        return None
    return parse_int(value)


def addr_value(state: list[int], signal_map: dict[str, int]) -> int:
    value = 0
    for bit, name in enumerate(ADDR_SIGNALS):
        value |= state[signal_map[name]] << bit
    return value


def rgb_value(state: list[int], signal_map: dict[str, int]) -> int:
    value = 0
    for bit, name in enumerate(RGB_SIGNALS):
        value |= state[signal_map[name]] << bit
    return value


def load_events(path: Path, signal_map: dict[str, int]):
    column_count = max(signal_map.values()) + 1
    timestamps = []
    rows = []
    rises = {name: [] for name in signal_map}
    falls = {name: [] for name in signal_map}
    edges = {name: [] for name in signal_map}
    edge_names_by_column = {}
    prev_state = None

    for name, column in signal_map.items():
        edge_names_by_column.setdefault(column, []).append(name)

    with path.open(newline="") as handle:
        reader = csv.reader(handle)
        next(reader)
        for csv_row in reader:
            timestamp = float(csv_row[0])
            state = [int(value) for value in csv_row[1:1 + column_count]]
            timestamps.append(timestamp)
            rows.append((timestamp, state))
            if prev_state is not None:
                for column, (old, new) in enumerate(zip(prev_state, state)):
                    if old == new:
                        continue
                    for name in edge_names_by_column.get(column, ()):
                        edges[name].append(timestamp)
                        if new:
                            rises[name].append(timestamp)
                        else:
                            falls[name].append(timestamp)
            prev_state = state
    return timestamps, rows, rises, falls, edges


def classify_edges_in_window(
    edge_times: dict[str, list[float]],
    signals: tuple[str, ...],
    start: float,
    end: float,
    short_glitch_ns: float,
) -> tuple[int, int]:
    raw = 0
    short = 0
    threshold = short_glitch_ns / 1_000_000_000.0

    for signal in signals:
        signal_edges = edge_times[signal]
        left = bisect.bisect_right(signal_edges, start)
        right = bisect.bisect_left(signal_edges, end)
        raw += right - left
        if threshold <= 0:
            continue
        for index in range(left, right):
            previous_delta = (
                signal_edges[index] - signal_edges[index - 1]
                if index > 0 else None
            )
            next_delta = (
                signal_edges[index + 1] - signal_edges[index]
                if index + 1 < len(signal_edges) else None
            )
            if ((previous_delta is not None and previous_delta <= threshold) or
                    (next_delta is not None and next_delta <= threshold)):
                short += 1

    return raw, short


def state_at(timestamps: list[float], rows, timestamp: float) -> list[int]:
    index = bisect.bisect_right(timestamps, timestamp) - 1
    if index < 0:
        return rows[0][1]
    return rows[index][1]


def analyze_capture(path: Path, signal_map: dict[str, int], cols: int,
                    planes: int, rowpairs: int, expected_rgb: Optional[int],
                    ignore_short_addr_glitches_ns: float) -> int:
    timestamps, rows, rises, _falls, edges = load_events(path, signal_map)
    if not rows:
        print("capture_check=FAIL reason=empty_csv")
        return 1

    lat_rises = rises["LAT"]
    clk_rises = rises["CLK"]
    if len(lat_rises) < 3:
        print(f"capture_check=FAIL reason=too_few_lat_rises count={len(lat_rises)}")
        return 1

    intervals = []
    bad_rgb_samples = 0
    bad_oe_samples = 0
    addr_edges_during_shift = 0
    short_addr_edges_during_shift = 0
    control_edges_during_shift = 0
    short_control_edges_during_shift = 0
    rgb_counts = {signal: 0 for signal in RGB_SIGNALS}
    sampled_clocks = 0

    for start, end in zip(lat_rises, lat_rises[1:]):
        left = bisect.bisect_right(clk_rises, start)
        right = bisect.bisect_left(clk_rises, end)
        interval_clocks = clk_rises[left:right]
        if not interval_clocks:
            continue
        first_clk = interval_clocks[0]
        last_clk = interval_clocks[-1]
        latch_state = state_at(timestamps, rows, end)
        interval = {
            "start": start,
            "end": end,
            "clocks": len(interval_clocks),
            "addr": addr_value(state_at(timestamps, rows, first_clk), signal_map),
            "lat_oe_blank": latch_state[signal_map["OE"]] == 1,
        }
        intervals.append(interval)
        raw_edges, short_edges = classify_edges_in_window(
            edges, ADDR_SIGNALS, first_clk, last_clk,
            ignore_short_addr_glitches_ns,
        )
        addr_edges_during_shift += raw_edges
        short_addr_edges_during_shift += short_edges
        raw_edges, short_edges = classify_edges_in_window(
            edges, ("LAT", "OE"), first_clk, last_clk,
            ignore_short_addr_glitches_ns,
        )
        control_edges_during_shift += raw_edges
        short_control_edges_during_shift += short_edges

        for clk_time in interval_clocks:
            state = state_at(timestamps, rows, clk_time)
            sampled_clocks += 1
            if state[signal_map["OE"]] != 1:
                bad_oe_samples += 1
            if expected_rgb is not None and rgb_value(state, signal_map) != expected_rgb:
                bad_rgb_samples += 1
            for signal in RGB_SIGNALS:
                rgb_counts[signal] += state[signal_map[signal]]

    checked = intervals[1:-1] if len(intervals) > 2 else intervals
    clocks_bad = sum(1 for interval in checked if interval["clocks"] != cols)
    lat_not_blank = sum(1 for interval in checked if not interval["lat_oe_blank"])

    addr_runs = []
    for interval in checked:
        if not addr_runs or addr_runs[-1][0] != interval["addr"]:
            addr_runs.append([interval["addr"], 1])
        else:
            addr_runs[-1][1] += 1
    middle_runs = addr_runs[1:-1] if len(addr_runs) > 2 else addr_runs
    wrong_plane_runs = sum(1 for _addr, count in middle_runs if count != planes)
    wrong_addr_steps = sum(
        1
        for old, new in zip(addr_runs, addr_runs[1:])
        if new[0] != ((old[0] + 1) % rowpairs)
    )

    print(f"capture_csv={path}")
    print(f"rows_checked={len(checked)}")
    print(f"expected_clocks_per_lat={cols}")
    print(f"clock_count_bad_rows={clocks_bad}")
    print(f"lat_not_oe_blank_rows={lat_not_blank}")
    print(f"sampled_clk_rises={sampled_clocks}")
    print(f"oe_not_blank_during_shift_samples={bad_oe_samples}")
    print(f"rgb_not_expected_samples={bad_rgb_samples}")
    print(
        "rgb_high_samples="
        + " ".join(f"{signal}:{rgb_counts[signal]}" for signal in RGB_SIGNALS)
    )
    print(f"addr_edges_during_shift={addr_edges_during_shift}")
    print(f"addr_short_glitch_edges_during_shift={short_addr_edges_during_shift}")
    print(
        "addr_sustained_edges_during_shift="
        f"{addr_edges_during_shift - short_addr_edges_during_shift}"
    )
    print(f"control_edges_during_shift={control_edges_during_shift}")
    print(
        "control_short_glitch_edges_during_shift="
        f"{short_control_edges_during_shift}"
    )
    print(
        "control_sustained_edges_during_shift="
        f"{control_edges_during_shift - short_control_edges_during_shift}"
    )
    print(f"addr_runs={','.join(f'{addr}:{count}' for addr, count in addr_runs[:20])}")
    print(f"addr_run_count={len(addr_runs)}")
    print(f"wrong_plane_run_lengths={wrong_plane_runs}")
    print(f"wrong_addr_steps={wrong_addr_steps}")

    failures = [
        clocks_bad,
        lat_not_blank,
        bad_oe_samples,
        bad_rgb_samples,
        addr_edges_during_shift - short_addr_edges_during_shift,
        control_edges_during_shift - short_control_edges_during_shift,
        wrong_plane_runs,
        wrong_addr_steps,
    ]
    verdict = "PASS" if checked and not any(failures) else "FAIL"
    print(f"capture_check={verdict}")
    return 0 if verdict == "PASS" else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--map", type=parse_signal_map, default=DEFAULT_MAP)
    parser.add_argument("--cols", type=int, default=256)
    parser.add_argument("--planes", type=int, default=6)
    parser.add_argument("--rowpairs", type=int, default=32)
    parser.add_argument("--expected-rgb", type=parse_expected_rgb, default=0x09,
                        help="expected R1/G1/B1/R2/G2/B2 bit mask, or 'any'")
    parser.add_argument("--ignore-short-addr-glitches-ns", type=float, default=0.0,
                        help="do not fail on address/control edge pulses at or below this width")
    args = parser.parse_args()
    return analyze_capture(args.csv, args.map, args.cols, args.planes,
                           args.rowpairs, args.expected_rgb,
                           args.ignore_short_addr_glitches_ns)


if __name__ == "__main__":
    raise SystemExit(main())
