#!/usr/bin/env python3
"""Validate HUB75 control ordering with a one-pass Saleae CSV parser."""

import argparse
import csv
from dataclasses import dataclass

from rp1_hub75_control_check import DEFAULT_MAP, SIGNALS, parse_signal_map


@dataclass
class Row:
    start: float
    addr_at_lat: int
    oe_high_at_lat: bool
    clocks: int = 0
    first_clk: float | None = None
    last_clk: float | None = None
    first_clk_addr: int | None = None
    saw_oe_fall: bool = False
    saw_oe_rise: bool = False
    saw_oe_low: bool = False
    active_addr_edges: int = 0
    active_clk_edges: int = 0
    row_start_edge_counts: dict[str, int] | None = None
    extra_addr_edges_before_first_clk: int = 0
    addr_changed_during_clks: bool = False
    last_addr_edge_before_first_clk: float | None = None


def addr_from_state(state: list[int], signal_map: dict[str, int]) -> int:
    value = 0
    for bit, name in enumerate(("A", "B", "C", "D")):
        value |= state[signal_map[name]] << bit
    return value


def process_csv(path: str, signal_map: dict[str, int]) -> list[Row]:
    column_count = max(signal_map.values()) + 1
    clk_ch = signal_map["CLK"]
    lat_ch = signal_map["LAT"]
    oe_ch = signal_map["OE"]
    addr_channels = {signal_map[name] for name in ("A", "B", "C", "D")}
    rows_out: list[Row] = []
    current: Row | None = None

    with open(path, newline="") as f:
        rows = csv.reader(f)
        next(rows)
        prev = None
        for csv_row in rows:
            t = float(csv_row[0])
            state = [int(v) for v in csv_row[1:1 + column_count]]
            if prev is None:
                prev = state
                continue

            changed = [i for i, (old, new) in enumerate(zip(prev, state)) if old != new]
            lat_rise = lat_ch in changed and prev[lat_ch] == 0 and state[lat_ch] == 1
            just_started = False
            if lat_rise:
                if current is not None:
                    rows_out.append(current)
                current = Row(
                    start=t,
                    addr_at_lat=addr_from_state(state, signal_map),
                    oe_high_at_lat=state[oe_ch] == 1,
                    saw_oe_low=state[oe_ch] == 0,
                    row_start_edge_counts={name: 0 for name in ("A", "B", "C", "D")},
                )
                just_started = True

            if current is not None and not just_started:
                if oe_ch in changed:
                    if state[oe_ch] == 0:
                        current.saw_oe_fall = True
                        current.saw_oe_low = True
                    else:
                        current.saw_oe_rise = True

                addr_changed = any(ch in addr_channels for ch in changed)
                if addr_changed:
                    if prev[oe_ch] == 0 or state[oe_ch] == 0:
                        current.active_addr_edges += 1
                    if current.first_clk is None:
                        for name in ("A", "B", "C", "D"):
                            ch = signal_map[name]
                            if ch in changed and current.row_start_edge_counts is not None:
                                current.row_start_edge_counts[name] += 1
                        current.last_addr_edge_before_first_clk = t
                    elif current.clocks < 64:
                        current.addr_changed_during_clks = True

                if clk_ch in changed and prev[clk_ch] == 0 and state[clk_ch] == 1:
                    current.clocks += 1
                    current.last_clk = t
                    if current.first_clk is None:
                        current.first_clk = t
                        current.first_clk_addr = addr_from_state(state, signal_map)
                        if current.row_start_edge_counts is not None:
                            for bit, name in enumerate(("A", "B", "C", "D")):
                                expected = 1 if ((current.addr_at_lat ^ current.first_clk_addr) & (1 << bit)) else 0
                                current.extra_addr_edges_before_first_clk += max(
                                    0, current.row_start_edge_counts[name] - expected
                                )
                    if state[oe_ch] == 0:
                        current.active_clk_edges += 1

            prev = state

    return rows_out


def min_or_none(values: list[float]) -> float | None:
    return min(values) if values else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Saleae raw digital.csv export")
    parser.add_argument("--cols", type=int, default=64)
    parser.add_argument("--skip-boundary", type=int, default=1,
                        help="LAT intervals to skip at each capture edge")
    parser.add_argument("--map", type=parse_signal_map, default=DEFAULT_MAP,
                        help="signal-to-CSV-column map, e.g. CLK:0,LAT:1,OE:2,A:3,B:4,C:5,D:6")
    args = parser.parse_args()

    rows = process_csv(args.csv, args.map)
    interval_start = args.skip_boundary
    interval_end = max(interval_start, len(rows) - args.skip_boundary)
    checked = rows[interval_start:interval_end]

    clocks_bad = sum(1 for row in checked if row.clocks != args.cols)
    lat_not_blanked = sum(1 for row in checked if not row.oe_high_at_lat)
    active_addr_edges = sum(row.active_addr_edges for row in checked)
    active_clk_edges = sum(row.active_clk_edges for row in checked)
    row_start_addr_changes = sum(1 for row in checked if row.extra_addr_edges_before_first_clk)
    row_start_addr_edges = sum(row.extra_addr_edges_before_first_clk for row in checked)
    interval_oe_bad = sum(1 for row in checked if not row.saw_oe_fall or not row.saw_oe_rise)
    rows_without_oe_active = sum(1 for row in checked if not row.saw_oe_low)
    row_clock_addr_changes = sum(1 for row in checked if row.addr_changed_during_clks)
    lat_addr_sequence = [row.addr_at_lat for row in checked]
    first_clk_addr_sequence = [
        row.first_clk_addr for row in checked if row.first_clk_addr is not None
    ]

    addr_bad_sequence = sum(
        1 for old, new in zip(lat_addr_sequence, lat_addr_sequence[1:])
        if new != ((old + 1) & 0xf)
    )
    first_clk_addr_bad_sequence = sum(
        1 for old, new in zip(first_clk_addr_sequence, first_clk_addr_sequence[1:])
        if new != ((old + 1) & 0xf)
    )

    lat_setup_ns = [
        (row.first_clk - row.start) * 1_000_000_000.0
        for row in checked
        if row.first_clk is not None
    ]
    addr_setup_ns = [
        (row.first_clk - row.last_addr_edge_before_first_clk) * 1_000_000_000.0
        for row in checked
        if row.first_clk is not None and row.last_addr_edge_before_first_clk is not None
    ]

    total_fail = (
        clocks_bad + lat_not_blanked + addr_bad_sequence + active_addr_edges +
        active_clk_edges + interval_oe_bad + row_clock_addr_changes +
        rows_without_oe_active
    )
    verdict = "PASS" if total_fail == 0 and checked else "FAIL"

    print(f"control_check={verdict}")
    print(f"rows_checked={len(checked)}")
    print(f"expected_clocks_per_row={args.cols}")
    print(f"rows_bad_clock_count={clocks_bad}")
    print(f"lat_not_while_oe_blank={lat_not_blanked}")
    print(f"bad_addr_sequence_mod16={addr_bad_sequence}")
    print(f"bad_first_clk_addr_sequence_mod16={first_clk_addr_bad_sequence}")
    print(f"addr_edges_while_oe_active={active_addr_edges}")
    print(f"clk_edges_while_oe_active={active_clk_edges}")
    print(f"rows_missing_oe_edges={interval_oe_bad}")
    print(f"rows_without_oe_active_period={rows_without_oe_active}")
    print(f"rows_with_addr_change_before_first_clk={row_start_addr_changes}")
    print(f"rows_with_extra_addr_change_before_first_clk={row_start_addr_changes}")
    if row_start_addr_changes:
        print(f"extra_addr_edges_before_first_clk={row_start_addr_edges}")
    print(f"rows_with_addr_change_during_64_clks={row_clock_addr_changes}")
    if lat_setup_ns:
        print(f"min_lat_to_first_clk_ns={min(lat_setup_ns):.1f}")
    if addr_setup_ns:
        print(f"min_addr_to_first_clk_ns={min(addr_setup_ns):.1f}")
    if lat_addr_sequence:
        print("lat_addr_sequence_mod16_prefix=" + ",".join(str(v) for v in lat_addr_sequence[:32]))
    if first_clk_addr_sequence:
        print(
            "first_clk_addr_sequence_mod16_prefix="
            + ",".join(str(v) for v in first_clk_addr_sequence[:32])
        )

    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
