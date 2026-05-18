#!/usr/bin/env python3
"""Compare reduced-channel RP1 HUB75 timing artifacts."""

import argparse
import json
import re
import statistics
from pathlib import Path


REMOTE_FPS_RE = re.compile(
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
SIGNAL_RE = re.compile(r"^(?P<signal>[A-Z][A-Z0-9]*): edges=(?P<edges>\d+) ")
EDGE_INTERVAL_RE = re.compile(
    r"edge_interval_ns=(?P<min>[0-9.]+)/(?P<med>[0-9.]+)/(?P<max>[0-9.]+)"
)
EDGE_LE_RE = re.compile(
    r"edge_interval_le=16ns:(?P<le16>\d+) 32ns:(?P<le32>\d+) "
    r"64ns:(?P<le64>\d+) 128ns:(?P<le128>\d+)"
)
CLK_COUNT_RE = re.compile(
    r"clocks_between_lat_non_nominal=expected:(?P<expected>\d+) "
    r"count:(?P<count>\d+) total:(?P<total>\d+)"
)
CHANNELS_RE = re.compile(r"channels=(?P<channels>[0-9,]+)")


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def parse_channels(text: str) -> list[int]:
    match = CHANNELS_RE.search(text)
    if not match:
        return []
    return [int(item, 0) for item in match.group("channels").split(",") if item]


def parse_artifact(path: Path) -> dict:
    remote = read_text(path / "remote.txt")
    stats = read_text(path / "stats.txt")
    channels = parse_channels(read_text(path / "channels.txt"))

    remote_match = REMOTE_FPS_RE.search(remote)
    clock_match = CLK_COUNT_RE.search(stats)
    signals = {}
    current = None
    for line in stats.splitlines():
        signal_match = SIGNAL_RE.match(line)
        if signal_match:
            current = signal_match.group("signal")
            signals[current] = {
                "edges": int(signal_match.group("edges")),
            }
            continue
        if current is None:
            continue
        interval_match = EDGE_INTERVAL_RE.search(line)
        if interval_match:
            signals[current]["edge_interval_ns"] = {
                key: float(interval_match.group(key))
                for key in ("min", "med", "max")
            }
            continue
        le_match = EDGE_LE_RE.search(line)
        if le_match:
            signals[current]["edge_interval_le"] = {
                key: int(le_match.group(key))
                for key in ("le16", "le32", "le64", "le128")
            }

    data_signal = next(
        (name for name in signals if name not in ("CLK", "LAT", "OE")),
        None,
    )
    return {
        "path": str(path),
        "channels": channels,
        "remote": {
            "verdict": remote_match.group("verdict") if remote_match else None,
            "aggregate_fps": float(remote_match.group("agg")) if remote_match else None,
            "per_panel_fps": float(remote_match.group("per")) if remote_match else None,
        },
        "clock_count": {
            "expected": int(clock_match.group("expected")) if clock_match else None,
            "non_nominal": int(clock_match.group("count")) if clock_match else None,
            "total": int(clock_match.group("total")) if clock_match else None,
        },
        "data_signal": data_signal,
        "signals": signals,
    }


def print_table(items: list[dict]) -> None:
    print(
        "path signal remote aggregate_fps non_nominal_clk_rows "
        "edges edge_min_ns edge_med_ns edge_le16 edge_le32 edge_le64 edge_le128"
    )
    for item in items:
        signal = item["data_signal"]
        signal_data = item["signals"].get(signal, {}) if signal else {}
        intervals = signal_data.get("edge_interval_ns", {})
        le = signal_data.get("edge_interval_le", {})
        print(
            f"{item['path']} "
            f"{signal or 'n/a'} "
            f"{item['remote']['verdict'] or 'n/a'} "
            f"{item['remote']['aggregate_fps'] or 0.0:.3f} "
            f"{item['clock_count']['non_nominal'] if item['clock_count']['non_nominal'] is not None else 'n/a'} "
            f"{signal_data.get('edges', 'n/a')} "
            f"{intervals.get('min', 0.0):.1f} "
            f"{intervals.get('med', 0.0):.1f} "
            f"{le.get('le16', 'n/a')} "
            f"{le.get('le32', 'n/a')} "
            f"{le.get('le64', 'n/a')} "
            f"{le.get('le128', 'n/a')}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement", nargs="+")
    parser.add_argument("--json-output")
    args = parser.parse_args()

    items = [parse_artifact(Path(path)) for path in args.measurement]
    print_table(items)

    le128_values = [
        item["signals"][item["data_signal"]]["edge_interval_le"]["le128"]
        for item in items
        if item["data_signal"]
        and "edge_interval_le" in item["signals"].get(item["data_signal"], {})
    ]
    result = {
        "schema": "rp1-hub75-reduced-compare-v1",
        "measurements": items,
        "summary": {
            "runs": len(items),
            "edge_le128_min": min(le128_values) if le128_values else None,
            "edge_le128_median": statistics.median(le128_values) if le128_values else None,
            "edge_le128_max": max(le128_values) if le128_values else None,
        },
    }
    if args.json_output:
        Path(args.json_output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
