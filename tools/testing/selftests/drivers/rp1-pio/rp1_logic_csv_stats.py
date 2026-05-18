#!/usr/bin/env python3
"""Summarize Saleae raw digital CSV timing for RP1 HUB75 experiments."""

import argparse
import bisect
import csv
import statistics


SIGNALS = ("CLK", "LAT", "OE", "A", "B", "C", "D")
DEFAULT_MAP = {name: i for i, name in enumerate(SIGNALS)}


def parse_signal_map(value):
    if not value:
        return DEFAULT_MAP.copy()

    mapping = {}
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


def median_or_none(values):
    return statistics.median(values) if values else None


def ns(value):
    return value * 1_000_000_000.0


def count_over_ns(values, threshold_ns):
    threshold_s = threshold_ns / 1_000_000_000.0

    return sum(1 for v in values if v > threshold_s)


def fraction(part, total):
    return (part / total) if total else 0.0


def count_between(sorted_values, start, end):
    return bisect.bisect_left(sorted_values, end) - bisect.bisect_right(sorted_values, start)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", help="Saleae raw digital.csv export")
    parser.add_argument("--cols", type=int, default=64,
                        help="expected shifted clocks between LAT pulses")
    parser.add_argument("--rows", type=int, default=32,
                        help="HUB75 row-address count per PWM plane")
    parser.add_argument("--planes", type=int, default=11,
                        help="PWM planes per frame")
    parser.add_argument("--panels", type=int, default=4,
                        help="parallel panels represented by one captured scan")
    parser.add_argument("--target-aggregate-fps", type=float, default=1200.0)
    parser.add_argument("--map", type=parse_signal_map, default=DEFAULT_MAP,
                        help="signal-to-CSV-column map, e.g. CLK:0,LAT:1,OE:2,A:3,B:4,C:5,D:6")
    args = parser.parse_args()
    with open(args.csv, newline="") as f:
        header = next(csv.reader(f))
    csv_channel_count = max(0, len(header) - 1)
    signal_map = {
        name: channel
        for name, channel in args.map.items()
        if channel < csv_channel_count
    }
    for required in ("CLK", "LAT"):
        if required not in signal_map:
            raise SystemExit(f"{required} is required in the signal map")
    channel_count = csv_channel_count
    names_by_channel = {ch: name for name, ch in signal_map.items()}
    signal_channel_by_name = signal_map

    edges = {i: [] for i in range(channel_count)}
    rises = {i: [] for i in range(channel_count)}
    falls = {i: [] for i in range(channel_count)}

    with open(args.csv, newline="") as f:
        rows = csv.reader(f)
        next(rows)
        prev = None
        first = None
        last = None
        samples = 0

        for row in rows:
            t = float(row[0])
            values = [int(v) for v in row[1:1 + channel_count]]
            if first is None:
                first = t
            if prev is not None:
                _, old = prev
                for i, (a, b) in enumerate(zip(old, values)):
                    if a == b:
                        continue
                    edges[i].append(t)
                    if b:
                        rises[i].append(t)
                    else:
                        falls[i].append(t)
            prev = (t, values)
            last = t
            samples += 1

    print(f"samples={samples} span_s={last - first:.9f}")

    for i in range(channel_count):
        name = names_by_channel.get(i, f"CH{i}")
        print(f"{name}: edges={len(edges[i])} rises={len(rises[i])} falls={len(falls[i])}")
        if len(rises[i]) > 2:
            periods = [b - a for a, b in zip(rises[i], rises[i][1:])]
            freqs = [1.0 / p for p in periods if p > 0]
            print(
                "  rise_period_ns="
                f"{ns(min(periods)):.1f}/{ns(median_or_none(periods)):.1f}/{ns(max(periods)):.1f} "
                f"median_mhz={median_or_none(freqs) / 1_000_000.0:.3f}"
            )
            if i == signal_channel_by_name["CLK"]:
                print(
                    "  rise_period_over="
                    f"100ns:{count_over_ns(periods, 100)} "
                    f"200ns:{count_over_ns(periods, 200)} "
                    f"400ns:{count_over_ns(periods, 400)}"
                )
        if name not in ("CLK", "LAT", "OE") and len(edges[i]) > 2:
            intervals = [b - a for a, b in zip(edges[i], edges[i][1:])]
            print(
                "  edge_interval_ns="
                f"{ns(min(intervals)):.1f}/{ns(median_or_none(intervals)):.1f}/"
                f"{ns(max(intervals)):.1f}"
            )
            print(
                "  edge_interval_le="
                f"16ns:{sum(1 for value in intervals if ns(value) <= 16.0)} "
                f"32ns:{sum(1 for value in intervals if ns(value) <= 32.0)} "
                f"64ns:{sum(1 for value in intervals if ns(value) <= 64.0)} "
                f"128ns:{sum(1 for value in intervals if ns(value) <= 128.0)}"
            )

    clk_ch = signal_channel_by_name["CLK"]
    lat_ch = signal_channel_by_name["LAT"]
    oe_ch = signal_channel_by_name.get("OE")
    clk_rises = rises[clk_ch]
    clk_falls = falls[clk_ch]
    lat_edge_count = len(edges[lat_ch])
    if lat_edge_count and all(signal in signal_channel_by_name for signal in ("A", "B", "C", "D")):
        ratios = []
        for signal in ("A", "B", "C", "D"):
            ch = signal_channel_by_name[signal]
            ratios.append(f"{signal}:{len(edges[ch]) / lat_edge_count:.3f}")
        print("edge_ratio_per_lat_edge=" + " ".join(ratios))

    clk_high_over_400 = None
    clk_low_over_400 = None
    if len(clk_rises) > 2 and clk_falls:
        highs = []
        lows = []
        in_row_periods = []
        row_tail_periods = []
        in_row_highs = []
        row_tail_highs = []
        in_row_lows = []
        row_tail_lows = []
        fi = 0
        for rt in clk_rises:
            while fi < len(clk_falls) and clk_falls[fi] < rt:
                fi += 1
            if fi < len(clk_falls):
                fall = clk_falls[fi]
                high = fall - rt
                highs.append(high)
                if count_between(rises[lat_ch], rt, fall):
                    row_tail_highs.append(high)
                else:
                    in_row_highs.append(high)

        ri = 0
        for ft in clk_falls:
            while ri < len(clk_rises) and clk_rises[ri] < ft:
                ri += 1
            if ri < len(clk_rises):
                rise = clk_rises[ri]
                low = rise - ft
                lows.append(low)
                if count_between(rises[lat_ch], ft, rise):
                    row_tail_lows.append(low)
                else:
                    in_row_lows.append(low)

        for a, b in zip(clk_rises, clk_rises[1:]):
            period = b - a
            if count_between(rises[lat_ch], a, b):
                row_tail_periods.append(period)
            else:
                in_row_periods.append(period)

        clk_high_over_400 = count_over_ns(highs, 400)
        clk_low_over_400 = count_over_ns(lows, 400)
        clk_over_400_total = clk_high_over_400 + clk_low_over_400
        print(
            "CLK high_ns="
            f"{ns(min(highs)):.1f}/{ns(median_or_none(highs)):.1f}/{ns(max(highs)):.1f}"
        )
        print(
            "CLK low_ns="
            f"{ns(min(lows)):.1f}/{ns(median_or_none(lows)):.1f}/{ns(max(lows)):.1f}"
        )
        print(
            "CLK high_over="
            f"100ns:{count_over_ns(highs, 100)} "
            f"200ns:{count_over_ns(highs, 200)} "
            f"400ns:{count_over_ns(highs, 400)}"
        )
        print(
            "CLK low_over="
            f"100ns:{count_over_ns(lows, 100)} "
            f"200ns:{count_over_ns(lows, 200)} "
            f"400ns:{count_over_ns(lows, 400)}"
        )
        print(
            "CLK stall_phase_over_400ns="
            f"high:{clk_high_over_400} low:{clk_low_over_400} "
            f"high_fraction:{fraction(clk_high_over_400, clk_over_400_total):.3f}"
        )
        if in_row_periods:
            print(
                "CLK in_row_rise_period_ns="
                f"{ns(min(in_row_periods)):.1f}/{ns(median_or_none(in_row_periods)):.1f}/"
                f"{ns(max(in_row_periods)):.1f}"
            )
            print(
                "CLK in_row_rise_period_over="
                f"100ns:{count_over_ns(in_row_periods, 100)} "
                f"200ns:{count_over_ns(in_row_periods, 200)} "
                f"400ns:{count_over_ns(in_row_periods, 400)}"
            )
        if row_tail_periods:
            print(
                "CLK row_tail_rise_period_ns="
                f"{ns(min(row_tail_periods)):.1f}/{ns(median_or_none(row_tail_periods)):.1f}/"
                f"{ns(max(row_tail_periods)):.1f}"
            )
            print(
                "CLK row_tail_rise_period_over="
                f"100ns:{count_over_ns(row_tail_periods, 100)} "
                f"200ns:{count_over_ns(row_tail_periods, 200)} "
                f"400ns:{count_over_ns(row_tail_periods, 400)}"
            )
        if in_row_highs:
            in_row_high_over_400 = count_over_ns(in_row_highs, 400)
            print(
                "CLK in_row_high_over="
                f"100ns:{count_over_ns(in_row_highs, 100)} "
                f"200ns:{count_over_ns(in_row_highs, 200)} "
                f"400ns:{in_row_high_over_400}"
            )
        if in_row_lows:
            in_row_low_over_400 = count_over_ns(in_row_lows, 400)
            print(
                "CLK in_row_low_over="
                f"100ns:{count_over_ns(in_row_lows, 100)} "
                f"200ns:{count_over_ns(in_row_lows, 200)} "
                f"400ns:{in_row_low_over_400}"
            )
        if in_row_highs or in_row_lows:
            high_count = count_over_ns(in_row_highs, 400)
            low_count = count_over_ns(in_row_lows, 400)
            total_count = high_count + low_count
            print(
                "CLK in_row_stall_phase_over_400ns="
                f"high:{high_count} low:{low_count} "
                f"high_fraction:{fraction(high_count, total_count):.3f}"
            )

    for signal in ("LAT", "A", "B"):
        if signal not in signal_channel_by_name:
            continue
        ch = signal_channel_by_name[signal]
        setup = []
        edge_index = 0
        ch_edges = edges[ch]
        for rt in clk_rises:
            while edge_index < len(ch_edges) and ch_edges[edge_index] < rt:
                edge_index += 1
            if edge_index:
                setup.append(rt - ch_edges[edge_index - 1])
        if setup:
            print(
                f"{signal}_to_next_clk_setup_ns="
                f"{ns(min(setup)):.1f}/{ns(median_or_none(setup)):.1f}/{ns(max(setup)):.1f}"
            )

    if rises[lat_ch]:
        prev_clk_to_lat = []
        lat_to_next_clk = []
        lat_width = []
        oe_rise_to_lat = []
        lat_without_oe_high = 0
        clocks_between_lat = []
        non_nominal = None
        last_clk_index = None

        for lat_rise in rises[lat_ch]:
            clk_index = bisect.bisect_left(clk_rises, lat_rise)
            if clk_index:
                prev_clk_to_lat.append(lat_rise - clk_rises[clk_index - 1])
            if clk_index < len(clk_rises):
                lat_to_next_clk.append(clk_rises[clk_index] - lat_rise)
            fall_index = bisect.bisect_left(falls[lat_ch], lat_rise)
            if fall_index < len(falls[lat_ch]):
                lat_width.append(falls[lat_ch][fall_index] - lat_rise)
            if oe_ch is not None:
                oe_rise_index = bisect.bisect_left(rises[oe_ch], lat_rise)
                oe_fall_index = bisect.bisect_left(falls[oe_ch], lat_rise)
                if oe_rise_index and (
                    oe_fall_index == 0 or falls[oe_ch][oe_fall_index - 1] < rises[oe_ch][oe_rise_index - 1]
                ):
                    oe_rise_to_lat.append(lat_rise - rises[oe_ch][oe_rise_index - 1])
                else:
                    lat_without_oe_high += 1
            if last_clk_index is not None:
                clocks_between_lat.append(clk_index - last_clk_index)
            last_clk_index = clk_index
        lat_periods = [b - a for a, b in zip(rises[lat_ch], rises[lat_ch][1:])]

        if prev_clk_to_lat:
            print(
                "prev_clk_to_lat_ns="
                f"{ns(min(prev_clk_to_lat)):.1f}/{ns(median_or_none(prev_clk_to_lat)):.1f}/"
                f"{ns(max(prev_clk_to_lat)):.1f}"
            )
        if lat_to_next_clk:
            print(
                "lat_to_next_clk_ns="
                f"{ns(min(lat_to_next_clk)):.1f}/{ns(median_or_none(lat_to_next_clk)):.1f}/"
                f"{ns(max(lat_to_next_clk)):.1f}"
            )
        if lat_width:
            print(
                "lat_width_ns="
                f"{ns(min(lat_width)):.1f}/{ns(median_or_none(lat_width)):.1f}/{ns(max(lat_width)):.1f}"
            )
        if oe_rise_to_lat:
            print(
                "oe_rise_to_lat_ns="
                f"{ns(min(oe_rise_to_lat)):.1f}/{ns(median_or_none(oe_rise_to_lat)):.1f}/"
                f"{ns(max(oe_rise_to_lat)):.1f}"
            )
        if oe_ch is not None:
            print(f"lat_without_oe_high={lat_without_oe_high}")
        if clocks_between_lat:
            print(
                "clocks_between_lat="
                f"{min(clocks_between_lat)}/{median_or_none(clocks_between_lat):.0f}/{max(clocks_between_lat)}"
            )
            non_nominal = sum(1 for count in clocks_between_lat if count != args.cols)
            print(
                "clocks_between_lat_non_nominal="
                f"expected:{args.cols} count:{non_nominal} total:{len(clocks_between_lat)}"
            )
        if lat_periods:
            rowplane_s = median_or_none(lat_periods)
            per_panel_fps = 1.0 / (rowplane_s * args.rows * args.planes)
            print(
                "lat_period_ns="
                f"{ns(min(lat_periods)):.1f}/{ns(rowplane_s):.1f}/{ns(max(lat_periods)):.1f}"
            )
            print(
                "inferred_fps="
                f"per_panel:{per_panel_fps:.3f} "
                f"aggregate_{args.panels}panel:{per_panel_fps * args.panels:.3f}"
            )
            print(
                "inferred_fps_note=median_lat_period_only; "
                "use remote_counter for full-frame FPS when copy/expand gaps exist"
            )
            aggregate_fps = per_panel_fps * args.panels
            clock_count_ok = non_nominal in (None, 0)
            verdict = "PASS" if aggregate_fps >= args.target_aggregate_fps and clock_count_ok else "MISS"
            print(
                "target_verdict="
                f"{verdict} aggregate_fps:{aggregate_fps:.3f} "
                f"target:{args.target_aggregate_fps:.3f} "
                f"clk_high_over_400ns:{clk_high_over_400 if clk_high_over_400 is not None else 'n/a'} "
                f"clk_low_over_400ns:{clk_low_over_400 if clk_low_over_400 is not None else 'n/a'} "
                f"clock_count_non_nominal:{non_nominal if non_nominal is not None else 'n/a'}"
            )


if __name__ == "__main__":
    main()
