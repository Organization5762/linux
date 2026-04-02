#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable


@dataclass
class Capture:
    path: Path
    metadata: dict = field(default_factory=dict)
    dma: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    mailbox_ping: dict[str, list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    dma_dmactrl: dict[str, list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    pwm: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))

    def timestamp(self) -> str:
        return str(self.metadata.get("timestamp") or self.path.name)

    def sort_key(self) -> tuple[int, str]:
        stamp = self.metadata.get("timestamp")
        if isinstance(stamp, str):
            try:
                return (0, datetime.fromisoformat(stamp).isoformat())
            except ValueError:
                pass
        return (1, self.path.name)


def stat_summary(values: Iterable[float]) -> dict[str, float | int]:
    data = sorted(values)
    if not data:
        return {}
    return {
        "count": len(data),
        "median": statistics.median(data),
        "min": min(data),
        "max": max(data),
    }


def capture_value(bucket: dict[str, list[float]], key: str) -> float | None:
    values = bucket.get(key)
    if not values:
        return None
    return statistics.median(values)


def numeric_result(obj: dict, field_name: str) -> float | None:
    result = obj.get("result")
    if not isinstance(result, dict):
        return None
    value = result.get(field_name)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def expand_inputs(items: list[str]) -> list[Path]:
    if not items:
        items = ["."]

    files: list[Path] = []
    for item in items:
        path = Path(item)
        if path.is_dir():
            files.extend(sorted(path.glob("*.jsonl")))
        elif path.is_file():
            files.append(path)
    return sorted(dict.fromkeys(files))


def load_capture(path: Path) -> Capture:
    capture = Capture(path=path)
    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            bench = entry.get("bench")
            if bench == "metadata":
                capture.metadata = entry
                continue

            if "error" in entry:
                continue

            if bench == "dma":
                value = numeric_result(entry, "rate_MiBps")
                if value is not None:
                    capture.dma[str(entry.get("mode"))].append(value)
            elif bench == "mailbox_ping":
                value = numeric_result(entry, "usec_per_call")
                if value is not None:
                    capture.mailbox_ping[str(entry.get("mode"))].append(value)
            elif bench == "dma_dmactrl":
                value = numeric_result(entry, "rate_MiBps")
                if value is not None:
                    capture.dma_dmactrl[str(entry.get("label"))].append(value)
            elif bench == "pwm":
                value = numeric_result(entry, "updates_per_sec")
                if value is not None:
                    capture.pwm[str(entry.get("mode"))].append(value)
    return capture


def format_num(value: float | None, digits: int = 3) -> str:
    if value is None:
        return "-"
    return f"{value:.{digits}f}"


def table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    lines = [
        "  ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(headers)),
        "  ".join("-" * widths[idx] for idx in range(len(headers))),
    ]
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(row)))
    return "\n".join(lines)


def print_per_boot(captures: list[Capture]) -> str:
    rows: list[list[str]] = []
    for capture in captures:
        baseline = capture_value(capture.dma, "baseline")
        best_mode = None
        best_value = None
        for mode, values in capture.dma.items():
            value = statistics.median(values)
            if best_value is None or value > best_value:
                best_value = value
                best_mode = mode

        delta = None
        delta_pct = None
        if baseline is not None and best_value is not None:
            delta = best_value - baseline
            if baseline:
                delta_pct = (delta / baseline) * 100.0

        rows.append(
            [
                str(capture.metadata.get("timestamp", "-"))[11:19],
                str(capture.metadata.get("boot_id", "-"))[:8],
                format_num(baseline),
                best_mode or "-",
                format_num(best_value),
                format_num(delta),
                format_num(delta_pct, 1),
                format_num(capture_value(capture.mailbox_ping, "claimed")),
                format_num(capture_value(capture.mailbox_ping, "fifo")),
            ]
        )

    return table(
        [
            "time",
            "boot",
            "baseline",
            "best_mode",
            "best",
            "delta",
            "delta%",
            "claimed_us",
            "fifo_us",
        ],
        rows,
    )


def print_mode_summary(captures: list[Capture]) -> str:
    dma_values: dict[str, list[float]] = defaultdict(list)
    mailbox_values: dict[str, list[float]] = defaultdict(list)
    dmactrl_values: dict[str, list[float]] = defaultdict(list)
    pwm_values: dict[str, list[float]] = defaultdict(list)

    for capture in captures:
        for mode, values in capture.dma.items():
            dma_values[mode].append(statistics.median(values))
        for mode, values in capture.mailbox_ping.items():
            mailbox_values[mode].append(statistics.median(values))
        for label, values in capture.dma_dmactrl.items():
            dmactrl_values[label].append(statistics.median(values))
        for mode, values in capture.pwm.items():
            pwm_values[mode].append(statistics.median(values))

    rows: list[list[str]] = []
    for kind, buckets, unit in [
        ("dma", dma_values, "MiB/s"),
        ("mailbox", mailbox_values, "us"),
        ("dmactrl", dmactrl_values, "MiB/s"),
        ("pwm", pwm_values, "updates/s"),
    ]:
        for key in sorted(buckets):
            summary = stat_summary(buckets[key])
            rows.append(
                [
                    kind,
                    key,
                    str(summary.get("count", 0)),
                    format_num(summary.get("median")),
                    format_num(summary.get("min")),
                    format_num(summary.get("max")),
                    unit,
                ]
            )

    return table(["kind", "mode", "n", "median", "min", "max", "unit"], rows)


def print_latest_detail(captures: list[Capture]) -> str:
    capture = captures[-1]
    lines = [
        f"Latest capture: {capture.path}",
        f"Timestamp: {capture.metadata.get('timestamp', '-')}",
        f"Boot ID: {capture.metadata.get('boot_id', '-')}",
        "",
        "DMA modes:",
    ]

    for mode in sorted(capture.dma):
        lines.append(f"  {mode}: {format_num(capture_value(capture.dma, mode))} MiB/s")

    if capture.dma_dmactrl:
        lines.append("")
        lines.append("DMACTRL:")
        kernel_default = capture_value(capture.dma_dmactrl, "kernel_default")
        tuned = capture_value(capture.dma_dmactrl, "tuned")
        for label in sorted(capture.dma_dmactrl):
            lines.append(
                f"  {label}: {format_num(capture_value(capture.dma_dmactrl, label))} MiB/s"
            )
        if kernel_default is not None and tuned is not None:
            delta = tuned - kernel_default
            pct = (delta / kernel_default) * 100.0 if kernel_default else 0.0
            lines.append(
                f"  tuned delta: {delta:+.3f} MiB/s ({pct:+.2f}%)"
            )

    if capture.mailbox_ping:
        lines.append("")
        lines.append("Mailbox ping:")
        for mode in sorted(capture.mailbox_ping):
            lines.append(
                f"  {mode}: {format_num(capture_value(capture.mailbox_ping, mode))} us/call"
            )

    if capture.pwm:
        lines.append("")
        lines.append("PWM modes:")
        for mode in sorted(capture.pwm):
            lines.append(
                f"  {mode}: {format_num(capture_value(capture.pwm, mode))} updates/s"
            )

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize RP1 benchmark JSONL captures across boots."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Capture files or directories containing *.jsonl files.",
    )
    parser.add_argument(
        "--latest",
        type=int,
        default=0,
        help="Only summarize the most recent N captures after timestamp sort.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of formatted tables.",
    )
    args = parser.parse_args()

    captures = [load_capture(path) for path in expand_inputs(args.paths)]
    captures = [capture for capture in captures if capture.metadata]
    captures.sort(key=lambda capture: capture.sort_key())

    if args.latest > 0:
        captures = captures[-args.latest :]

    if not captures:
        raise SystemExit("no capture files found")

    if args.json:
        payload = {
            "count": len(captures),
            "captures": [
                {
                    "path": str(capture.path),
                    "metadata": capture.metadata,
                    "dma": {
                        mode: stat_summary(values) for mode, values in capture.dma.items()
                    },
                    "mailbox_ping": {
                        mode: stat_summary(values)
                        for mode, values in capture.mailbox_ping.items()
                    },
                    "dma_dmactrl": {
                        mode: stat_summary(values)
                        for mode, values in capture.dma_dmactrl.items()
                    },
                    "pwm": {
                        mode: stat_summary(values) for mode, values in capture.pwm.items()
                    },
                }
                for capture in captures
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    print(f"Loaded {len(captures)} capture file(s).")
    print()
    print("Per-boot summary")
    print(print_per_boot(captures))
    print()
    print("Mode summary")
    print(print_mode_summary(captures))
    print()
    print(print_latest_detail(captures))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
