#!/usr/bin/env python3
"""Summarize an RP1 HUB75 measurement suite into one TSV table."""

import argparse
import re
from pathlib import Path


REMOTE_FPS_RE = re.compile(
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
REMOTE_BW_RE = re.compile(r"bytes_per_tick=(?P<bytes>\d+) MiB_s=(?P<mib>[0-9.]+)")
LOGIC_FPS_RE = re.compile(
    r"target_verdict=(?P<verdict>\w+) aggregate_fps:(?P<agg>[0-9.]+) "
    r"target:(?P<target>[0-9.]+) clk_high_over_400ns:(?P<high>\S+) "
    r"clk_low_over_400ns:(?P<low>\S+)"
)
IN_ROW_PERIOD_RE = re.compile(
    r"CLK in_row_rise_period_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
IN_ROW_STALL_PHASE_RE = re.compile(
    r"CLK in_row_stall_phase_over_400ns=high:(?P<high>\d+) "
    r"low:(?P<low>\d+) high_fraction:(?P<fraction>[0-9.]+)"
)
LAT_OE_RE = re.compile(r"lat_without_oe_high=(?P<count>\d+)")
CONTROL_VERDICT_RE = re.compile(r"control_check=(?P<verdict>\w+)")
CONTROL_ROW_START_CHATTER_RE = re.compile(
    r"rows_with_extra_addr_change_before_first_clk=(?P<count>\d+)"
)
CONTROL_ADDR_SETUP_RE = re.compile(r"min_addr_to_first_clk_ns=(?P<ns>[0-9.]+)")
CONTROL_ROWS_RE = re.compile(r"rows_checked=(?P<count>\d+)")
CONTROL_BAD_CLOCKS_RE = re.compile(r"rows_bad_clock_count=(?P<count>\d+)")
CONTROL_ADDR_CHATTER_RE = re.compile(
    r"rows_with_addr_change_during_64_clks=(?P<count>\d+)"
)
CONTROL_ADDR_EDGES_BY_SIGNAL_RE = re.compile(
    r"addr_edges_during_64_clks_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ADDR_SHORT_BY_SIGNAL_RE = re.compile(
    r"addr_pulse_edges_le32ns_by_signal=(?P<signals>[^\n]+)"
)
EXPECTED_ADDR_EDGE_SHARE = {
    "A": 8 / 15,
    "B": 4 / 15,
    "C": 2 / 15,
    "D": 1 / 15,
}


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


def dominant_signal_summary(text):
    counts = parse_signal_counts(text)
    if not counts:
        return ""
    total = sum(counts.values())
    if total <= 0:
        return ""
    signal, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return f"{signal}:{count}:{count / total:.3f}"


def victim_signal_summary(text):
    counts = parse_signal_counts(text)
    if not counts:
        return ""
    total = sum(counts.values())
    if total <= 0:
        return ""

    best_signal = ""
    best_amplification = -1.0
    for signal, count in counts.items():
        expected_share = EXPECTED_ADDR_EDGE_SHARE.get(signal)
        if not expected_share:
            continue
        amplification = (count / total) / expected_share
        if amplification > best_amplification or (
            amplification == best_amplification and signal > best_signal
        ):
            best_signal = signal
            best_amplification = amplification
    return f"{best_signal}:{best_amplification:.3f}x" if best_signal else ""


def read_text(path):
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def match(pattern, text):
    found = pattern.search(text)
    return found.groupdict() if found else {}


def candidate_name(path):
    name = path.name
    return name.split("-", 1)[1] if name[:2].isdigit() and "-" in name else name


def collect_outdirs(paths):
    outdirs = []
    for raw_path in paths:
        root = Path(raw_path)
        if (root / "remote.txt").exists():
            outdirs.append(root)
            continue
        outdirs.extend(sorted(p for p in root.iterdir() if p.is_dir() and (p / "remote.txt").exists()))
    return outdirs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite_dir", nargs="+")
    args = parser.parse_args()

    print(
        "candidate\tremote_agg_fps\tremote_verdict\tlogic_agg_fps\t"
        "logic_verdict\tin_row_period_over_400ns\tin_row_high_stalls_400ns\t"
        "in_row_low_stalls_400ns\tin_row_high_stall_fraction\tlat_without_oe_high\t"
        "control_verdict\trows_checked\trows_bad_clock_count\trow_start_chatter_rows\taddr_chatter_rows\t"
        "addr_chatter_by_signal\taddr_chatter_dominant\taddr_chatter_victim\t"
        "addr_short_dominant\taddr_short_victim\t"
        "min_addr_to_first_clk_ns\tremote_mib_s"
    )
    outdirs = collect_outdirs(args.suite_dir)

    for outdir in outdirs:
        remote = read_text(outdir / "remote.txt")
        stats = read_text(outdir / "stats.txt")
        control = read_text(outdir / "control.txt")
        remote_fps = match(REMOTE_FPS_RE, remote)
        remote_bw = match(REMOTE_BW_RE, remote)
        logic_fps = match(LOGIC_FPS_RE, stats)
        in_row = match(IN_ROW_PERIOD_RE, stats)
        phase = match(IN_ROW_STALL_PHASE_RE, stats)
        lat_oe = match(LAT_OE_RE, stats)
        control_verdict = match(CONTROL_VERDICT_RE, control)
        control_row_start_chatter = match(CONTROL_ROW_START_CHATTER_RE, control)
        control_addr_setup = match(CONTROL_ADDR_SETUP_RE, control)
        control_rows = match(CONTROL_ROWS_RE, control)
        control_bad_clocks = match(CONTROL_BAD_CLOCKS_RE, control)
        control_chatter = match(CONTROL_ADDR_CHATTER_RE, control)
        control_chatter_by_signal = match(CONTROL_ADDR_EDGES_BY_SIGNAL_RE, control)
        control_short_by_signal = match(CONTROL_ADDR_SHORT_BY_SIGNAL_RE, control)
        dominant_chatter = dominant_signal_summary(control_chatter_by_signal.get("signals", ""))
        victim_chatter = victim_signal_summary(control_chatter_by_signal.get("signals", ""))
        dominant_short = dominant_signal_summary(control_short_by_signal.get("signals", ""))
        victim_short = victim_signal_summary(control_short_by_signal.get("signals", ""))
        print(
            f"{candidate_name(outdir)}\t"
            f"{remote_fps.get('agg', '')}\t"
            f"{remote_fps.get('verdict', '')}\t"
            f"{logic_fps.get('agg', '')}\t"
            f"{logic_fps.get('verdict', '')}\t"
            f"{in_row.get('over400', '')}\t"
            f"{phase.get('high', '')}\t"
            f"{phase.get('low', '')}\t"
            f"{phase.get('fraction', '')}\t"
            f"{lat_oe.get('count', '')}\t"
            f"{control_verdict.get('verdict', '')}\t"
            f"{control_rows.get('count', '')}\t"
            f"{control_bad_clocks.get('count', '')}\t"
            f"{control_row_start_chatter.get('count', '')}\t"
            f"{control_chatter.get('count', '')}\t"
            f"{control_chatter_by_signal.get('signals', '')}\t"
            f"{dominant_chatter}\t"
            f"{victim_chatter}\t"
            f"{dominant_short}\t"
            f"{victim_short}\t"
            f"{control_addr_setup.get('ns', '')}\t"
            f"{remote_bw.get('mib', '')}"
        )


if __name__ == "__main__":
    main()
