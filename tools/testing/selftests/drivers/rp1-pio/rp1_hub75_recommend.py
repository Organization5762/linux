#!/usr/bin/env python3
"""Recommend the next RP1 HUB75 direct-RIO candidate from suite output."""

import argparse
import re
from dataclasses import dataclass
from pathlib import Path


TARGET_FPS_RE = re.compile(
    r"target_verdict=(?P<verdict>\w+) aggregate_fps:(?P<agg>[0-9.]+) "
    r"target:(?P<target>[0-9.]+) clk_high_over_400ns:(?P<high>\S+) "
    r"clk_low_over_400ns:(?P<low>\S+)"
)
IN_ROW_PERIOD_RE = re.compile(
    r"CLK in_row_rise_period_over=100ns:(?P<over100>\d+) "
    r"200ns:(?P<over200>\d+) 400ns:(?P<over400>\d+)"
)
IN_ROW_STALL_RE = re.compile(
    r"CLK in_row_stall_phase_over_400ns=high:(?P<high>\d+) "
    r"low:(?P<low>\d+) high_fraction:(?P<fraction>[0-9.]+)"
)
LAT_OE_RE = re.compile(r"lat_without_oe_high=(?P<count>\d+)")
CLOCKS_BETWEEN_LAT_RE = re.compile(
    r"clocks_between_lat=(?P<min>\d+)/(?P<median>[0-9.]+)/(?P<max>\d+)"
)
CLOCKS_BETWEEN_LAT_NON_NOMINAL_RE = re.compile(
    r"clocks_between_lat_non_nominal=expected:(?P<expected>\d+) "
    r"count:(?P<count>\d+) total:(?P<total>\d+)"
)
REMOTE_FPS_RE = re.compile(
    r"ticks_per_frame=(?P<ticks>\d+) panels=(?P<panels>\d+) "
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
CONTROL_VERDICT_RE = re.compile(r"control_check=(?P<verdict>\w+)")
CONTROL_ADDR_SETUP_RE = re.compile(r"min_addr_to_first_clk_ns=(?P<ns>[0-9.]+)")
CONTROL_INT_RE = re.compile(r"^(?P<key>[a-z0-9_]+)=(?P<value>\d+)$", re.MULTILINE)


@dataclass
class Candidate:
    name: str
    aggregate_fps: float = 0.0
    target_fps: float = 1200.0
    in_row_over400: int = 10**9
    in_row_high_stalls: int = 10**9
    in_row_low_stalls: int = 10**9
    lat_without_oe_high: int = 10**9
    clocks_min: int = 0
    clocks_median: float = 0.0
    clocks_max: int = 0
    clocks_expected: int = 0
    clocks_non_nominal: int = 10**9
    clocks_total: int = 0
    has_logic: bool = False
    has_remote_fps: bool = False
    control_verdict: str = ""
    min_addr_to_first_clk_ns: float = 0.0
    control_ints: dict[str, int] | None = None

    @property
    def fps_margin(self):
        return self.aggregate_fps / self.target_fps if self.target_fps else 0.0

    @property
    def row_clocks_ok(self):
        return (
            self.clocks_min == 64
            and self.clocks_median == 64
            and self.clocks_max == 64
            and self.clocks_non_nominal == 0
        )

    @property
    def control_ok(self):
        return self.control_verdict == "PASS"

    @property
    def lat_oe_violations(self):
        if self.control_ints and "lat_not_while_oe_blank" in self.control_ints:
            return self.control_ints["lat_not_while_oe_blank"]
        return self.lat_without_oe_high

    @property
    def clean_signal(self):
        return (
            self.has_logic
            and self.has_remote_fps
            and self.control_ok
            and self.aggregate_fps >= self.target_fps
            and self.lat_oe_violations == 0
            and self.row_clocks_ok
            and self.in_row_over400 == 0
            and self.min_addr_to_first_clk_ns > 0.0
        )

    @property
    def score(self):
        signal_penalty = (
            self.in_row_over400 * 1000
            + self.in_row_high_stalls * 100
            + self.in_row_low_stalls * 25
            + self.lat_oe_violations * 10000
        )
        row_penalty = 0 if self.row_clocks_ok else 50000
        control_penalty = 0 if self.control_ok else 100000
        setup_bonus = min(self.min_addr_to_first_clk_ns, 100.0)
        return self.aggregate_fps - signal_penalty - row_penalty - control_penalty + setup_bonus


def candidate_name(path):
    name = path.name
    return name.split("-", 1)[1] if name[:2].isdigit() and "-" in name else name


def parse_int(value, default=10**9):
    if value is None or value == "n/a":
        return default
    return int(value)


def read_text(path):
    try:
        return path.read_text(errors="replace")
    except FileNotFoundError:
        return ""


def parse_candidate(outdir):
    stats = read_text(outdir / "stats.txt")
    remote = read_text(outdir / "remote.txt")
    control = read_text(outdir / "control.txt")
    candidate = Candidate(name=candidate_name(outdir))

    target = TARGET_FPS_RE.search(stats)
    if target:
        candidate.has_logic = True
        candidate.aggregate_fps = float(target.group("agg"))
        candidate.target_fps = float(target.group("target"))

    remote_fps = REMOTE_FPS_RE.search(remote)
    if remote_fps:
        candidate.has_remote_fps = True
        candidate.aggregate_fps = float(remote_fps.group("agg"))
        candidate.target_fps = float(remote_fps.group("target"))

    in_row = IN_ROW_PERIOD_RE.search(stats)
    if in_row:
        candidate.in_row_over400 = int(in_row.group("over400"))

    stalls = IN_ROW_STALL_RE.search(stats)
    if stalls:
        candidate.in_row_high_stalls = int(stalls.group("high"))
        candidate.in_row_low_stalls = int(stalls.group("low"))

    lat_oe = LAT_OE_RE.search(stats)
    if lat_oe:
        candidate.lat_without_oe_high = int(lat_oe.group("count"))

    clocks = CLOCKS_BETWEEN_LAT_RE.search(stats)
    if clocks:
        candidate.clocks_min = int(clocks.group("min"))
        candidate.clocks_median = float(clocks.group("median"))
        candidate.clocks_max = int(clocks.group("max"))

    non_nominal = CLOCKS_BETWEEN_LAT_NON_NOMINAL_RE.search(stats)
    if non_nominal:
        candidate.clocks_expected = int(non_nominal.group("expected"))
        candidate.clocks_non_nominal = int(non_nominal.group("count"))
        candidate.clocks_total = int(non_nominal.group("total"))

    control_verdict = CONTROL_VERDICT_RE.search(control)
    if control_verdict:
        candidate.control_verdict = control_verdict.group("verdict")
    candidate.control_ints = {
        match.group("key"): int(match.group("value"))
        for match in CONTROL_INT_RE.finditer(control)
    }

    control_addr_setup = CONTROL_ADDR_SETUP_RE.search(control)
    if control_addr_setup:
        candidate.min_addr_to_first_clk_ns = float(control_addr_setup.group("ns"))

    return candidate


def print_candidate(prefix, candidate):
    print(
        f"{prefix}={candidate.name} "
        f"agg_fps={candidate.aggregate_fps:.3f} "
        f"margin={candidate.fps_margin:.3f} "
        f"in_row_over400={candidate.in_row_over400} "
        f"high_stalls={candidate.in_row_high_stalls} "
        f"low_stalls={candidate.in_row_low_stalls} "
        f"lat_without_oe_high={candidate.lat_without_oe_high} "
        f"lat_oe_violations={candidate.lat_oe_violations} "
        f"control={candidate.control_verdict or 'missing'} "
        f"min_addr_to_first_clk_ns={candidate.min_addr_to_first_clk_ns:.1f} "
        f"clocks_between_lat={candidate.clocks_min}/{candidate.clocks_median:.0f}/{candidate.clocks_max} "
        f"clocks_non_nominal={candidate.clocks_non_nominal}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite_dir")
    args = parser.parse_args()

    root = Path(args.suite_dir)
    candidates = [
        parse_candidate(outdir)
        for outdir in sorted(path for path in root.iterdir() if (path / "stats.txt").exists())
    ]
    if not candidates:
        print("recommendation=NO_LOGIC_STATS")
        return 1

    clean = [candidate for candidate in candidates if candidate.clean_signal]
    if clean:
        clean.sort(key=lambda candidate: (candidate.fps_margin, candidate.score), reverse=True)
        print_candidate("recommendation_promote", clean[0])
        print("next_action=measure brightness dwell from the fastest clean candidate, then keep the highest dwell that still passes 1200Hz")
        return 0

    ranked = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    print_candidate("recommendation_best_incomplete", ranked[0])
    if not ranked[0].control_ok:
        print("next_action=fix strict control-check failures before comparing edge-quality variants")
    elif ranked[0].lat_oe_violations:
        print("next_action=fix OE/LAT sequencing before optimizing speed")
    elif not ranked[0].row_clocks_ok:
        print("next_action=fix row clock count before using FPS as a valid result")
    elif ranked[0].min_addr_to_first_clk_ns <= 0.0:
        print("next_action=preserve a non-zero address setup interval before tuning pad drive")
    elif ranked[0].in_row_over400:
        print("next_action=move or reduce row refill work until in-row CLK stalls over 400ns disappear")
    elif ranked[0].aggregate_fps < ranked[0].target_fps:
        print("next_action=reduce per-row work or dwell; signal is clean but below 1200Hz")
    else:
        print("next_action=inspect raw trace; no clean promotion candidate matched the expected rules")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
