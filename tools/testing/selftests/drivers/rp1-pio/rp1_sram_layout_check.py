#!/usr/bin/env python3
"""Offline RP1 shared-SRAM layout checker for HUB75 core1 candidates."""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path


SRAM_BASE = 0x20000000
SRAM_SIZE = 0x10000
SRAM_END = SRAM_BASE + SRAM_SIZE
PAYLOAD_ADDR = 0x20008000
LAUNCH_ADDR = 0x20007000
LAUNCH_COUNT_ADDR = 0x20007020
LAUNCHER_STATUS_ADDR = 0x200080F0
FW_FEATURE_TABLE = 0x20005928
FW_SHMEM_ADDR = 0x2000FF00
FW_SHMEM_SIZE = 0x100
LOCAL_ISRAM = 0x10000000
LOCAL_DSRAM = 0x10002000
PHASES = ("before-launch", "launch-callback", "after-isram-branch", "active-scan")
DMA_BUS_BASE = 0xC020000000


@dataclass(frozen=True)
class Range:
    name: str
    start: int
    end: int
    kind: str = "hard"
    detail: str = ""

    @property
    def size(self) -> int:
        return self.end - self.start

    def overlaps(self, other: "Range") -> bool:
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True)
class Candidate:
    name: str
    payload_size: int
    control_base: int
    row_words: int
    chunk_records: int
    plane_count: int
    data_base: int
    alt_data_base: int | None
    status_addr: int
    counter_addr: int
    ctrl_addr: int
    row_cache_base: int
    chunk_debug_base: int
    dma_status_addr: int
    staged_after_branch: bool = True
    reuse_payload_after_branch: bool = True
    reuse_launch_after_branch: bool = False
    note: str = ""

    @property
    def chunk_bytes(self) -> int:
        return self.row_words * self.chunk_records * 4

    @property
    def total_records(self) -> int:
        return 32 * self.plane_count

    @property
    def source_frame_bytes(self) -> int:
        return self.total_records * self.row_words * 4


@dataclass(frozen=True)
class KnownIssue:
    issue_id: str
    severity: str
    phase: str
    message: str
    evidence: str
    guidance: str


PRESETS = {
    "async8-current": Candidate(
        name="async8-current",
        payload_size=0x3000,
        control_base=0x2000B800,
        row_words=256,
        chunk_records=8,
        plane_count=6,
        data_base=0x2000B810,
        alt_data_base=0x2000D810,
        status_addr=0x200080F0,
        counter_addr=0x200080F4,
        ctrl_addr=0x200080F8,
        row_cache_base=0x200080D0,
        chunk_debug_base=0x200080E0,
        dma_status_addr=0x2000B808,
        note="Matches the async8 wrappers if payload size stays below the slab at 0x2000b800.",
    ),
    "failed-async16-6000-a000-b800": Candidate(
        name="failed-async16-6000-a000-b800",
        payload_size=0x6000,
        control_base=0x20006000,
        row_words=256,
        chunk_records=16,
        plane_count=6,
        data_base=0x2000A000,
        alt_data_base=0x2000B800,
        status_addr=0x200080F0,
        counter_addr=0x200080F4,
        ctrl_addr=0x200080F8,
        row_cache_base=0x200080D0,
        chunk_debug_base=0x200080E0,
        dma_status_addr=0x20006008,
        note="Models the 0x6000 control / 0xa000 + 0xb800 double-buffer attempt.",
    ),
    "failed-async16-6000-a000-e800": Candidate(
        name="failed-async16-6000-a000-e800",
        payload_size=0x6000,
        control_base=0x20006000,
        row_words=256,
        chunk_records=16,
        plane_count=6,
        data_base=0x2000A000,
        alt_data_base=0x2000E800,
        status_addr=0x200080F0,
        counter_addr=0x200080F4,
        ctrl_addr=0x200080F8,
        row_cache_base=0x200080D0,
        chunk_debug_base=0x200080E0,
        dma_status_addr=0x20006008,
        note="Models the 0x6000 control / 0xa000 + 0xe800 double-buffer attempt.",
    ),
    "failed-async16-6000-a000-f000": Candidate(
        name="failed-async16-6000-a000-f000",
        payload_size=0x6000,
        control_base=0x20006000,
        row_words=256,
        chunk_records=16,
        plane_count=6,
        data_base=0x2000A000,
        alt_data_base=0x2000F000,
        status_addr=0x200080F0,
        counter_addr=0x200080F4,
        ctrl_addr=0x200080F8,
        row_cache_base=0x200080D0,
        chunk_debug_base=0x200080E0,
        dma_status_addr=0x20006008,
        note="Models the 0x6000 control / 0xa000 + 0xf000 double-buffer attempt.",
    ),
    "dmachunk24-9000-f000": Candidate(
        name="dmachunk24-9000-f000",
        payload_size=0x6000,
        control_base=0x2000F000,
        row_words=256,
        chunk_records=24,
        plane_count=6,
        data_base=0x20009000,
        alt_data_base=None,
        status_addr=0x200080F0,
        counter_addr=0x200080F4,
        ctrl_addr=0x200080F8,
        row_cache_base=0x200080D0,
        chunk_debug_base=0x200080E0,
        dma_status_addr=0x2000F008,
        note="Single-buffer chunk24 layout from the current wrapper; requires post-branch DMA reuse.",
    ),
    "proposed-safe-async16-after-branch": Candidate(
        name="proposed-safe-async16-after-branch",
        payload_size=0x6000,
        control_base=0x2000B800,
        row_words=256,
        chunk_records=16,
        plane_count=6,
        data_base=0x20007000,
        alt_data_base=0x2000BF00,
        status_addr=0x2000B820,
        counter_addr=0x2000B824,
        ctrl_addr=0x2000B828,
        row_cache_base=0x2000B830,
        chunk_debug_base=0x2000B840,
        dma_status_addr=0x2000B808,
        reuse_launch_after_branch=True,
        note=(
            "Two 16 KiB DMA buffers fit only if DMA writes are staged until after "
            "the ISRAM branch and status/control slots move into the 0xb000..0xbf00 gap."
        ),
    ),
}


KNOWN_ISSUE_ORDER = {
    "error": 0,
    "warning": 1,
    "info": 2,
}


def parse_int(value: str) -> int:
    return int(value.replace("_", ""), 0)


def normalize_addr(value: int) -> int:
    if 0 <= value < SRAM_SIZE:
        return SRAM_BASE + value
    return value


def fmt_range(item: Range) -> str:
    return f"0x{item.start:08x}..0x{item.end - 1:08x}"


def fmt_size(value: int) -> str:
    return f"0x{value:x} ({value:,})"


def reserved_ranges(candidate: Candidate, phase: str) -> list[Range]:
    ranges = [
        Range("firmware-low-state", SRAM_BASE, SRAM_BASE + 0x6000, "hard",
              "includes hook/vector area and feature table"),
        Range("firmware-feature-table", FW_FEATURE_TABLE, FW_FEATURE_TABLE + 0x10, "hard"),
        Range("firmware-low-live-state", SRAM_BASE + 0x6000, SRAM_BASE + 0x7000, "hard",
              "live firmware state observed at 0x20006ba8 with core1 held in reset"),
        Range("firmware-shmem", FW_SHMEM_ADDR, FW_SHMEM_ADDR + FW_SHMEM_SIZE, "hard",
              "RP1_FW_SHMEM_ADDR mailbox"),
    ]

    if phase in ("before-launch", "launch-callback"):
        ranges.extend([
            Range("launch-page", LAUNCH_ADDR, PAYLOAD_ADDR, "hard",
                  "launch stub at 0x20007000 and launch count at 0x20007020"),
            Range("launch-count", LAUNCH_COUNT_ADDR, LAUNCH_COUNT_ADDR + 4, "hard"),
            Range("payload-load", PAYLOAD_ADDR, PAYLOAD_ADDR + candidate.payload_size, "hard",
                  "core1 vector/text before self-copy to local ISRAM"),
            Range("launcher-status-poll", LAUNCHER_STATUS_ADDR, LAUNCHER_STATUS_ADDR + 4, "hard",
                  "rp1_core1_launch_mem.c clears and polls this fixed slot"),
        ])
    else:
        if not candidate.reuse_launch_after_branch:
            ranges.append(Range("launch-page", LAUNCH_ADDR, PAYLOAD_ADDR, "warn",
                                "reusable only if no relaunch/callback can occur"))
        if not candidate.reuse_payload_after_branch:
            ranges.append(Range("payload-load", PAYLOAD_ADDR, PAYLOAD_ADDR + candidate.payload_size, "hard"))

    if phase in ("after-isram-branch", "active-scan"):
        ranges.extend([
            Range("worker-status", candidate.status_addr, candidate.status_addr + 4, "hard"),
            Range("worker-frame-counter", candidate.counter_addr, candidate.counter_addr + 4, "hard"),
            Range("worker-start-control", candidate.ctrl_addr, candidate.ctrl_addr + 4, "hard"),
        ])

    if phase == "active-scan":
        ranges.extend([
            Range("row-cache-src/count/plane", candidate.row_cache_base, candidate.row_cache_base + 0x0C, "hard"),
            Range("chunk-debug-slots", candidate.chunk_debug_base, candidate.chunk_debug_base + 0x0C, "hard"),
            Range("dma-source-slots", candidate.control_base, candidate.control_base + 0x08, "hard",
                  "source lo/hi consumed by the worker"),
            Range("dma-status-slot", candidate.dma_status_addr, candidate.dma_status_addr + 0x04, "hard"),
            Range("dma-count-underrun-slot", candidate.control_base + 0x0C, candidate.control_base + 0x10, "hard"),
        ])

    return sorted(ranges, key=lambda item: (item.start, item.end, item.name))


def candidate_ranges(candidate: Candidate, phase: str) -> list[Range]:
    ranges = []
    if phase in ("after-isram-branch", "active-scan"):
        ranges.extend([
            Range("worker-status", candidate.status_addr, candidate.status_addr + 4),
            Range("worker-frame-counter", candidate.counter_addr, candidate.counter_addr + 4),
            Range("worker-start-control", candidate.ctrl_addr, candidate.ctrl_addr + 4),
        ])

    dma_active = phase == "active-scan" or (not candidate.staged_after_branch and phase in ("before-launch", "launch-callback"))
    if dma_active:
        ranges.append(Range("dma-source-slots", candidate.control_base, candidate.control_base + 0x08))
        ranges.append(Range("dma-status-slot", candidate.dma_status_addr, candidate.dma_status_addr + 0x04))
        ranges.append(Range("dma-count-underrun-slot", candidate.control_base + 0x0C, candidate.control_base + 0x10))
        ranges.append(Range("dma-buffer-a", candidate.data_base, candidate.data_base + candidate.chunk_bytes))
        if candidate.alt_data_base is not None:
            ranges.append(Range("dma-buffer-b", candidate.alt_data_base, candidate.alt_data_base + candidate.chunk_bytes))

    return sorted(ranges, key=lambda item: (item.start, item.end, item.name))


def candidate_internal_overlaps(candidate: Candidate, phase: str) -> list[str]:
    ranges = candidate_ranges(candidate, phase)
    problems = []
    for index, left in enumerate(ranges):
        for right in ranges[index + 1:]:
            if left.name == right.name:
                continue
            if left.overlaps(right):
                problems.append(f"{phase}: {left.name} {fmt_range(left)} overlaps {right.name} {fmt_range(right)}")
    return problems


def known_issues(candidate: Candidate) -> list[KnownIssue]:
    issues = []

    payload = Range("payload-load", PAYLOAD_ADDR, PAYLOAD_ADDR + candidate.payload_size)
    if payload.end > SRAM_END:
        issues.append(KnownIssue(
            "PAYLOAD_EXCEEDS_SHARED_SRAM",
            "error",
            "before-launch",
            "Payload image does not fit in the 64 KiB RP1 shared SRAM window.",
            fmt_range(payload),
            "Shrink the payload or move non-hot tables/data out of the launch image.",
        ))
    if payload.end > FW_SHMEM_ADDR:
        issues.append(KnownIssue(
            "PAYLOAD_OVERWRITES_FIRMWARE_SHMEM",
            "error",
            "before-launch",
            "Payload load reaches the RP1 firmware shared mailbox page.",
            f"{fmt_range(payload)} crosses 0x{FW_SHMEM_ADDR:08x}",
            "Keep payload_end below 0x2000ff00.",
        ))

    status_slots = [
        Range("worker-status", candidate.status_addr, candidate.status_addr + 4),
        Range("worker-frame-counter", candidate.counter_addr, candidate.counter_addr + 4),
        Range("worker-start-control", candidate.ctrl_addr, candidate.ctrl_addr + 4),
        Range("row-cache-src/count/plane", candidate.row_cache_base, candidate.row_cache_base + 0x0C),
        Range("chunk-debug-slots", candidate.chunk_debug_base, candidate.chunk_debug_base + 0x0C),
        Range("dma-source-slots", candidate.control_base, candidate.control_base + 0x08),
        Range("dma-status-slot", candidate.dma_status_addr, candidate.dma_status_addr + 0x04),
        Range("dma-count-underrun-slot", candidate.control_base + 0x0C, candidate.control_base + 0x10),
    ]

    low_gap = Range("firmware-low-live-state", SRAM_BASE + 0x6000, SRAM_BASE + 0x7000)
    firmware_low = Range("firmware-low-state", SRAM_BASE, SRAM_BASE + 0x6000)
    firmware_shmem = Range("firmware-shmem", FW_SHMEM_ADDR, FW_SHMEM_ADDR + FW_SHMEM_SIZE)
    feature_table = Range("firmware-feature-table", FW_FEATURE_TABLE, FW_FEATURE_TABLE + 0x10)
    launch_page = Range("launch-page", LAUNCH_ADDR, PAYLOAD_ADDR)

    active_buffers = [
        Range("dma-buffer-a", candidate.data_base, candidate.data_base + candidate.chunk_bytes),
    ]
    if candidate.alt_data_base is not None:
        active_buffers.append(Range("dma-buffer-b", candidate.alt_data_base, candidate.alt_data_base + candidate.chunk_bytes))

    active_ranges = status_slots + active_buffers
    for item in active_ranges:
        if item.start < SRAM_BASE or item.end > SRAM_END:
            issues.append(KnownIssue(
                "SRAM_RANGE_OUT_OF_BOUNDS",
                "error",
                "active-scan",
                f"{item.name} leaves the RP1 shared SRAM window.",
                fmt_range(item),
                "Keep every shared-SRAM resident range within 0x20000000..0x2000ffff.",
            ))
        if item.overlaps(firmware_low):
            issues.append(KnownIssue(
                "FIRMWARE_LOW_STATE_OVERWRITE",
                "error",
                "active-scan",
                f"{item.name} overlaps RP1 firmware low shared state.",
                f"{fmt_range(item)} overlaps {fmt_range(firmware_low)}",
                "Do not place DMA buffers, status slots, or control blocks below 0x20006000.",
            ))
        if item.overlaps(feature_table):
            issues.append(KnownIssue(
                "FIRMWARE_FEATURE_TABLE_OVERWRITE",
                "error",
                "active-scan",
                f"{item.name} overlaps the observed firmware feature table.",
                f"{fmt_range(item)} overlaps {fmt_range(feature_table)}",
                "Avoid the firmware feature-table area entirely.",
            ))
        if item.overlaps(firmware_shmem):
            issues.append(KnownIssue(
                "FIRMWARE_SHMEM_OVERWRITE",
                "error",
                "active-scan",
                f"{item.name} overlaps the firmware shared mailbox.",
                f"{fmt_range(item)} overlaps {fmt_range(firmware_shmem)}",
                "Keep DMA/control/status ranges below 0x2000ff00.",
            ))
        if item.overlaps(low_gap):
            issues.append(KnownIssue(
                "FIRMWARE_LOW_LIVE_STATE_OVERWRITE",
                "error",
                "active-scan",
                f"{item.name} overlaps live RP1 firmware state in 0x20006000..0x20006fff.",
                f"{fmt_range(item)} overlaps {fmt_range(low_gap)}",
                "Do not place DMA buffers, status slots, or control blocks below 0x20007000.",
            ))

    if not candidate.reuse_launch_after_branch:
        for item in active_buffers:
            if item.overlaps(launch_page):
                issues.append(KnownIssue(
                    "LAUNCH_PAGE_REUSE_REQUIRES_NO_RELAUNCH",
                    "warning",
                    "active-scan",
                    f"{item.name} reuses the launch page during active scan.",
                    f"{fmt_range(item)} overlaps {fmt_range(launch_page)}",
                    "Only allow this when no relaunch/callback path can run while scanning.",
                ))

    if not candidate.reuse_payload_after_branch:
        for item in active_buffers:
            if item.overlaps(payload):
                issues.append(KnownIssue(
                    "PAYLOAD_REUSE_DISABLED",
                    "error",
                    "active-scan",
                    f"{item.name} overlaps payload memory while payload reuse is disabled.",
                    f"{fmt_range(item)} overlaps {fmt_range(payload)}",
                    "Stage DMA writes until after ISRAM branch, or move the buffer outside payload memory.",
                ))

    if not candidate.staged_after_branch:
        early_dma_ranges = active_buffers + [
            Range("dma-source-slots", candidate.control_base, candidate.control_base + 0x08),
            Range("dma-status-slot", candidate.dma_status_addr, candidate.dma_status_addr + 0x04),
            Range("dma-count-underrun-slot", candidate.control_base + 0x0C, candidate.control_base + 0x10),
        ]
        early_reserved = [
            Range("launch-page", LAUNCH_ADDR, PAYLOAD_ADDR),
            payload,
            firmware_shmem,
            firmware_low,
        ]
        for item in early_dma_ranges:
            for reserved in early_reserved:
                if item.overlaps(reserved):
                    issues.append(KnownIssue(
                        "PRE_ISRAM_DMA_OVERWRITE",
                        "error",
                        "launch-callback",
                        f"{item.name} would overwrite memory needed before the ISRAM branch.",
                        f"{fmt_range(item)} overlaps {reserved.name} {fmt_range(reserved)}",
                        "Do not publish or start DMA buffers until the worker has copied text and branched to 0x10000000.",
                    ))

    for index, left in enumerate(active_ranges):
        for right in active_ranges[index + 1:]:
            if left.overlaps(right):
                issues.append(KnownIssue(
                    "ACTIVE_SCAN_RANGE_COLLISION",
                    "error",
                    "active-scan",
                    f"{left.name} overlaps {right.name}.",
                    f"{fmt_range(left)} overlaps {fmt_range(right)}",
                    "Move one range; active scan ranges must be disjoint.",
                ))

    for item in active_buffers:
        for slot in status_slots:
            if item.overlaps(slot):
                issues.append(KnownIssue(
                    "ACTIVE_SCAN_STATUS_COLLISION",
                    "error",
                    "active-scan",
                    f"{item.name} overlaps a worker/control slot.",
                    f"{fmt_range(item)} overlaps {slot.name} {fmt_range(slot)}",
                    "Move status/control slots out of DMA buffers or move the buffer.",
                ))

    if candidate.alt_data_base is not None and candidate.chunk_bytes * 2 > SRAM_SIZE - 0x7000 - FW_SHMEM_SIZE:
        issues.append(KnownIssue(
            "DOUBLE_BUFFER_CAPACITY_TIGHT",
            "info",
            "active-scan",
            "Two DMA buffers consume most of the usable post-branch shared SRAM.",
            f"2 * chunk_bytes = {fmt_size(candidate.chunk_bytes * 2)}",
            "Expect launch-page or payload-page reuse to be required for async16-sized buffers.",
        ))

    unique: dict[tuple[str, str, str], KnownIssue] = {}
    for issue in issues:
        unique[(issue.issue_id, issue.phase, issue.evidence)] = issue
    return sorted(
        unique.values(),
        key=lambda item: (KNOWN_ISSUE_ORDER[item.severity], item.issue_id, item.phase, item.evidence),
    )


def range_bounds_problems(candidate: Candidate, phase: str) -> list[str]:
    problems = []
    payload = Range("payload-load", PAYLOAD_ADDR, PAYLOAD_ADDR + candidate.payload_size)
    if payload.start < SRAM_BASE or payload.end > SRAM_END:
        problems.append(f"{phase}: {payload.name} {fmt_range(payload)} leaves RP1 shared SRAM")
    for item in candidate_ranges(candidate, phase):
        if item.start < SRAM_BASE or item.end > SRAM_END:
            problems.append(f"{phase}: {item.name} {fmt_range(item)} leaves RP1 shared SRAM")
    return problems


def phase_findings(candidate: Candidate, phase: str) -> tuple[list[str], list[str]]:
    errors = []
    warnings = []
    for problem in range_bounds_problems(candidate, phase):
        errors.append(problem)
    for problem in candidate_internal_overlaps(candidate, phase):
        errors.append(problem)

    if phase in ("before-launch", "launch-callback"):
        payload = Range("payload-load", PAYLOAD_ADDR, PAYLOAD_ADDR + candidate.payload_size)
        for res in reserved_ranges(candidate, phase):
            if res.name in ("payload-load", "launcher-status-poll"):
                continue
            if payload.overlaps(res):
                message = f"{phase}: payload-load {fmt_range(payload)} overlaps {res.name} {fmt_range(res)}"
                if res.kind == "hard":
                    errors.append(message)
                else:
                    warnings.append(message)

    reserved = reserved_ranges(candidate, phase)
    for used in candidate_ranges(candidate, phase):
        for res in reserved:
            if used.name == res.name:
                continue
            if used.overlaps(res):
                message = f"{phase}: {used.name} {fmt_range(used)} overlaps {res.name} {fmt_range(res)}"
                if res.detail:
                    message += f" ({res.detail})"
                if res.kind == "hard":
                    errors.append(message)
                else:
                    warnings.append(message)

    return errors, warnings


def safe_windows(candidate: Candidate, phase: str) -> list[Range]:
    blocked = reserved_ranges(candidate, phase)
    points = [SRAM_BASE, SRAM_END]
    for item in blocked:
        points.extend([max(SRAM_BASE, item.start), min(SRAM_END, item.end)])
    points = sorted(set(points))
    windows = []
    for start, end in zip(points, points[1:]):
        if start >= end:
            continue
        probe = Range("probe", start, end)
        if not any(probe.overlaps(item) and item.kind == "hard" for item in blocked):
            windows.append(Range("safe-window", start, end))
    return windows


def print_phase_table(candidate: Candidate) -> None:
    print("phase safe windows excluding hard reservations:")
    for phase in PHASES:
        windows = safe_windows(candidate, phase)
        rendered = ", ".join(f"{fmt_range(item)} ({fmt_size(item.size)})" for item in windows if item.size)
        print(f"  {phase}: {rendered or 'none'}")


def print_candidate(candidate: Candidate) -> None:
    print(f"candidate={candidate.name}")
    if candidate.note:
        print(f"note={candidate.note}")
    print(f"payload=0x{PAYLOAD_ADDR:08x}..0x{PAYLOAD_ADDR + candidate.payload_size - 1:08x} size={fmt_size(candidate.payload_size)}")
    print(f"local_isram=0x{LOCAL_ISRAM:08x} local_dsram=0x{LOCAL_DSRAM:08x}")
    print(f"row_words={candidate.row_words} chunk_records={candidate.chunk_records} chunk_bytes={fmt_size(candidate.chunk_bytes)}")
    print(f"pwm_records={candidate.total_records} source_frame_bytes={fmt_size(candidate.source_frame_bytes)}")
    print(f"dma_bus_buffer_a=0x{DMA_BUS_BASE + candidate.data_base - SRAM_BASE:x}")
    if candidate.alt_data_base is not None:
        print(f"dma_bus_buffer_b=0x{DMA_BUS_BASE + candidate.alt_data_base - SRAM_BASE:x}")
    print("candidate ranges by phase:")
    for phase in PHASES:
        for item in candidate_ranges(candidate, phase):
            print(f"  {phase:18} {item.name:26} {fmt_range(item):24} size={fmt_size(item.size)}")


def explain_model(candidate: Candidate) -> None:
    print("known shared-SRAM model:")
    print("  firmware/low state:        0x20000000..0x20005fff hard reserved")
    print("  firmware feature table:    0x20005928..0x20005937 observed in rp1_core1_launch_mem.c")
    print("  firmware live low state:   0x20006000..0x20006fff hard reserved")
    print("  launch page:               0x20007000..0x20007fff before/during launch")
    print("  launch count:              0x20007020..0x20007023")
    print("  payload load:              0x20008000..payload_end before ISRAM branch")
    print("  launcher status poll:      0x200080f0..0x200080f3 fixed in rp1_core1_launch_mem.c")
    print("  common worker slots:       status/counter/control plus row-cache/chunk-debug slots")
    print("  firmware shared mailbox:   0x2000ff00..0x2000ffff hard reserved")
    print("  local core1 ISRAM/DSRAM:   0x10000000 and 0x10002000 are not shared-SRAM capacity")
    print()
    print_phase_table(candidate)


def report(candidate: Candidate, explain: bool) -> int:
    print_candidate(candidate)
    print()
    if explain:
        explain_model(candidate)
        print()

    issues = known_issues(candidate)
    error_count = sum(1 for issue in issues if issue.severity == "error")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    info_count = sum(1 for issue in issues if issue.severity == "info")
    pipeline_verdict = "ISSUES" if error_count or warning_count else "OK"
    print(f"pipeline_check={pipeline_verdict}")
    print(f"known_issue_counts=errors:{error_count},warnings:{warning_count},info:{info_count}")
    if issues:
        print("known_issues:")
        for issue in issues:
            print(f"  {issue.severity.upper()} {issue.issue_id} phase={issue.phase}")
            print(f"    {issue.message}")
            print(f"    evidence: {issue.evidence}")
            print(f"    guidance: {issue.guidance}")
    else:
        print("known_issues: none")
    print()

    all_errors = []
    all_warnings = []
    for phase in PHASES:
        errors, warnings = phase_findings(candidate, phase)
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    for warning in all_warnings:
        print(f"WARN: {warning}")
    for error in all_errors:
        print(f"ERROR: {error}")

    verdict = "PASS" if not all_errors else "FAIL"
    if all_warnings and verdict == "PASS":
        verdict = "PASS_WITH_WARNINGS"
    print(f"layout_check={verdict}")
    return 0 if not all_errors else 1


def parse_equ_file(path: Path) -> dict[str, int]:
    values: dict[str, int] = {}
    text = path.read_text()
    for match in re.finditer(r"^\s*\.equ\s+([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([^/\n]+)", text, re.M):
        name = match.group(1)
        expr = match.group(2).strip()
        try:
            values[name] = eval_int_expr(expr, values)
        except ValueError:
            continue
    return values


def eval_int_expr(expr: str, names: dict[str, int]) -> int:
    sanitized = expr.replace(":", "")
    tree = ast.parse(sanitized, mode="eval")

    def eval_node(node: ast.AST) -> int:
        if isinstance(node, ast.Expression):
            return eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub, ast.Invert)):
            value = eval_node(node.operand)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return -value
            return ~value
        if isinstance(node, ast.BinOp) and isinstance(
            node.op,
            (ast.Add, ast.Sub, ast.Mult, ast.LShift, ast.RShift, ast.BitOr, ast.BitAnd),
        ):
            left = eval_node(node.left)
            right = eval_node(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.LShift):
                return left << right
            if isinstance(node.op, ast.RShift):
                return left >> right
            if isinstance(node.op, ast.BitOr):
                return left | right
            return left & right
        raise ValueError(f"unsupported expression: {expr}")

    return eval_node(tree)


def candidate_from_args(args: argparse.Namespace) -> Candidate:
    base = PRESETS[args.preset]
    equs = parse_equ_file(args.asm) if args.asm else {}
    payload_size = args.payload_size if args.payload_size is not None else base.payload_size
    if args.payload_bin:
        payload_size = args.payload_bin.stat().st_size

    control_base = args.control_base if args.control_base is not None else equs.get("SHARED_SLAB_BASE", base.control_base)
    row_words = args.row_words if args.row_words is not None else equs.get("ROW_WORDS", base.row_words)
    chunk_records = args.chunk_records if args.chunk_records is not None else equs.get("DMA_CHUNK_RECORDS", base.chunk_records)
    plane_count = args.plane_count if args.plane_count is not None else equs.get("PLANE_COUNT", base.plane_count)
    chunk_bytes = row_words * chunk_records * 4

    if args.data_base is not None:
        data_base = args.data_base
    elif "DMA_CHUNK_DATA_BASE" in equs:
        data_base = equs["DMA_CHUNK_DATA_BASE"]
    else:
        data_base = base.data_base

    if args.alt_data_base is not None:
        alt_data_base = args.alt_data_base
    elif args.no_alt_data_base:
        alt_data_base = None
    elif "DMA_CHUNK_ALT_DATA_BASE" in equs:
        alt_data_base = equs["DMA_CHUNK_ALT_DATA_BASE"]
    elif base.alt_data_base is None:
        alt_data_base = None
    else:
        alt_data_base = data_base + chunk_bytes if base.alt_data_base == base.data_base + base.chunk_bytes else base.alt_data_base

    return Candidate(
        name=args.name or base.name,
        payload_size=payload_size,
        control_base=normalize_addr(control_base),
        row_words=row_words,
        chunk_records=chunk_records,
        plane_count=plane_count,
        data_base=normalize_addr(data_base),
        alt_data_base=normalize_addr(alt_data_base) if alt_data_base is not None else None,
        status_addr=normalize_addr(args.status_addr if args.status_addr is not None else base.status_addr),
        counter_addr=normalize_addr(args.counter_addr if args.counter_addr is not None else base.counter_addr),
        ctrl_addr=normalize_addr(args.ctrl_addr if args.ctrl_addr is not None else base.ctrl_addr),
        row_cache_base=normalize_addr(args.row_cache_base if args.row_cache_base is not None else base.row_cache_base),
        chunk_debug_base=normalize_addr(args.chunk_debug_base if args.chunk_debug_base is not None else base.chunk_debug_base),
        dma_status_addr=normalize_addr(args.dma_status_addr if args.dma_status_addr is not None else base.dma_status_addr),
        staged_after_branch=not args.dma_prelaunch,
        reuse_payload_after_branch=args.reuse_payload_after_branch,
        reuse_launch_after_branch=args.reuse_launch_after_branch or base.reuse_launch_after_branch,
        note=base.note,
    )


def print_presets() -> None:
    for name, candidate in PRESETS.items():
        print(f"{name}: {candidate.note}")


def simulate_hub75_structure(*, cols: int, rowpairs: int, plane_count: int,
                             row_major: bool) -> list[dict[str, int]]:
    rows = []
    if row_major:
        for row in range(rowpairs):
            for plane in range(plane_count):
                rows.append({"row": row, "plane": plane, "clocks": cols})
    else:
        for plane in range(plane_count):
            for row in range(rowpairs):
                rows.append({"row": row, "plane": plane, "clocks": cols})
    return rows


def check_expected_hub75_structure(*, cols: int, rowpairs: int, plane_count: int,
                                   row_major: bool) -> list[str]:
    rows = simulate_hub75_structure(
        cols=cols,
        rowpairs=rowpairs,
        plane_count=plane_count,
        row_major=row_major,
    )
    errors = []
    expected_count = rowpairs * plane_count
    if len(rows) != expected_count:
        errors.append(f"expected {expected_count} LAT intervals, got {len(rows)}")
    bad_clocks = [row for row in rows if row["clocks"] != cols]
    if bad_clocks:
        errors.append(f"{len(bad_clocks)} simulated rows have wrong clock count")
    for old, new in zip(rows, rows[1:]):
        if row_major:
            expected = (old["row"], old["plane"] + 1)
            if expected[1] == plane_count:
                expected = (old["row"] + 1, 0)
        else:
            expected = (old["row"] + 1, old["plane"])
            if expected[0] == rowpairs:
                expected = (0, old["plane"] + 1)
        if new["row"] != expected[0] or new["plane"] != expected[1]:
            errors.append("row/plane cadence broke")
            break
    return errors


def addr_from_state(state: list[int], signal_map: dict[str, int]) -> int:
    value = 0
    for bit, name in enumerate(("A", "B", "C", "D", "E")):
        if name in signal_map:
            value |= state[signal_map[name]] << bit
    return value


def parse_signal_map(value: str) -> dict[str, int]:
    mapping = {"CLK": 0, "LAT": 1, "OE": 2, "A": 3, "B": 4, "C": 5, "D": 6, "E": 7}
    if not value:
        return mapping
    for item in value.split(","):
        name, sep, raw_channel = item.partition(":")
        if not sep:
            raise argparse.ArgumentTypeError(f"bad map item {item!r}, expected NAME:CSV_COLUMN")
        name = name.upper()
        if name not in mapping:
            raise argparse.ArgumentTypeError(f"unknown signal {name!r}")
        mapping[name] = int(raw_channel, 0)
    return mapping


def check_saleae_csv(path: Path, signal_map: dict[str, int], expected_cols: int,
                     expected_rowpairs: int, expected_planes: int,
                     row_major: bool) -> int:
    column_count = max(signal_map.values()) + 1
    clk_ch = signal_map["CLK"]
    lat_ch = signal_map["LAT"]
    oe_ch = signal_map["OE"]
    addr_channels = {signal_map[name] for name in ("A", "B", "C", "D", "E") if name in signal_map}
    intervals = []
    current = None
    prev = None

    with path.open(newline="") as handle:
        rows = csv.reader(handle)
        next(rows)
        for csv_row in rows:
            t = float(csv_row[0])
            state = [int(value) for value in csv_row[1:1 + column_count]]
            if prev is None:
                prev = state
                continue
            changed = {index for index, pair in enumerate(zip(prev, state)) if pair[0] != pair[1]}
            if lat_ch in changed and prev[lat_ch] == 0 and state[lat_ch] == 1:
                if current is not None:
                    intervals.append(current)
                current = {
                    "start": t,
                    "addr": addr_from_state(state, signal_map),
                    "oe_high_at_lat": state[oe_ch] == 1,
                    "clocks": 0,
                    "addr_during_shift": 0,
                    "control_during_shift": 0,
                    "saw_oe_low": state[oe_ch] == 0,
                }
            elif current is not None:
                if clk_ch in changed and prev[clk_ch] == 0 and state[clk_ch] == 1:
                    current["clocks"] += 1
                if current["clocks"] and current["clocks"] <= expected_cols:
                    if changed & addr_channels:
                        current["addr_during_shift"] += 1
                    if lat_ch in changed or oe_ch in changed:
                        current["control_during_shift"] += 1
                if oe_ch in changed and state[oe_ch] == 0:
                    current["saw_oe_low"] = True
            prev = state

    if current is not None:
        intervals.append(current)

    checked = intervals[1:-1] if len(intervals) > 2 else intervals
    expected_rows = expected_rowpairs * expected_planes
    clocks_bad = sum(1 for row in checked if row["clocks"] != expected_cols)
    lat_unblanked = sum(1 for row in checked if not row["oe_high_at_lat"])
    missing_oe_active = sum(1 for row in checked if not row["saw_oe_low"])
    addr_during_shift = sum(row["addr_during_shift"] for row in checked)
    control_during_shift = sum(row["control_during_shift"] for row in checked)
    sequence = [row["addr"] for row in checked]
    expected_step = 0 if row_major else 1
    bad_addr_steps = 0
    if expected_step:
        bad_addr_steps = sum(1 for old, new in zip(sequence, sequence[1:]) if new != ((old + 1) % expected_rowpairs))

    print(f"saleae_rows_checked={len(checked)}")
    print(f"expected_rows_per_pwm_cycle={expected_rows}")
    print(f"expected_clocks_per_lat={expected_cols}")
    print(f"rows_bad_clock_count={clocks_bad}")
    print(f"lat_not_while_oe_blank={lat_unblanked}")
    print(f"rows_without_oe_active_period={missing_oe_active}")
    print(f"addr_edges_during_rgb_shift={addr_during_shift}")
    print(f"control_edges_during_rgb_shift={control_during_shift}")
    print(f"bad_addr_steps={bad_addr_steps}")
    verdict = "PASS" if checked and not any((
        clocks_bad,
        lat_unblanked,
        missing_oe_active,
        addr_during_shift,
        control_during_shift,
        bad_addr_steps,
    )) else "FAIL"
    print(f"saleae_structure_check={verdict}")
    return 0 if verdict == "PASS" else 1


def selftest() -> int:
    expectations = {
        "async8-current": True,
        "failed-async16-6000-a000-b800": False,
        "failed-async16-6000-a000-e800": False,
        "failed-async16-6000-a000-f000": False,
        "proposed-safe-async16-after-branch": True,
    }
    for name, should_pass in expectations.items():
        candidate = PRESETS[name]
        errors = [issue for issue in known_issues(candidate) if issue.severity == "error"]
        if bool(not errors) != should_pass:
            print(f"selftest failed for {name}: errors={errors}", file=sys.stderr)
            return 1

    errors = check_expected_hub75_structure(cols=256, rowpairs=32, plane_count=6, row_major=True)
    if errors:
        print(f"hub75 structure selftest failed: {errors}", file=sys.stderr)
        return 1
    print("selftest=PASS")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate RP1 shared-SRAM ranges for HUB75 core1 DMA candidates."
    )
    parser.add_argument("--preset", choices=sorted(PRESETS), default="async8-current")
    parser.add_argument("--list-presets", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--name")
    parser.add_argument("--asm", type=Path, help="optional wrapper .s file to read .equ values from")
    parser.add_argument("--payload-bin", type=Path, help="use this .bin size as payload size")
    parser.add_argument("--payload-size", type=parse_int)
    parser.add_argument("--control-base", type=parse_int)
    parser.add_argument("--data-base", type=parse_int)
    parser.add_argument("--alt-data-base", type=parse_int)
    parser.add_argument("--no-alt-data-base", action="store_true")
    parser.add_argument("--row-words", type=int)
    parser.add_argument("--chunk-records", type=int)
    parser.add_argument("--plane-count", type=int)
    parser.add_argument("--status-addr", type=parse_int)
    parser.add_argument("--counter-addr", type=parse_int)
    parser.add_argument("--ctrl-addr", type=parse_int)
    parser.add_argument("--row-cache-base", type=parse_int)
    parser.add_argument("--chunk-debug-base", type=parse_int)
    parser.add_argument("--dma-status-addr", type=parse_int)
    parser.add_argument("--dma-prelaunch", action="store_true",
                        help="model DMA buffers as written before the ISRAM branch")
    parser.add_argument("--reuse-payload-after-branch", action="store_true", default=True)
    parser.add_argument("--no-reuse-payload-after-branch", action="store_false",
                        dest="reuse_payload_after_branch")
    parser.add_argument("--reuse-launch-after-branch", action="store_true")
    parser.add_argument("--saleae-csv", type=Path, help="optional Saleae digital.csv structure check")
    parser.add_argument("--saleae-map", type=parse_signal_map, default=parse_signal_map(""))
    parser.add_argument("--saleae-cols", type=int, default=256)
    parser.add_argument("--saleae-rowpairs", type=int, default=32)
    parser.add_argument("--saleae-planes", type=int, default=6)
    parser.add_argument("--saleae-plane-major", action="store_true",
                        help="expect plane-major row cadence instead of row-major")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.list_presets:
        print_presets()
        return 0
    if args.selftest:
        return selftest()
    if args.saleae_csv:
        return check_saleae_csv(
            args.saleae_csv,
            args.saleae_map,
            args.saleae_cols,
            args.saleae_rowpairs,
            args.saleae_planes,
            not args.saleae_plane_major,
        )
    candidate = candidate_from_args(args)
    return report(candidate, args.explain)


if __name__ == "__main__":
    raise SystemExit(main())
