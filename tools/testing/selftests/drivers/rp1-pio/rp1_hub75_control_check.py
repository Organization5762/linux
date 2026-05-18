#!/usr/bin/env python3
"""Validate HUB75 control-line ordering from a Saleae digital CSV export."""

import argparse
import bisect
import csv
from dataclasses import dataclass
from statistics import median


SIGNALS = ("CLK", "LAT", "OE", "A", "B", "C", "D")
DEFAULT_MAP = {name: i for i, name in enumerate(SIGNALS)}


def parse_signal_map(value: str) -> dict[str, int]:
    mapping = DEFAULT_MAP.copy()
    if not value:
        return mapping

    for item in value.split(","):
        if not item:
            continue
        name, sep, channel = item.partition(":")
        if not sep:
            raise argparse.ArgumentTypeError(f"bad map item {item!r}, expected NAME:CSV_COLUMN")
        name = name.upper()
        if name not in SIGNALS:
            raise argparse.ArgumentTypeError(f"unknown signal {name!r}")
        mapping[name] = int(channel, 0)
    return mapping


@dataclass
class Capture:
    initial: list[int]
    rises: dict[int, list[float]]
    falls: dict[int, list[float]]
    edges: dict[int, list[float]]
    signal_map: dict[str, int]

    def channel_at(self, ch: int, t: float) -> int:
        return self.initial[ch] ^ (bisect.bisect_right(self.edges[ch], t) & 1)

    def state_at(self, t: float) -> list[int]:
        return [self.channel_at(ch, t) for ch in range(len(self.initial))]

    def state_before(self, t: float) -> list[int]:
        return [
            self.initial[ch] ^ (bisect.bisect_left(self.edges[ch], t) & 1)
            for ch in range(len(self.initial))
        ]

    def addr_at(self, t: float) -> int:
        value = 0
        for bit, name in enumerate(("A", "B", "C", "D")):
            value |= self.channel_at(self.signal_map[name], t) << bit
        return value

    def states_at_sorted(self, times: list[float]) -> list[list[int]]:
        return [self.state_at(t) for t in times]

    def addr_from_state(self, state: list[int]) -> int:
        value = 0
        for bit, name in enumerate(("A", "B", "C", "D")):
            value |= state[self.signal_map[name]] << bit
        return value


def load_capture(path: str, signal_map: dict[str, int]) -> Capture:
    column_count = max(signal_map.values()) + 1
    edges = {i: [] for i in range(column_count)}
    rises = {i: [] for i in range(column_count)}
    falls = {i: [] for i in range(column_count)}
    initial: list[int] | None = None

    with open(path, newline="") as f:
        rows = csv.reader(f)
        next(rows)
        prev = None
        for row in rows:
            t = float(row[0])
            state = [int(v) for v in row[1:1 + column_count]]
            if initial is None:
                initial = state.copy()
            if prev is not None:
                for i, (old, new) in enumerate(zip(prev, state)):
                    if old == new:
                        continue
                    edges[i].append(t)
                    if new:
                            rises[i].append(t)
                    else:
                        falls[i].append(t)
            prev = state

    if initial is None:
        raise SystemExit(f"{path}: empty CSV")
    return Capture(initial, rises, falls, edges, signal_map)


def in_range_count(items: list[float], start: float, end: float) -> int:
    return bisect.bisect_left(items, end) - bisect.bisect_right(items, start)


def in_range(items: list[float], start: float, end: float) -> list[float]:
    first = bisect.bisect_right(items, start)
    last = bisect.bisect_left(items, end)
    return items[first:last]


def any_low_oe_interval(cap: Capture, oe_ch: int, falls: list[float],
                        rises: list[float], start: float, end: float) -> bool:
    if cap.state_at(start)[oe_ch] == 0:
        return True
    row_falls = in_range(falls, start, end)
    if not row_falls:
        return False
    first_fall = row_falls[0]
    return bool(in_range(rises, first_fall, end))


def count_edges_during_oe_low(edges: list[float], falls: list[float],
                              rises: list[float], start: float, end: float) -> int:
    count = 0
    if not edges:
        return count

    if falls and rises:
        row_falls = in_range(falls, start, end)
        row_rises = in_range(rises, start, end)
        if not row_falls and not row_rises:
            return count
    else:
        row_falls = []
        row_rises = []

    if row_falls:
        for fall in row_falls:
            rise_idx = bisect.bisect_right(rises, fall)
            rise = rises[rise_idx] if rise_idx < len(rises) else end
            count += in_range_count(edges, max(fall, start), min(rise, end))
    elif row_rises:
        count += in_range_count(edges, start, min(row_rises[0], end))

    return count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Saleae raw digital.csv export")
    parser.add_argument("--cols", type=int, default=64)
    parser.add_argument("--skip-boundary", type=int, default=1,
                        help="LAT intervals to skip at each capture edge")
    parser.add_argument("--max-rows", type=int, default=0,
                        help="maximum LAT intervals to check after boundary skip; 0 checks all")
    parser.add_argument("--sample-offset-ns", type=float, default=4.0,
                        help="offset after CLK rise used to sample row state")
    parser.add_argument("--map", type=parse_signal_map, default=DEFAULT_MAP,
                        help="signal-to-CSV-column map, e.g. CLK:0,LAT:1,OE:2,A:3,B:4,C:5,D:6")
    args = parser.parse_args()
    sample_offset = args.sample_offset_ns / 1_000_000_000.0

    cap = load_capture(args.csv, args.map)
    clk_ch = args.map["CLK"]
    lat_ch = args.map["LAT"]
    oe_ch = args.map["OE"]
    addr_channels = [args.map[name] for name in ("A", "B", "C", "D")]
    clk = cap.rises[clk_ch]
    lat = cap.rises[lat_ch]
    oe_falls = cap.falls[oe_ch]
    oe_rises = cap.rises[oe_ch]
    addr_edges = sorted(edge for ch in addr_channels for edge in cap.edges[ch])

    interval_start = args.skip_boundary
    interval_end = max(interval_start, len(lat) - 1 - args.skip_boundary)
    intervals = [
        (lat[i], lat[i + 1])
        for i in range(interval_start, interval_end)
    ]
    if args.max_rows > 0:
        intervals = intervals[:args.max_rows]

    clocks_bad = 0
    lat_not_blanked = 0
    addr_bad_sequence = 0
    active_addr_edges = 0
    active_clk_edges = 0
    interval_oe_bad = 0
    row_clock_addr_changes = 0
    row_clock_addr_only_short_32 = 0
    row_clock_addr_only_short_64 = 0
    row_clock_addr_edges = 0
    row_clock_addr_pulse_widths_ns = []
    row_start_addr_changes = 0
    row_start_addr_edges = 0
    row_start_addr_pulse_widths_ns = []
    addr_edge_counts_by_name = {name: 0 for name in ("A", "B", "C", "D")}
    addr_short32_counts_by_name = {name: 0 for name in ("A", "B", "C", "D")}
    row_start_addr_edge_counts_by_name = {name: 0 for name in ("A", "B", "C", "D")}
    row_start_addr_short32_counts_by_name = {name: 0 for name in ("A", "B", "C", "D")}
    rows_without_oe_active = 0
    row_count = 0
    lat_addr_sequence = []
    first_clk_addr_sequence = []
    min_clk_setup_ns = None
    min_addr_setup_ns = None

    for start, end in intervals:
        row_count += 1
        addr = cap.addr_at(start)
        lat_addr_sequence.append(addr)

        if cap.state_at(start)[oe_ch] != 1:
            lat_not_blanked += 1

        row_clks = in_range(clk, start, end)
        if len(row_clks) != args.cols:
            clocks_bad += 1
        if row_clks:
            first_sample = row_clks[0] + sample_offset
            last_sample = row_clks[-1] + sample_offset
            first_clk_addr = cap.addr_at(first_sample)
            first_clk_addr_sequence.append(first_clk_addr)
            saw_row_start_extra = False
            for name, ch in zip(("A", "B", "C", "D"), addr_channels):
                ch_edges = cap.edges[ch]
                first_edge = bisect.bisect_right(ch_edges, start)
                last_edge = bisect.bisect_left(ch_edges, first_sample)
                edge_count = max(0, last_edge - first_edge)
                bit = 1 << ("ABCD".index(name))
                expected_edges = 1 if ((addr ^ first_clk_addr) & bit) else 0
                extra_edges = max(0, edge_count - expected_edges)
                if extra_edges:
                    saw_row_start_extra = True
                    row_start_addr_edge_counts_by_name[name] += extra_edges
                    row_start_addr_edges += extra_edges
                for edge_idx in range(first_edge, last_edge):
                    edge = ch_edges[edge_idx]
                    next_edge = ch_edges[edge_idx + 1] if edge_idx + 1 < len(ch_edges) else end
                    width_ns = (min(next_edge, first_sample) - edge) * 1_000_000_000.0
                    if width_ns <= 32.0:
                        row_start_addr_short32_counts_by_name[name] += 1
                    row_start_addr_pulse_widths_ns.append(width_ns)
            if saw_row_start_extra:
                row_start_addr_changes += 1
            row_addr_widths_ns = []
            for name, ch in zip(("A", "B", "C", "D"), addr_channels):
                ch_edges = cap.edges[ch]
                first_edge = bisect.bisect_right(ch_edges, first_sample)
                last_edge = bisect.bisect_left(ch_edges, last_sample)
                for edge_idx in range(first_edge, last_edge):
                    edge = ch_edges[edge_idx]
                    next_edge = ch_edges[edge_idx + 1] if edge_idx + 1 < len(ch_edges) else end
                    width_ns = (next_edge - edge) * 1_000_000_000.0
                    addr_edge_counts_by_name[name] += 1
                    if width_ns <= 32.0:
                        addr_short32_counts_by_name[name] += 1
                    row_addr_widths_ns.append(width_ns)
                    row_clock_addr_pulse_widths_ns.append(width_ns)
            if row_addr_widths_ns:
                row_clock_addr_changes += 1
                row_clock_addr_edges += len(row_addr_widths_ns)
                if all(width <= 32.0 for width in row_addr_widths_ns):
                    row_clock_addr_only_short_32 += 1
                if all(width <= 64.0 for width in row_addr_widths_ns):
                    row_clock_addr_only_short_64 += 1
            active_clk_edges += count_edges_during_oe_low(row_clks, oe_falls, oe_rises, start, end)

        falls = in_range(oe_falls, start, end)
        rises = in_range(oe_rises, start, end)
        if not falls or not rises:
            interval_oe_bad += 1
        if not any_low_oe_interval(cap, oe_ch, oe_falls, oe_rises, start, end):
            rows_without_oe_active += 1
        active_addr_edges += count_edges_during_oe_low(addr_edges, oe_falls, oe_rises, start, end)

        if row_clks:
            first_clk = row_clks[0]

            lat_setup = first_clk - start
            lat_setup_ns = lat_setup * 1_000_000_000.0
            if min_clk_setup_ns is None or lat_setup_ns < min_clk_setup_ns:
                min_clk_setup_ns = lat_setup_ns

            prior_edge_idx = bisect.bisect_left(addr_edges, first_clk) - 1
            if prior_edge_idx >= 0 and addr_edges[prior_edge_idx] > start:
                setup = (first_clk - addr_edges[prior_edge_idx]) * 1_000_000_000.0
                if min_addr_setup_ns is None or setup < min_addr_setup_ns:
                    min_addr_setup_ns = setup

    first_clk_addr_bad_sequence = 0
    for old, new in zip(lat_addr_sequence, lat_addr_sequence[1:]):
        if new != ((old + 1) & 0xf):
            addr_bad_sequence += 1
    for old, new in zip(first_clk_addr_sequence, first_clk_addr_sequence[1:]):
        if new != ((old + 1) & 0xf):
            first_clk_addr_bad_sequence += 1

    total_fail = (
        clocks_bad + lat_not_blanked + addr_bad_sequence + active_addr_edges +
        active_clk_edges + interval_oe_bad + row_clock_addr_changes +
        rows_without_oe_active
    )
    verdict = "PASS" if total_fail == 0 and row_count > 0 else "FAIL"

    print(f"control_check={verdict}")
    print(f"rows_checked={row_count}")
    print(f"expected_clocks_per_row={args.cols}")
    print(f"rows_bad_clock_count={clocks_bad}")
    print(f"lat_not_while_oe_blank={lat_not_blanked}")
    print(f"bad_addr_sequence_mod16={addr_bad_sequence}")
    print(f"bad_first_clk_addr_sequence_mod16={first_clk_addr_bad_sequence}")
    print(f"addr_edges_while_oe_active={active_addr_edges}")
    print(f"clk_edges_while_oe_active={active_clk_edges}")
    print(f"rows_missing_oe_edges={interval_oe_bad}")
    print(f"rows_without_oe_active_period={rows_without_oe_active}")
    print(f"rows_with_extra_addr_change_before_first_clk={row_start_addr_changes}")
    if row_start_addr_changes:
        print(f"extra_addr_edges_before_first_clk={row_start_addr_edges}")
        edge_counts = ",".join(
            f"{name}:{row_start_addr_edge_counts_by_name[name]}"
            for name in ("A", "B", "C", "D")
        )
        short_counts = ",".join(
            f"{name}:{row_start_addr_short32_counts_by_name[name]}"
            for name in ("A", "B", "C", "D")
        )
        print(f"extra_addr_edges_before_first_clk_by_signal={edge_counts}")
        print(f"addr_pulse_edges_before_first_clk_le32ns_by_signal={short_counts}")
    print(f"rows_with_addr_change_during_64_clks={row_clock_addr_changes}")
    if row_clock_addr_changes:
        print(f"addr_edges_during_64_clks={row_clock_addr_edges}")
        edge_counts = ",".join(
            f"{name}:{addr_edge_counts_by_name[name]}"
            for name in ("A", "B", "C", "D")
        )
        short_counts = ",".join(
            f"{name}:{addr_short32_counts_by_name[name]}"
            for name in ("A", "B", "C", "D")
        )
        print(f"addr_edges_during_64_clks_by_signal={edge_counts}")
        print(f"addr_pulse_edges_le32ns_by_signal={short_counts}")
        print(f"rows_with_only_short_addr_pulses_le32ns={row_clock_addr_only_short_32}")
        print(f"rows_with_only_short_addr_pulses_le64ns={row_clock_addr_only_short_64}")
    if row_clock_addr_pulse_widths_ns:
        widths = sorted(row_clock_addr_pulse_widths_ns)
        min_width = min(row_clock_addr_pulse_widths_ns)
        med_width = median(row_clock_addr_pulse_widths_ns)
        max_width = max(row_clock_addr_pulse_widths_ns)
        p95_width = widths[int((len(widths) - 1) * 0.95)]
        le32 = sum(1 for width in row_clock_addr_pulse_widths_ns if width <= 32.0)
        le64 = sum(1 for width in row_clock_addr_pulse_widths_ns if width <= 64.0)
        le128 = sum(1 for width in row_clock_addr_pulse_widths_ns if width <= 128.0)
        print(f"addr_pulse_edges_le32ns={le32}")
        print(f"addr_pulse_edges_le64ns={le64}")
        print(f"addr_pulse_edges_le128ns={le128}")
        print(
            "addr_pulse_width_during_64_clks_ns="
            f"{min_width:.1f}/{med_width:.1f}/{p95_width:.1f}/{max_width:.1f}"
        )
    if row_start_addr_pulse_widths_ns:
        widths = sorted(row_start_addr_pulse_widths_ns)
        min_width = min(row_start_addr_pulse_widths_ns)
        med_width = median(row_start_addr_pulse_widths_ns)
        max_width = max(row_start_addr_pulse_widths_ns)
        p95_width = widths[int((len(widths) - 1) * 0.95)]
        le32 = sum(1 for width in row_start_addr_pulse_widths_ns if width <= 32.0)
        le64 = sum(1 for width in row_start_addr_pulse_widths_ns if width <= 64.0)
        print(f"addr_pulse_edges_before_first_clk_le32ns={le32}")
        print(f"addr_pulse_edges_before_first_clk_le64ns={le64}")
        print(
            "addr_pulse_width_before_first_clk_ns="
            f"{min_width:.1f}/{med_width:.1f}/{p95_width:.1f}/{max_width:.1f}"
        )
    if min_clk_setup_ns is not None:
        print(f"min_lat_to_first_clk_ns={min_clk_setup_ns:.1f}")
    if min_addr_setup_ns is not None:
        print(f"min_addr_to_first_clk_ns={min_addr_setup_ns:.1f}")
    if lat_addr_sequence:
        preview = ",".join(str(v) for v in lat_addr_sequence[:32])
        print(f"lat_addr_sequence_mod16_prefix={preview}")
    if first_clk_addr_sequence:
        preview = ",".join(str(v) for v in first_clk_addr_sequence[:32])
        print(f"first_clk_addr_sequence_mod16_prefix={preview}")

    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
