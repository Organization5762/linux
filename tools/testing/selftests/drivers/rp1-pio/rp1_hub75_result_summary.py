#!/usr/bin/env python3
"""Print a compact verdict for one RP1 HUB75 measurement directory."""

import argparse
import re
from pathlib import Path


REMOTE_COUNTER_RE = re.compile(
    r"rate=(?P<rate>[0-9.]+)/s"
)
REMOTE_BW_RE = re.compile(
    r"bytes_per_tick=(?P<bytes>\d+) MiB_s=(?P<mib>[0-9.]+) MB_s=(?P<mb>[0-9.]+)"
)
REMOTE_FPS_RE = re.compile(
    r"ticks_per_frame=(?P<ticks>\d+) panels=(?P<panels>\d+) "
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
LOGIC_FPS_RE = re.compile(
    r"inferred_fps=per_panel:(?P<per>[0-9.]+) aggregate_(?P<panels>\d+)panel:(?P<agg>[0-9.]+)"
)
LOGIC_VERDICT_RE = re.compile(
    r"target_verdict=(?P<verdict>\w+) aggregate_fps:(?P<agg>[0-9.]+) "
    r"target:(?P<target>[0-9.]+) clk_high_over_400ns:(?P<high>\S+) "
    r"clk_low_over_400ns:(?P<low>\S+)"
)
LOGIC_IN_ROW_RE = re.compile(
    r"CLK in_row_rise_period_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
LOGIC_STALL_PHASE_RE = re.compile(
    r"CLK stall_phase_over_400ns=high:(?P<high>\d+) "
    r"low:(?P<low>\d+) high_fraction:(?P<fraction>[0-9.]+)"
)
LOGIC_IN_ROW_STALL_PHASE_RE = re.compile(
    r"CLK in_row_stall_phase_over_400ns=high:(?P<high>\d+) "
    r"low:(?P<low>\d+) high_fraction:(?P<fraction>[0-9.]+)"
)
LOGIC_LAT_OE_RE = re.compile(r"lat_without_oe_high=(?P<count>\d+)")
LOGIC_CLK_COUNT_RE = re.compile(
    r"clocks_between_lat_non_nominal=expected:(?P<expected>\d+) "
    r"count:(?P<count>\d+) total:(?P<total>\d+)"
)
LOGIC_EDGE_RATIO_RE = re.compile(
    r"edge_ratio_per_lat_edge=A:(?P<a>[0-9.]+) B:(?P<b>[0-9.]+) "
    r"C:(?P<c>[0-9.]+) D:(?P<d>[0-9.]+)"
)
CONTROL_VERDICT_RE = re.compile(r"control_check=(?P<verdict>\w+)")
CONTROL_ROWS_RE = re.compile(r"rows_checked=(?P<count>\d+)")
CONTROL_CLOCKS_RE = re.compile(r"rows_bad_clock_count=(?P<count>\d+)")
CONTROL_ADDR_CHATTER_RE = re.compile(
    r"rows_with_addr_change_during_64_clks=(?P<count>\d+)"
)
CONTROL_ROW_START_CHATTER_RE = re.compile(
    r"rows_with_extra_addr_change_before_first_clk=(?P<count>\d+)"
)
CONTROL_ROW_START_EDGES_RE = re.compile(r"extra_addr_edges_before_first_clk=(?P<count>\d+)")
CONTROL_ROW_START_EDGES_BY_SIGNAL_RE = re.compile(
    r"extra_addr_edges_before_first_clk_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ROW_START_SHORT_BY_SIGNAL_RE = re.compile(
    r"addr_pulse_edges_before_first_clk_le32ns_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ADDR_EDGES_RE = re.compile(r"addr_edges_during_64_clks=(?P<count>\d+)")
CONTROL_ADDR_EDGES_BY_SIGNAL_RE = re.compile(
    r"addr_edges_during_64_clks_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ADDR_SHORT_BY_SIGNAL_RE = re.compile(
    r"addr_pulse_edges_le32ns_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ADDR_WIDTH_RE = re.compile(
    r"addr_pulse_width_during_64_clks_ns=(?P<widths>[^\n]+)"
)
CONTROL_LAT_SETUP_RE = re.compile(r"min_lat_to_first_clk_ns=(?P<ns>[0-9.]+)")
CONTROL_ADDR_SETUP_RE = re.compile(r"min_addr_to_first_clk_ns=(?P<ns>[0-9.]+)")
EXPECTED_ADDR_EDGE_SHARE = {
    "A": 8 / 15,
    "B": 4 / 15,
    "C": 2 / 15,
    "D": 1 / 15,
}


def find_match(pattern, text):
    match = pattern.search(text)
    return match.groupdict() if match else None


def parse_signal_counts(text):
    counts = {}
    if not text:
        return counts
    for item in text.split(","):
        name, sep, value = item.partition(":")
        if not sep:
            continue
        try:
            counts[name.strip()] = int(value, 0)
        except ValueError:
            continue
    return counts


def dominant_signal_metrics(counts):
    if not counts:
        return None, None, None
    total = sum(counts.values())
    if total <= 0:
        return None, 0, 0.0
    signal, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return signal, count, count / total


def dominant_victim_metrics(counts):
    if not counts:
        return None, None, None, None
    total = sum(counts.values())
    if total <= 0:
        return None, 0, 0.0, 0.0

    best_signal = None
    best_count = None
    best_share = None
    best_amplification = None
    for signal, count in counts.items():
        expected_share = EXPECTED_ADDR_EDGE_SHARE.get(signal)
        if not expected_share:
            continue
        share = count / total
        amplification = share / expected_share
        if (
            best_signal is None
            or amplification > best_amplification
            or (amplification == best_amplification and signal > best_signal)
        ):
            best_signal = signal
            best_count = count
            best_share = share
            best_amplification = amplification
    return best_signal, best_count, best_share, best_amplification


def read_text(path):
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement_dir")
    args = parser.parse_args()

    outdir = Path(args.measurement_dir)
    remote = read_text(outdir / "remote.txt")
    stats = read_text(outdir / "stats.txt")
    control = read_text(outdir / "control.txt")

    counter = find_match(REMOTE_COUNTER_RE, remote)
    remote_bw = find_match(REMOTE_BW_RE, remote)
    remote_fps = find_match(REMOTE_FPS_RE, remote)
    logic_fps = find_match(LOGIC_FPS_RE, stats)
    logic_verdict = find_match(LOGIC_VERDICT_RE, stats)
    logic_in_row = find_match(LOGIC_IN_ROW_RE, stats)
    logic_stall_phase = find_match(LOGIC_STALL_PHASE_RE, stats)
    logic_in_row_stall_phase = find_match(LOGIC_IN_ROW_STALL_PHASE_RE, stats)
    logic_lat_oe = find_match(LOGIC_LAT_OE_RE, stats)
    logic_clk_count = find_match(LOGIC_CLK_COUNT_RE, stats)
    logic_edge_ratio = find_match(LOGIC_EDGE_RATIO_RE, stats)
    control_verdict = find_match(CONTROL_VERDICT_RE, control)
    control_rows = find_match(CONTROL_ROWS_RE, control)
    control_clocks = find_match(CONTROL_CLOCKS_RE, control)
    control_chatter = find_match(CONTROL_ADDR_CHATTER_RE, control)
    control_row_start_chatter = find_match(CONTROL_ROW_START_CHATTER_RE, control)
    control_row_start_edges = find_match(CONTROL_ROW_START_EDGES_RE, control)
    control_row_start_edges_by_signal = find_match(CONTROL_ROW_START_EDGES_BY_SIGNAL_RE, control)
    control_row_start_short_by_signal = find_match(CONTROL_ROW_START_SHORT_BY_SIGNAL_RE, control)
    control_addr_edges = find_match(CONTROL_ADDR_EDGES_RE, control)
    control_addr_edges_by_signal = find_match(CONTROL_ADDR_EDGES_BY_SIGNAL_RE, control)
    control_addr_short_by_signal = find_match(CONTROL_ADDR_SHORT_BY_SIGNAL_RE, control)
    control_addr_width = find_match(CONTROL_ADDR_WIDTH_RE, control)
    control_lat_setup = find_match(CONTROL_LAT_SETUP_RE, control)
    control_addr_setup = find_match(CONTROL_ADDR_SETUP_RE, control)
    control_addr_edges_by_signal_counts = parse_signal_counts(
        control_addr_edges_by_signal["signals"] if control_addr_edges_by_signal else ""
    )
    control_row_start_edges_by_signal_counts = parse_signal_counts(
        control_row_start_edges_by_signal["signals"] if control_row_start_edges_by_signal else ""
    )
    control_addr_short_by_signal_counts = parse_signal_counts(
        control_addr_short_by_signal["signals"] if control_addr_short_by_signal else ""
    )
    control_row_start_short_by_signal_counts = parse_signal_counts(
        control_row_start_short_by_signal["signals"] if control_row_start_short_by_signal else ""
    )
    dominant_row_start_signal, dominant_row_start_count, dominant_row_start_share = dominant_signal_metrics(
        control_row_start_edges_by_signal_counts
    )
    dominant_row_start_short_signal, dominant_row_start_short_count, dominant_row_start_short_share = dominant_signal_metrics(
        control_row_start_short_by_signal_counts
    )
    victim_row_start_signal, victim_row_start_count, victim_row_start_share, victim_row_start_amplification = (
        dominant_victim_metrics(control_row_start_edges_by_signal_counts)
    )
    victim_row_start_short_signal, victim_row_start_short_count, victim_row_start_short_share, victim_row_start_short_amplification = (
        dominant_victim_metrics(control_row_start_short_by_signal_counts)
    )
    dominant_addr_signal, dominant_addr_count, dominant_addr_share = dominant_signal_metrics(
        control_addr_edges_by_signal_counts
    )
    dominant_short_signal, dominant_short_count, dominant_short_share = dominant_signal_metrics(
        control_addr_short_by_signal_counts
    )
    victim_addr_signal, victim_addr_count, victim_addr_share, victim_addr_amplification = (
        dominant_victim_metrics(control_addr_edges_by_signal_counts)
    )
    victim_short_signal, victim_short_count, victim_short_share, victim_short_amplification = (
        dominant_victim_metrics(control_addr_short_by_signal_counts)
    )

    print(f"summary_dir={outdir}")
    if remote_fps:
        print(
            "remote_counter="
            f"verdict:{remote_fps['verdict']} "
            f"aggregate_fps:{float(remote_fps['agg']):.3f} "
            f"per_panel_fps:{float(remote_fps['per']):.3f} "
            f"ticks_per_frame:{remote_fps['ticks']}"
        )
    elif counter:
        print(f"remote_counter=rate:{float(counter['rate']):.3f}/s")
    else:
        print("remote_counter=missing")

    if remote_bw:
        print(
            "remote_bandwidth="
            f"bytes_per_tick:{remote_bw['bytes']} "
            f"MiB_s:{float(remote_bw['mib']):.3f} "
            f"MB_s:{float(remote_bw['mb']):.3f}"
        )

    if logic_verdict:
        print(
            "logic_timing="
            f"verdict:{logic_verdict['verdict']} "
            f"aggregate_fps:{float(logic_verdict['agg']):.3f} "
            f"clk_high_over_400ns:{logic_verdict['high']} "
            f"clk_low_over_400ns:{logic_verdict['low']}"
        )
    elif logic_fps:
        print(
            "logic_timing="
            f"aggregate_fps:{float(logic_fps['agg']):.3f} "
            f"per_panel_fps:{float(logic_fps['per']):.3f}"
        )
    else:
        print("logic_timing=missing")

    if logic_in_row:
        print(
            "logic_in_row_clk="
            f"rise_period_over_100ns:{logic_in_row['over100']} "
            f"rise_period_over_200ns:{logic_in_row['over200']} "
            f"rise_period_over_400ns:{logic_in_row['over400']}"
        )
    if logic_stall_phase:
        print(
            "logic_stall_phase_400ns="
            f"high:{logic_stall_phase['high']} "
            f"low:{logic_stall_phase['low']} "
            f"high_fraction:{float(logic_stall_phase['fraction']):.3f}"
        )
    if logic_in_row_stall_phase:
        print(
            "logic_in_row_stall_phase_400ns="
            f"high:{logic_in_row_stall_phase['high']} "
            f"low:{logic_in_row_stall_phase['low']} "
            f"high_fraction:{float(logic_in_row_stall_phase['fraction']):.3f}"
        )
    if logic_lat_oe:
        print(f"logic_lat_without_oe_high={logic_lat_oe['count']}")
    if logic_clk_count:
        print(
            "logic_clocks_between_lat="
            f"expected:{logic_clk_count['expected']} "
            f"non_nominal:{logic_clk_count['count']} "
            f"total:{logic_clk_count['total']}"
        )
    if logic_edge_ratio:
        print(
            "logic_edge_ratio_per_lat_edge="
            f"A:{float(logic_edge_ratio['a']):.3f} "
            f"B:{float(logic_edge_ratio['b']):.3f} "
            f"C:{float(logic_edge_ratio['c']):.3f} "
            f"D:{float(logic_edge_ratio['d']):.3f}"
        )

    if control_verdict:
        print(f"control_check={control_verdict['verdict']}")
    if control_rows or control_clocks or control_chatter:
        print(
            "control_rows="
            f"checked:{control_rows['count'] if control_rows else 'n/a'} "
            f"row_start_chatter:{control_row_start_chatter['count'] if control_row_start_chatter else 'n/a'} "
            f"bad_clock_count:{control_clocks['count'] if control_clocks else 'n/a'} "
            f"addr_chatter:{control_chatter['count'] if control_chatter else 'n/a'}"
        )
    if control_row_start_edges:
        print(f"control_addr_edges_before_first_clk={control_row_start_edges['count']}")
    if control_row_start_edges_by_signal:
        print(f"control_addr_edges_before_first_clk_by_signal={control_row_start_edges_by_signal['signals']}")
    if dominant_row_start_signal:
        print(
            "control_extra_addr_edges_before_first_clk_dominant="
            f"{dominant_row_start_signal}:{dominant_row_start_count} "
            f"share:{dominant_row_start_share:.3f}"
        )
    if victim_row_start_signal:
        print(
            "control_extra_addr_edges_before_first_clk_victim="
            f"{victim_row_start_signal} amplification:{victim_row_start_amplification:.3f} "
            f"raw:{victim_row_start_count} share:{victim_row_start_share:.3f}"
        )
    if control_row_start_short_by_signal:
        print(
            "control_addr_short_edges_before_first_clk_le32ns_by_signal="
            f"{control_row_start_short_by_signal['signals']}"
        )
    if dominant_row_start_short_signal:
        print(
            "control_addr_short_edges_before_first_clk_le32ns_dominant="
            f"{dominant_row_start_short_signal}:{dominant_row_start_short_count} "
            f"share:{dominant_row_start_short_share:.3f}"
        )
    if victim_row_start_short_signal:
        print(
            "control_addr_short_edges_before_first_clk_le32ns_victim="
            f"{victim_row_start_short_signal} amplification:{victim_row_start_short_amplification:.3f} "
            f"raw:{victim_row_start_short_count} share:{victim_row_start_short_share:.3f}"
        )
    if control_addr_edges:
        print(f"control_addr_edges_during_64_clks={control_addr_edges['count']}")
    if control_addr_edges_by_signal:
        print(f"control_addr_edges_by_signal={control_addr_edges_by_signal['signals']}")
    if dominant_addr_signal:
        print(
            "control_addr_edges_dominant="
            f"{dominant_addr_signal}:{dominant_addr_count} "
            f"share:{dominant_addr_share:.3f}"
        )
    if victim_addr_signal:
        print(
            "control_addr_edges_victim="
            f"{victim_addr_signal} amplification:{victim_addr_amplification:.3f} "
            f"raw:{victim_addr_count} share:{victim_addr_share:.3f}"
        )
    if control_addr_short_by_signal:
        print(f"control_addr_short_edges_le32ns_by_signal={control_addr_short_by_signal['signals']}")
    if dominant_short_signal:
        print(
            "control_addr_short_edges_le32ns_dominant="
            f"{dominant_short_signal}:{dominant_short_count} "
            f"share:{dominant_short_share:.3f}"
        )
    if victim_short_signal:
        print(
            "control_addr_short_edges_le32ns_victim="
            f"{victim_short_signal} amplification:{victim_short_amplification:.3f} "
            f"raw:{victim_short_count} share:{victim_short_share:.3f}"
        )
    if control_addr_width:
        print(f"control_addr_pulse_width_ns={control_addr_width['widths']}")
    if control_lat_setup or control_addr_setup:
        print(
            "control_setup_ns="
            f"lat_to_first_clk:{control_lat_setup['ns'] if control_lat_setup else 'n/a'} "
            f"addr_to_first_clk:{control_addr_setup['ns'] if control_addr_setup else 'n/a'}"
        )

    if remote_fps and logic_verdict:
        remote_pass = remote_fps["verdict"] == "PASS"
        logic_pass = logic_verdict["verdict"] == "PASS"
        clock_count_pass = not logic_clk_count or logic_clk_count["count"] == "0"
        control_pass = not control_verdict or control_verdict["verdict"] == "PASS"
        overall = "PASS" if remote_pass and logic_pass and clock_count_pass and control_pass else "MISS"
        skew = float(remote_fps["agg"]) - float(logic_verdict["agg"])
        print(f"overall={overall} remote_minus_logic_fps={skew:.3f}")


if __name__ == "__main__":
    main()
