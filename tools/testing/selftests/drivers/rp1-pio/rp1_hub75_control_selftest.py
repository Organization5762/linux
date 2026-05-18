#!/usr/bin/env python3
"""Regression tests for RP1 HUB75 control-capture parsers."""

import argparse
import tempfile
from pathlib import Path

import rp1_hub75_control_check as control_check
import rp1_hub75_control_stream_check as stream_check


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


class CsvBuilder:
    def __init__(self) -> None:
        self.t = 0.0
        self.state = {name: 0 for name in control_check.SIGNALS}
        self.state["OE"] = 1
        self.rows: list[tuple[float, dict[str, int]]] = []
        self.emit()

    def emit(self) -> None:
        self.rows.append((self.t, self.state.copy()))

    def advance(self, seconds: float) -> None:
        self.t += seconds

    def set(self, **kwargs: int) -> None:
        self.state.update(kwargs)
        self.advance(4e-9)
        self.emit()

    def set_addr(self, value: int) -> None:
        self.set(
            A=(value >> 0) & 1,
            B=(value >> 1) & 1,
            C=(value >> 2) & 1,
            D=(value >> 3) & 1,
        )

    def pulse_lat(self) -> None:
        self.set(LAT=1)
        self.advance(16e-9)
        self.set(LAT=0)

    def pulse_clk(self) -> None:
        self.set(CLK=1)
        self.advance(16e-9)
        self.set(CLK=0)
        self.advance(16e-9)

    def write(self, path: Path) -> None:
        with path.open("w") as f:
            f.write("Time [s]," + ",".join(control_check.SIGNALS) + "\n")
            for t, state in self.rows:
                values = ",".join(str(state[name]) for name in control_check.SIGNALS)
                f.write(f"{t:.12f},{values}\n")


def build_capture_csv(path: Path) -> None:
    b = CsvBuilder()
    b.set_addr(3)
    b.pulse_lat()
    b.set(OE=0)
    b.pulse_clk()
    b.set(OE=1)
    b.write(path)


def build_stream_csv(path: Path) -> None:
    b = CsvBuilder()
    b.set_addr(0)

    b.pulse_lat()
    b.advance(20e-9)
    b.set(OE=0)
    b.pulse_clk()
    b.pulse_clk()
    b.set(OE=1)
    b.advance(20e-9)

    b.set_addr(1)
    b.pulse_lat()
    b.advance(20e-9)
    b.set(OE=0)
    b.pulse_clk()
    b.set_addr(3)
    b.pulse_clk()
    b.set(OE=1)
    b.advance(20e-9)

    b.set_addr(2)
    b.pulse_lat()
    b.advance(20e-9)
    b.set(OE=0)
    b.pulse_clk()
    b.set(OE=1)
    b.write(path)


def test_parse_signal_map_overrides_and_rejects_bad_items() -> None:
    mapping = control_check.parse_signal_map("clk:6,oe:4,D:2")
    require(mapping["CLK"] == 6, f"CLK override lost: {mapping!r}")
    require(mapping["OE"] == 4, f"OE override lost: {mapping!r}")
    require(mapping["D"] == 2, f"D override lost: {mapping!r}")
    require(mapping["LAT"] == control_check.DEFAULT_MAP["LAT"], "partial override changed LAT")

    try:
        control_check.parse_signal_map("CLK")
    except argparse.ArgumentTypeError:
        pass
    else:
        raise AssertionError("malformed map item unexpectedly accepted")

    try:
        control_check.parse_signal_map("RGB:1")
    except argparse.ArgumentTypeError:
        pass
    else:
        raise AssertionError("unknown signal unexpectedly accepted")


def test_load_capture_tracks_edges_and_states() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "capture.csv"
        build_capture_csv(path)
        cap = control_check.load_capture(str(path), control_check.DEFAULT_MAP)

    require(cap.initial[control_check.DEFAULT_MAP["OE"]] == 1, f"bad initial OE: {cap.initial!r}")
    require(cap.addr_at(10e-9) == 3, f"address decode drifted: {cap.addr_at(10e-9)!r}")
    require(cap.state_before(8e-9)[control_check.DEFAULT_MAP["LAT"]] == 0,
            f"LAT state_before drifted: {cap.state_before(8e-9)!r}")
    require(cap.state_at(10e-9)[control_check.DEFAULT_MAP["LAT"]] == 1,
            f"LAT state_at drifted: {cap.state_at(10e-9)!r}")
    require(cap.channel_at(control_check.DEFAULT_MAP["OE"], 40e-9) == 0,
            f"OE low window drifted: {cap.state_at(40e-9)!r}")
    require(len(cap.rises[control_check.DEFAULT_MAP["CLK"]]) == 1,
            f"CLK rise count drifted: {cap.rises!r}")
    require(len(cap.falls[control_check.DEFAULT_MAP["LAT"]]) == 1,
            f"LAT fall count drifted: {cap.falls!r}")


def test_stream_process_csv_tracks_row_activity() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stream.csv"
        build_stream_csv(path)
        rows = stream_check.process_csv(str(path), control_check.DEFAULT_MAP)

    require(len(rows) == 2, f"expected two completed rows, got {len(rows)}")

    first, second = rows
    require(first.clocks == 2, f"first-row clock count drifted: {first!r}")
    require(first.active_addr_edges == 0, f"first-row addr edges drifted: {first!r}")
    require(first.saw_oe_fall and first.saw_oe_rise and first.saw_oe_low,
            f"first-row OE sequencing drifted: {first!r}")
    require(first.first_clk_addr == 0, f"first-row first CLK address drifted: {first!r}")

    require(second.clocks == 2, f"second-row clock count drifted: {second!r}")
    require(second.first_clk_addr == 1, f"second-row first CLK address drifted: {second!r}")
    require(second.active_addr_edges == 1, f"second-row active addr edge count drifted: {second!r}")
    require(second.active_clk_edges == 2, f"second-row active CLK edge count drifted: {second!r}")
    require(second.addr_changed_during_clks, f"second-row addr-change flag drifted: {second!r}")


def test_oe_interval_helpers_only_count_low_windows() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "stream.csv"
        build_stream_csv(path)
        cap = control_check.load_capture(str(path), control_check.DEFAULT_MAP)

    lat_ch = control_check.DEFAULT_MAP["LAT"]
    oe_ch = control_check.DEFAULT_MAP["OE"]
    clk_ch = control_check.DEFAULT_MAP["CLK"]
    start = cap.rises[lat_ch][0]
    end = cap.rises[lat_ch][1]

    require(
        control_check.any_low_oe_interval(
            cap,
            oe_ch,
            cap.falls[oe_ch],
            cap.rises[oe_ch],
            start,
            end,
        ),
        "OE low interval unexpectedly disappeared",
    )
    require(
        not control_check.any_low_oe_interval(
            cap,
            oe_ch,
            cap.falls[oe_ch],
            cap.rises[oe_ch],
            0.0,
            1e-9,
        ),
        "OE low interval leaked into idle time",
    )
    require(
        control_check.count_edges_during_oe_low(
            cap.rises[clk_ch],
            cap.falls[oe_ch],
            cap.rises[oe_ch],
            start,
            end,
        ) == 2,
        "CLK edges during OE-low interval drifted",
    )


def main() -> int:
    test_parse_signal_map_overrides_and_rejects_bad_items()
    test_load_capture_tracks_edges_and_states()
    test_stream_process_csv_tracks_row_activity()
    test_oe_interval_helpers_only_count_low_windows()
    print("rp1_hub75_control_selftest=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
