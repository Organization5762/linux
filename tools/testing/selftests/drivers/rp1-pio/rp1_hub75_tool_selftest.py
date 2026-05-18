#!/usr/bin/env python3
"""Offline regression tests for RP1 HUB75 debug/checker tools."""

import argparse
import ast
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import rp1_hub75_counter_monitor as counter_monitor


SIGNALS = ("CLK", "LAT", "OE", "A", "B", "C", "D")
PAGE_SIZE = 4096
RP1H_DEFAULT_COLS = 64
RP1H_DEFAULT_ROWS = 64
RP1H_DEFAULT_PWM_BITS = 11
RP1H_MAX_COLS = 256
RP1H_MAX_ROWS = 64
RP1H_MAX_PWM_BITS = 11
RP1H_MAX_PANELS = 4
RP1H_WORDS_PER_PIXEL = 2
RP1H_TRAILER_WORDS = 2
RP1H_RGB6_BITS_PER_PIXEL = 6
RP1H_MAX_MMAP_SIZE = 8 * 1024 * 1024
U32_MAX = (1 << 32) - 1
EAGAIN = -11
EBUSY = -16
EINVAL = -22
ETIMEDOUT = -110
RP1H_MAPPING_ADAFRUIT_HAT_PWM = 0
RP1H_FORMAT_RGB888 = 0
RP1H_STREAM_RIO32 = 0
RP1H_STREAM_RGB6_PACKED = 1
RP1H_STREAM_RGB6_BYTE = 2
RP1H_STREAM_STATE32 = 3
RP1H_F_E_LINE_PRESENT = 1 << 0
RP1H_QUEUE_F_NONBLOCK = 1 << 0
RP1H_QUEUE_F_REPLACE_PENDING = 1 << 1
EPOLLIN = 0x001
EPOLLOUT = 0x004
EPOLLRDNORM = 0x040
EPOLLWRNORM = 0x100
RP1H_GPIO_R1 = 5
RP1H_GPIO_G1 = 13
RP1H_GPIO_B1 = 6
RP1H_GPIO_R2 = 12
RP1H_GPIO_G2 = 16
RP1H_GPIO_B2 = 23
RP1H_GPIO_A = 22
RP1H_GPIO_B = 26
RP1H_GPIO_C = 27
RP1H_GPIO_D = 20
RP1H_GPIO_E = 24
RP1H_GPIO_CLK = 17
RP1H_GPIO_LAT = 21
RP1H_GPIO_OE = 18
RP1H_MAGIC = 0x52314837
RP1H_VERSION = 1
RP1H_DEVICE_NAME = "rp1-hub75"
DEFAULT_DEVICE = f"/dev/{RP1H_DEVICE_NAME}"
SEED_ROWS = 32
SEED_COLS = 64
HOST_LINUX_TYPES_H = """\
#ifndef _TOOLS_SELFTEST_LINUX_TYPES_H
#define _TOOLS_SELFTEST_LINUX_TYPES_H

#include <stdint.h>

typedef uint8_t __u8;
typedef uint16_t __u16;
typedef uint32_t __u32;
typedef uint64_t __u64;
typedef int8_t __s8;
typedef int16_t __s16;
typedef int32_t __s32;
typedef int64_t __s64;

#endif
"""

HOST_LINUX_IOCTL_H = """\
#ifndef _TOOLS_SELFTEST_LINUX_IOCTL_H
#define _TOOLS_SELFTEST_LINUX_IOCTL_H

#include <sys/ioctl.h>

#endif
"""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def write_host_uapi_shims(include_dir: Path) -> None:
    linux_dir = include_dir / "linux"
    linux_dir.mkdir(parents=True, exist_ok=True)
    (linux_dir / "types.h").write_text(HOST_LINUX_TYPES_H)
    (linux_dir / "ioctl.h").write_text(HOST_LINUX_IOCTL_H)


def define_value(text: str, name: str) -> str:
    match = re.search(rf"^#define\s+{re.escape(name)}\s+([^\s/]+)", text, re.M)
    require(match is not None, f"missing define {name}")
    return match.group(1)


def define_line(text: str, name: str) -> str:
    match = re.search(rf"^(#define\s+{re.escape(name)}\s+.+)$", text, re.M)
    require(match is not None, f"missing define line {name}")
    return " ".join(match.group(1).split())


def parse_c_int_expr(expr: str) -> int:
    sanitized = re.sub(r"\b(0x[0-9a-fA-F]+|\d+)[uUlL]+\b", r"\1", expr).strip()
    tree = ast.parse(sanitized, mode="eval")

    def eval_node(node: ast.AST) -> int:
        if isinstance(node, ast.Expression):
            return eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub, ast.Invert)):
            value = eval_node(node.operand)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return -value
            return ~value
        if isinstance(node, ast.BinOp) and isinstance(
            node.op,
            (ast.LShift, ast.RShift, ast.BitOr, ast.BitAnd, ast.BitXor, ast.Add, ast.Sub),
        ):
            left = eval_node(node.left)
            right = eval_node(node.right)

            if isinstance(node.op, ast.LShift):
                return left << right
            if isinstance(node.op, ast.RShift):
                return left >> right
            if isinstance(node.op, ast.BitOr):
                return left | right
            if isinstance(node.op, ast.BitAnd):
                return left & right
            if isinstance(node.op, ast.BitXor):
                return left ^ right
            if isinstance(node.op, ast.Add):
                return left + right
            return left - right
        raise AssertionError(f"unsupported integer expression: {expr}")

    return eval_node(tree)


def enum_value(text: str, enum_name: str, item: str) -> int:
    match = re.search(rf"enum\s+{re.escape(enum_name)}\s*\{{(?P<body>.*?)\}};", text, re.S)
    require(match is not None, f"missing enum {enum_name}")
    value = 0
    for raw_line in match.group("body").splitlines():
        line = raw_line.split("/*", 1)[0].split("//", 1)[0].strip().rstrip(",")
        if not line:
            continue
        if "=" in line:
            name, raw_value = [part.strip() for part in line.split("=", 1)]
            value = parse_c_int_expr(raw_value)
        else:
            name = line
        if name == item:
            return value
        value += 1
    raise AssertionError(f"missing enum item {item} in {enum_name}")


def pin(gpio: int) -> int:
    return 1 << gpio


def page_align(value: int) -> int:
    return (value + PAGE_SIZE - 1) & -PAGE_SIZE


def validate_packer_geometry(*, cols: int, rows: int, pwm_bits: int,
                             stream_format: int, panels: int,
                             flags: int, lane_count: int = 0,
                             chain_length: int = 0,
                             addr_line_count: int = 0,
                             slot_count: int = 0) -> dict[str, int]:
    # Keep this in sync with drivers/misc/rp1-hub75.c:rp1h_validate_config().
    if cols == 0:
        cols = RP1H_DEFAULT_COLS
    if rows == 0:
        rows = RP1H_DEFAULT_ROWS
    if pwm_bits == 0:
        pwm_bits = RP1H_DEFAULT_PWM_BITS
    if panels == 0:
        panels = 1
    if lane_count == 0:
        lane_count = panels
    if chain_length == 0:
        chain_length = 1
    if cols > RP1H_MAX_COLS or cols & (cols - 1):
        raise ValueError("cols must be a power of two up to 256")
    if rows < 16 or rows > RP1H_MAX_ROWS or rows & (rows - 1):
        raise ValueError("rows must be a power of two from 16 to 64")
    if pwm_bits < 1 or pwm_bits > RP1H_MAX_PWM_BITS:
        raise ValueError("pwm_bits out of range")
    if panels < 1 or panels > RP1H_MAX_PANELS:
        raise ValueError("panel_count out of range")
    if lane_count < 1 or lane_count > panels:
        raise ValueError("lane_count out of range")
    if chain_length < 1 or chain_length > panels:
        raise ValueError("chain_length out of range")
    if lane_count * chain_length != panels:
        raise ValueError("lane_count * chain_length must match panel_count")
    if stream_format not in (
        RP1H_STREAM_RIO32,
        RP1H_STREAM_RGB6_PACKED,
        RP1H_STREAM_RGB6_BYTE,
        RP1H_STREAM_STATE32,
    ):
        raise ValueError("unknown stream format")
    if panels > 1 and stream_format not in (RP1H_STREAM_RGB6_PACKED, RP1H_STREAM_RGB6_BYTE):
        raise ValueError("multi-panel mode is RGB6-only")
    if flags & ~RP1H_F_E_LINE_PRESENT:
        raise ValueError("unknown flags set")
    if (flags & RP1H_F_E_LINE_PRESENT) and rows < 64:
        raise ValueError("E-line requires 64-row panels")

    row_pairs = rows // 2
    expected_addr_line_count = int(math.log2(row_pairs))
    if addr_line_count == 0:
        addr_line_count = expected_addr_line_count
    if addr_line_count != expected_addr_line_count:
        raise ValueError("addr_line_count does not match row geometry")
    if slot_count and (slot_count & (slot_count - 1) or slot_count != 2):
        raise ValueError("slot_count must be 0 or the current double-buffered value 2")
    if chain_length != 1:
        raise ValueError("chain_length > 1 is not supported by the current packer")

    if stream_format == RP1H_STREAM_RGB6_PACKED:
        bits_per_pixel = RP1H_RGB6_BITS_PER_PIXEL
        words_per_row_plane = math.ceil(cols * panels * bits_per_pixel / 32)
    elif stream_format == RP1H_STREAM_RGB6_BYTE:
        bits_per_pixel = 8
        words_per_row_plane = math.ceil(cols * panels / 4)
    elif stream_format == RP1H_STREAM_STATE32:
        bits_per_pixel = 1
        words_per_row_plane = cols
    else:
        bits_per_pixel = 1
        words_per_row_plane = cols * RP1H_WORDS_PER_PIXEL + RP1H_TRAILER_WORDS

    words_per_frame = row_pairs * pwm_bits * words_per_row_plane
    slot_stride_bytes = page_align(words_per_frame * 4) if slot_count else 0
    mmap_size = page_align(
        page_align(196) +
        (slot_count * slot_stride_bytes if slot_count else words_per_frame * 4)
    )
    if words_per_frame > U32_MAX or mmap_size > RP1H_MAX_MMAP_SIZE:
        raise ValueError("packed stream exceeds ABI limits")
    bytes_per_row_plane = words_per_row_plane * 4
    bytes_per_row_plane_aligned = (bytes_per_row_plane + 255) & ~255

    return {
        "frame_bytes": cols * rows * 3 * panels,
        "row_pairs": row_pairs,
        "lane_count": lane_count,
        "chain_length": chain_length,
        "addr_line_count": addr_line_count,
        "bits_per_pixel": bits_per_pixel,
        "words_per_row_plane": words_per_row_plane,
        "bytes_per_row_plane": bytes_per_row_plane,
        "words_per_row_plane_aligned": bytes_per_row_plane_aligned // 4,
        "bytes_per_row_plane_aligned": bytes_per_row_plane_aligned,
        "words_per_frame": words_per_frame,
        "slot_count": slot_count,
        "slot_stride_bytes": slot_stride_bytes,
        "mmap_size": mmap_size,
    }


def addr_mask(row: int) -> int:
    mask = 0

    if row & (1 << 0):
        mask |= pin(RP1H_GPIO_A)
    if row & (1 << 1):
        mask |= pin(RP1H_GPIO_B)
    if row & (1 << 2):
        mask |= pin(RP1H_GPIO_C)
    if row & (1 << 3):
        mask |= pin(RP1H_GPIO_D)
    if row & (1 << 4):
        mask |= pin(RP1H_GPIO_E)

    return mask


def rgb6_bits(*, pwm_bits: int, top: tuple[int, int, int], bottom: tuple[int, int, int],
              plane: int) -> int:
    shift = pwm_bits - 8 if pwm_bits > 8 else 0
    bit = 1 << plane
    rgb = 0

    if ((top[0] << shift) & bit) != 0:
        rgb |= 1 << 0
    if ((top[1] << shift) & bit) != 0:
        rgb |= 1 << 1
    if ((top[2] << shift) & bit) != 0:
        rgb |= 1 << 2
    if ((bottom[0] << shift) & bit) != 0:
        rgb |= 1 << 3
    if ((bottom[1] << shift) & bit) != 0:
        rgb |= 1 << 4
    if ((bottom[2] << shift) & bit) != 0:
        rgb |= 1 << 5

    return rgb


def phase_graycode(value: int) -> int:
    return value ^ (value >> 1)


def seed_pattern_rgb6(pattern: str, *, row: int, col: int, seq: int = 0) -> int:
    phase = (seq + row * 3 + col) & 7
    lower_phase = (phase + row) & 7
    rgb = 0

    if pattern == "phase-stagger":
        if phase & 1:
            rgb |= 1 << 0
        if phase & 2:
            rgb |= 1 << 1
        if phase & 4:
            rgb |= 1 << 2
        if phase & 2:
            rgb |= 1 << 3
        if phase & 4:
            rgb |= 1 << 4
        if phase & 1:
            rgb |= 1 << 5
        return rgb

    if pattern == "phase-redstagger":
        if phase & 1:
            rgb |= 1 << 0
        if phase & 2:
            rgb |= 1 << 1
        if phase & 4:
            rgb |= 1 << 2
        if phase & 2:
            rgb |= 1 << 3
        if lower_phase & 2:
            rgb |= 1 << 4
        if lower_phase & 4:
            rgb |= 1 << 5
        return rgb

    if pattern == "phase-graycode":
        upper_gray = phase_graycode(phase)
        lower_gray = phase_graycode(lower_phase)

        if upper_gray & 1:
            rgb |= 1 << 0
        if upper_gray & 2:
            rgb |= 1 << 1
        if upper_gray & 4:
            rgb |= 1 << 2
        if lower_gray & 1:
            rgb |= 1 << 3
        if lower_gray & 2:
            rgb |= 1 << 4
        if lower_gray & 4:
            rgb |= 1 << 5
        return rgb

    if pattern == "phase-graycode-redguard":
        upper_gray = phase_graycode(phase)
        lower_gray = phase_graycode(lower_phase)

        if upper_gray & 2:
            rgb |= 1 << 0
        if upper_gray & 1:
            rgb |= 1 << 1
        if upper_gray & 4:
            rgb |= 1 << 2
        if lower_gray & 2:
            rgb |= 1 << 3
        if lower_gray & 1:
            rgb |= 1 << 4
        if lower_gray & 4:
            rgb |= 1 << 5
        return rgb

    if pattern == "phase-graycode-pairguard":
        upper_gray = phase_graycode(phase)
        lower_pairguard_phase = (phase + (4 if row & 1 else 0)) & 7
        lower_gray = phase_graycode(lower_pairguard_phase)

        if upper_gray & 1:
            rgb |= 1 << 0
        if upper_gray & 2:
            rgb |= 1 << 1
        if upper_gray & 4:
            rgb |= 1 << 2
        if lower_gray & 1:
            rgb |= 1 << 4
        if lower_gray & 2:
            rgb |= 1 << 5
        if lower_gray & 4:
            rgb |= 1 << 3
        return rgb

    if pattern != "phase":
        raise AssertionError(f"unexpected seed pattern {pattern}")

    if phase & 1:
        rgb |= 1 << 0
    if phase & 2:
        rgb |= 1 << 1
    if phase & 4:
        rgb |= 1 << 2
    if lower_phase & 1:
        rgb |= 1 << 3
    if lower_phase & 2:
        rgb |= 1 << 4
    if lower_phase & 4:
        rgb |= 1 << 5

    return rgb


def content_transition_metrics(pattern: str) -> dict[str, float | dict[str, int]]:
    states = [
        seed_pattern_rgb6(pattern, row=row, col=col)
        for row in range(SEED_ROWS)
        for col in range(SEED_COLS)
    ]
    flips = 0
    pair_events = {"R": 0, "G": 0, "B": 0}
    pair_masks = {
        "R": (1 << 0) | (1 << 3),
        "G": (1 << 1) | (1 << 4),
        "B": (1 << 2) | (1 << 5),
    }

    for prev, curr in zip(states, states[1:]):
        delta = prev ^ curr

        flips += delta.bit_count()
        for name, mask in pair_masks.items():
            if delta & mask == mask:
                pair_events[name] += 1

    return {
        "avg_flips": flips / (len(states) - 1),
        "pair_events": pair_events,
    }


def pack_rgb6_byte_row(*, cols: int, panels: int, pwm_bits: int,
                       top_pixels: list[list[tuple[int, int, int]]],
                       bottom_pixels: list[list[tuple[int, int, int]]],
                       plane: int) -> list[int]:
    payload = []

    for col in range(cols):
        for panel in range(panels):
            payload.append(
                rgb6_bits(
                    pwm_bits=pwm_bits,
                    top=top_pixels[panel][col],
                    bottom=bottom_pixels[panel][col],
                    plane=plane,
                )
            )

    while len(payload) % 4:
        payload.append(0)

    return payload


def pack_rgb6_packed_row(*, cols: int, panels: int, pwm_bits: int,
                         top_pixels: list[list[tuple[int, int, int]]],
                         bottom_pixels: list[list[tuple[int, int, int]]],
                         plane: int) -> list[int]:
    words = []
    acc = 0
    bits = 0

    for col in range(cols):
        for panel in range(panels):
            acc |= (
                rgb6_bits(
                    pwm_bits=pwm_bits,
                    top=top_pixels[panel][col],
                    bottom=bottom_pixels[panel][col],
                    plane=plane,
                )
                << bits
            )
            bits += RP1H_RGB6_BITS_PER_PIXEL

            if bits >= 32:
                words.append(acc & 0xFFFFFFFF)
                acc >>= 32
                bits -= 32

    if bits:
        words.append(acc & 0xFFFFFFFF)

    return words


def find_free_slot(*, slot_count: int, displayed_slot: int, pending_slot: int) -> int:
    for slot in range(slot_count):
        if slot != displayed_slot and slot != pending_slot:
            return slot

    return -1


def choose_queue_slot(*, slot_count: int, displayed_slot: int, pending_slot: int,
                      flags: int) -> tuple[int, bool]:
    slot = find_free_slot(
        slot_count=slot_count,
        displayed_slot=displayed_slot,
        pending_slot=pending_slot,
    )
    replaced_pending = False

    if slot < 0 and (flags & RP1H_QUEUE_F_REPLACE_PENDING) and pending_slot >= 0:
        slot = pending_slot
        replaced_pending = True

    return slot, replaced_pending


def queue_frame_state(state: dict[str, int], *, flags: int, frame_bytes: int) -> tuple[int, int]:
    slot, replaced_pending = choose_queue_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
        flags=flags,
    )
    require(slot >= 0, "queue state unexpectedly had no free slot")

    if replaced_pending:
        state["frames_dropped"] += 1

    state["frames_packed"] += 1
    state["frames_queued"] += 1
    state["bytes_packed"] += frame_bytes
    state["queued_seq"] += 1
    state["pending_seq"] = state["queued_seq"]
    state["pending_slot"] = slot

    return state["queued_seq"], slot


def queue_attempt_state(state: dict[str, int], *, flags: int) -> tuple[str, int]:
    if not state.get("buf_configured", True) or not state.get("slot_count", 0):
        return "error", EINVAL

    slot, _ = choose_queue_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
        flags=flags,
    )
    if slot < 0 and not (flags & RP1H_QUEUE_F_REPLACE_PENDING):
        if flags & RP1H_QUEUE_F_NONBLOCK:
            return "error", EBUSY
        return "wait", 0

    return "queue", slot


def signal_vsync_state(state: dict[str, int]) -> tuple[int, int]:
    state["vsync_count"] += 1

    if state["pending_slot"] >= 0:
        state["displayed_slot"] = state["pending_slot"]
        state["presented_seq"] = state["pending_seq"]
        state["pending_slot"] = -1
        state["pending_seq"] = 0
        state["frames_presented"] += 1

    displayed_slot = state["displayed_slot"] if state["displayed_slot"] >= 0 else U32_MAX
    return state["presented_seq"], displayed_slot


def queue_header_snapshot(state: dict[str, int]) -> dict[str, int]:
    return {
        "frame_seq": state["frames_packed"],
        "producer_head": state["queued_seq"],
        "consumer_tail": state["presented_seq"],
    }


def wait_present_state(state: dict[str, int], *, seq: int, timeout_ns: int) -> tuple[int, int]:
    if not state.get("buf_configured", True) or not state.get("slot_count", 0):
        return -1, EINVAL

    if seq == 0:
        seq = state["presented_seq"] + 1
    if state["presented_seq"] >= seq:
        return state["presented_seq"], 0
    if timeout_ns == 0:
        return state["presented_seq"], EAGAIN
    if timeout_ns < 0:
        return state["presented_seq"], 1

    return state["presented_seq"], ETIMEDOUT


def poll_mask_state(state: dict[str, int]) -> int:
    if not state.get("buf_configured", True) or not state.get("slot_count", 0):
        return 0

    mask = 0
    if find_free_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
    ) >= 0:
        mask |= EPOLLOUT | EPOLLWRNORM
    if state["presented_seq"]:
        mask |= EPOLLIN | EPOLLRDNORM

    return mask


def run(cmd: list[str], *, expect: int = 0, stdout=None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, text=True, stdout=stdout or subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode != expect:
        if proc.stdout:
            print(proc.stdout, end="")
        raise AssertionError(f"{' '.join(cmd)} returned {proc.returncode}, expected {expect}")
    return proc


def extract_struct_body(text: str, name: str) -> str:
    match = re.search(rf"struct\s+{re.escape(name)}\s*\{{(?P<body>.*?)\}};", text, re.S)
    require(match is not None, f"missing struct {name}")
    body = re.sub(r"/\*.*?\*/", "", match.group("body"), flags=re.S)
    lines = []
    for raw_line in body.splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if line:
            lines.append(" ".join(line.split()))
    normalized = "\n".join(lines)
    for old, new in (
        ("__u8", "uint8_t"),
        ("__u16", "uint16_t"),
        ("__u32", "uint32_t"),
        ("__u64", "uint64_t"),
        ("__s8", "int8_t"),
        ("__s16", "int16_t"),
        ("__s32", "int32_t"),
        ("__s64", "int64_t"),
    ):
        normalized = normalized.replace(old, new)
    return normalized


def extract_typedef_struct_body(text: str, name: str) -> str:
    match = re.search(rf"typedef\s+struct\s*\{{(?P<body>.*?)\}}\s*{re.escape(name)};", text, re.S)
    require(match is not None, f"missing typedef struct {name}")
    body = re.sub(r"/\*.*?\*/", "", match.group("body"), flags=re.S)
    lines = []
    for raw_line in body.splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if line:
            lines.append(" ".join(line.split()))
    return "\n".join(lines)


def probe_tools_uapi_abi(root: Path) -> dict[str, int]:
    include_dir = root / "tools" / "include" / "uapi"
    source = "\n".join(
        [
            "#include <stddef.h>",
            "#include <stdio.h>",
            "#include <misc/rp1_hub75_if.h>",
            "int main(void) {",
            '    printf("config_size=%zu\\n", sizeof(struct rp1h_config));',
            '    printf("config_stream_format_offset=%zu\\n", offsetof(struct rp1h_config, stream_format));',
            '    printf("config_words_per_row_plane_aligned_offset=%zu\\n", offsetof(struct rp1h_config, words_per_row_plane_aligned));',
            '    printf("config_lane_count_offset=%zu\\n", offsetof(struct rp1h_config, lane_count));',
            '    printf("config_slot_count_offset=%zu\\n", offsetof(struct rp1h_config, slot_count));',
            '    printf("config_reserved1_offset=%zu\\n", offsetof(struct rp1h_config, reserved1));',
            '    printf("pack_frame_size=%zu\\n", sizeof(struct rp1h_pack_frame));',
            '    printf("pack_frame_data_offset=%zu\\n", offsetof(struct rp1h_pack_frame, data));',
            '    printf("queue_frame_size=%zu\\n", sizeof(struct rp1h_queue_frame));',
            '    printf("queue_frame_flags_offset=%zu\\n", offsetof(struct rp1h_queue_frame, flags));',
            '    printf("queue_frame_slot_index_offset=%zu\\n", offsetof(struct rp1h_queue_frame, slot_index));',
            '    printf("queue_frame_data_offset=%zu\\n", offsetof(struct rp1h_queue_frame, data));',
            '    printf("queue_frame_seq_offset=%zu\\n", offsetof(struct rp1h_queue_frame, seq));',
            '    printf("wait_present_size=%zu\\n", sizeof(struct rp1h_wait_present));',
            '    printf("wait_present_timeout_ns_offset=%zu\\n", offsetof(struct rp1h_wait_present, timeout_ns));',
            '    printf("wait_present_presented_seq_offset=%zu\\n", offsetof(struct rp1h_wait_present, presented_seq));',
            '    printf("vsync_size=%zu\\n", sizeof(struct rp1h_vsync));',
            '    printf("vsync_flags_offset=%zu\\n", offsetof(struct rp1h_vsync, flags));',
            '    printf("vsync_presented_seq_offset=%zu\\n", offsetof(struct rp1h_vsync, presented_seq));',
            '    printf("vsync_displayed_slot_offset=%zu\\n", offsetof(struct rp1h_vsync, displayed_slot));',
            '    printf("stats_size=%zu\\n", sizeof(struct rp1h_stats));',
            '    printf("stats_words_per_frame_offset=%zu\\n", offsetof(struct rp1h_stats, words_per_frame));',
            '    printf("present_stats_size=%zu\\n", sizeof(struct rp1h_present_stats));',
            '    printf("present_stats_presented_seq_offset=%zu\\n", offsetof(struct rp1h_present_stats, presented_seq));',
            '    printf("present_stats_displayed_slot_offset=%zu\\n", offsetof(struct rp1h_present_stats, displayed_slot));',
            '    printf("present_stats_pending_slot_offset=%zu\\n", offsetof(struct rp1h_present_stats, pending_slot));',
            '    printf("mmap_header_size=%zu\\n", sizeof(struct rp1h_mmap_header));',
            '    printf("mmap_header_dwell_offset=%zu\\n", offsetof(struct rp1h_mmap_header, dwell));',
            '    printf("mmap_header_stream_format_offset=%zu\\n", offsetof(struct rp1h_mmap_header, stream_format));',
            '    printf("mmap_header_words_per_row_plane_aligned_offset=%zu\\n", offsetof(struct rp1h_mmap_header, words_per_row_plane_aligned));',
            '    printf("mmap_header_lane_count_offset=%zu\\n", offsetof(struct rp1h_mmap_header, lane_count));',
            '    printf("mmap_header_slot_count_offset=%zu\\n", offsetof(struct rp1h_mmap_header, slot_count));',
            '    printf("mmap_header_slot_stride_bytes_offset=%zu\\n", offsetof(struct rp1h_mmap_header, slot_stride_bytes));',
            '    printf("mmap_header_producer_head_offset=%zu\\n", offsetof(struct rp1h_mmap_header, producer_head));',
            '    printf("mmap_header_consumer_tail_offset=%zu\\n", offsetof(struct rp1h_mmap_header, consumer_tail));',
            '    printf("mmap_header_buffer_dma_addr_lo_offset=%zu\\n", offsetof(struct rp1h_mmap_header, buffer_dma_addr_lo));',
            '    printf("mmap_header_slot_dma_addr_lo_offset=%zu\\n", offsetof(struct rp1h_mmap_header, slot_dma_addr_lo));',
            '    printf("ioc_magic=%u\\n", RP1H_IOC_MAGIC);',
            '    printf("ioc_config=%lu\\n", (unsigned long)RP1H_CONFIG);',
            '    printf("ioc_pack_frame=%lu\\n", (unsigned long)RP1H_PACK_FRAME);',
            '    printf("ioc_get_stats=%lu\\n", (unsigned long)RP1H_GET_STATS);',
            '    printf("ioc_queue_frame=%lu\\n", (unsigned long)RP1H_QUEUE_FRAME);',
            '    printf("ioc_wait_present=%lu\\n", (unsigned long)RP1H_WAIT_PRESENT);',
            '    printf("ioc_signal_vsync=%lu\\n", (unsigned long)RP1H_SIGNAL_VSYNC);',
            '    printf("ioc_get_present_stats=%lu\\n", (unsigned long)RP1H_GET_PRESENT_STATS);',
            '    printf("queue_f_nonblock=%u\\n", RP1H_QUEUE_F_NONBLOCK);',
            '    printf("queue_f_replace_pending=%u\\n", RP1H_QUEUE_F_REPLACE_PENDING);',
            "    return 0;",
            "}",
        ]
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        shim_dir = tmp_path / "shim"
        src = tmp_path / "probe.c"
        binary = tmp_path / "probe"
        write_host_uapi_shims(shim_dir)
        src.write_text(source)
        env = os.environ.copy()
        env.setdefault("LC_ALL", "C")
        proc = subprocess.run(
            ["cc", "-I", str(shim_dir), "-I", str(include_dir), str(src), "-o", str(binary)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
        )
        if proc.returncode != 0:
            raise AssertionError(f"failed to compile tools UAPI probe:\n{proc.stdout}")
        output = run([str(binary)]).stdout

    parsed: dict[str, int] = {}
    for line in output.splitlines():
        key, value = line.split("=", 1)
        parsed[key] = int(value, 0)
    return parsed


def probe_tools_pio_uapi_abi(root: Path) -> dict[str, int]:
    include_dir = root / "tools" / "include" / "uapi"
    source = "\n".join(
        [
            "#include <stddef.h>",
            "#include <stdio.h>",
            "#include <misc/rp1_pio_if.h>",
            "int main(void) {",
            '    printf("sm_get_size=%zu\\n", sizeof(struct rp1_pio_sm_get_args));',
            '    printf("sm_get_data_offset=%zu\\n", offsetof(struct rp1_pio_sm_get_args, data));',
            '    printf("fifo_state_size=%zu\\n", sizeof(struct rp1_pio_sm_fifo_state_args));',
            '    printf("fifo_state_level_offset=%zu\\n", offsetof(struct rp1_pio_sm_fifo_state_args, level));',
            "    return 0;",
            "}",
        ]
    )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        shim_dir = tmp_path / "shim"
        src = tmp_path / "probe.c"
        binary = tmp_path / "probe"
        write_host_uapi_shims(shim_dir)
        src.write_text(source)
        env = os.environ.copy()
        env.setdefault("LC_ALL", "C")
        proc = subprocess.run(
            ["cc", "-I", str(shim_dir), "-I", str(include_dir), str(src), "-o", str(binary)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
        )
        if proc.returncode != 0:
            raise AssertionError(f"failed to compile tools PIO UAPI probe:\n{proc.stdout}")
        output = run([str(binary)]).stdout

    parsed: dict[str, int] = {}
    for line in output.splitlines():
        key, value = line.split("=", 1)
        parsed[key] = int(value, 0)
    return parsed


class CsvBuilder:
    def __init__(self):
        self.t = 0.0
        self.state = {name: 0 for name in SIGNALS}
        self.rows: list[tuple[float, dict[str, int]]] = []
        self.state["OE"] = 1
        self.emit()

    def emit(self):
        self.rows.append((self.t, self.state.copy()))

    def advance(self, seconds: float):
        self.t += seconds

    def set(self, **kwargs: int):
        self.state.update(kwargs)
        self.advance(4e-9)
        self.emit()

    def set_addr(self, value: int):
        self.set(
            A=(value >> 0) & 1,
            B=(value >> 1) & 1,
            C=(value >> 2) & 1,
            D=(value >> 3) & 1,
        )

    def pulse_lat(self):
        self.set(LAT=1)
        self.advance(16e-9)
        self.set(LAT=0)

    def pulse_clk(self):
        self.set(CLK=1)
        self.advance(16e-9)
        self.set(CLK=0)
        self.advance(16e-9)

    def write(self, path: Path):
        with path.open("w") as f:
            f.write("Time [s]," + ",".join(SIGNALS) + "\n")
            for t, state in self.rows:
                values = ",".join(str(state[name]) for name in SIGNALS)
                f.write(f"{t:.12f},{values}\n")


def write_hub75_csv(path: Path, *, rows: int = 24, bad_clock_row: int | None = None,
                    active_addr_edge_row: int | None = None,
                    pre_first_clk_addr_edge_row: int | None = None,
                    long_low_gap_row: int | None = None) -> None:
    b = CsvBuilder()
    b.set_addr(0)

    for row in range(rows):
        b.set(OE=1)
        b.set_addr(row & 0xf)
        b.advance(80e-9)
        b.pulse_lat()
        b.advance(80e-9)
        b.set(OE=0)
        b.advance(200e-9)
        b.set(OE=1)
        b.advance(80e-9)
        b.set_addr((row + 1) & 0xf)
        if row == pre_first_clk_addr_edge_row:
            b.advance(12e-9)
            b.set_addr((row + 3) & 0xf)
            b.advance(12e-9)
            b.set_addr((row + 1) & 0xf)
        b.advance(120e-9)

        clocks = 63 if row == bad_clock_row else 64
        for clk in range(clocks):
            if row == active_addr_edge_row and clk == 8:
                b.set(OE=0)
                b.set_addr((row + 2) & 0xf)
            b.pulse_clk()
            if row == long_low_gap_row and clk == 8:
                b.advance(240e-9)
        b.advance(300e-9)

    b.write(path)


def write_remote(path: Path, *, per_panel_fps: float = 300.5):
    aggregate = per_panel_fps * 4.0
    path.write_text(
        "launcher=rp1_core1_launch_mem "
        "bin=rp1_core1_rgb6cache_refillplane_fastpad_rowloop_frame11_dwell214_constred_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_clkonly_h2l2.bin "
        "seed_prog=rp1_hub75_seed_rgb6_bytes\n"
        "loading rp1_core1_rgb6cache_refillplane_fastpad_rowloop_frame11_dwell214_constred_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_clkonly_h2l2.bin "
        "to 0x20008000\n"
        "seeded-rgb6-bytes offset=0xc000 count=1 stride=2048\n"
        "status=0x52365368\n"
        "ticks_per_frame=1 panels=4 "
        f"per_panel_fps={per_panel_fps:.3f} aggregate_fps={aggregate:.3f} "
        "target_aggregate=1200.000 verdict=PASS\n"
    )


def write_channels(path: Path, channels: str = "0,1,2,3,4,5,6") -> None:
    path.write_text(f"channels={channels}\n")


def prepare_measurement(script_dir: Path, root: Path, name: str, csv_path: Path,
                        *, control_expect: int, per_panel_fps: float = 300.5) -> Path:
    out = root / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    shutil.copy2(csv_path, out / "digital.csv")
    write_remote(out / "remote.txt", per_panel_fps=per_panel_fps)
    write_channels(out / "channels.txt")

    stats_script = script_dir / "rp1_logic_csv_stats.py"
    control_script = script_dir / "rp1_hub75_control_check.py"
    stream_control_script = script_dir / "rp1_hub75_control_stream_check.py"
    with (out / "stats.txt").open("w") as f:
        run([sys.executable, str(stats_script), str(out / "digital.csv")], stdout=f)
    with (out / "control.txt").open("w") as f:
        run(
            [sys.executable, str(control_script), str(out / "digital.csv"), "--skip-boundary", "2"],
            expect=control_expect,
            stdout=f,
        )
    with (out / "control-stream.txt").open("w") as f:
        run(
            [sys.executable, str(stream_control_script), str(out / "digital.csv"), "--skip-boundary", "2"],
            expect=control_expect,
            stdout=f,
        )
    return out


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def load_report(path: Path) -> dict[str, str]:
    report = {}

    for line in path.read_text().splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        report[key] = value

    return report


def build_selftest_binary(script_dir: Path, name: str) -> Path:
    run(["make", "-C", str(script_dir), name])
    binary = script_dir / name
    require(binary.exists(), f"missing built binary: {binary}")
    return binary


def check_cli_tools(script_dir: Path) -> None:
    budget = build_selftest_binary(script_dir, "rp1_hub75_budget")
    budget_default = run([str(budget)]).stdout
    require("geometry=64x64" in budget_default, "budget default geometry changed")
    require("target_verdict=PASS" in budget_default, "budget default verdict changed")
    require("aggregate_parallel_fps=1200.000" in budget_default,
            "budget default aggregate fps changed")

    budget_alias = run(
        [
            str(budget),
            "--fps",
            "250",
            "--panels",
            "3",
            "--clk-mhz",
            "8.0",
            "--stream-mibs",
            "70.0",
        ]
    ).stdout
    require("panel_fps=250.000 aggregate_fps=750.000" in budget_alias,
            "budget --fps alias changed")
    require("target_verdict=MISS" in budget_alias,
            "budget verdict threshold changed")
    run([str(budget), "--rows", "63"], expect=1)

    write_bench = build_selftest_binary(script_dir, "rp1_sram_write_bench")
    help_text = run([str(write_bench), "--help"]).stdout
    require("Positional arguments are retained for compatibility" in help_text,
            "sram_write_bench help lost positional compatibility text")
    invalid_write = run([str(write_bench), "--bytes", "3"], expect=2).stdout
    require("32-bit aligned" in invalid_write,
            "sram_write_bench alignment validation changed")
    method_error = run([str(write_bench), "--method", "bogus"], expect=2).stdout
    require("unknown method: bogus" in method_error,
            "sram_write_bench method validation changed")

    pack = build_selftest_binary(script_dir, "rp1_hub75_pack")
    pack_help = run([str(pack), "--help"]).stdout
    require(DEFAULT_DEVICE in pack_help,
            "hub75_pack help lost default device path")
    require("--queue" in pack_help,
            "hub75_pack help lost queued-mode option")
    require("--external-vsync" in pack_help,
            "hub75_pack help lost external-vsync option")
    require("--replace-pending" in pack_help,
            "hub75_pack help lost replace-pending option")
    bad_stream = run([str(pack), "--stream", "bogus"], expect=2).stdout
    require("unknown stream format: bogus" in bad_stream,
            "hub75_pack stream validation changed")
    bad_queue_combo = run([str(pack), "--external-vsync"], expect=2).stdout
    require("--external-vsync and --replace-pending require --queue" in bad_queue_combo,
            "hub75_pack queue option validation changed")
    missing_gate = run([str(pack)], expect=2, stdout=subprocess.PIPE).stdout
    require("requires RP1_HUB75=1 or --force" in missing_gate,
            "hub75_pack environment gate changed")

    seed_rows = build_selftest_binary(script_dir, "rp1_hub75_seed_rows")
    seed_rows_err = run([str(seed_rows), "0xffff", "1"], expect=2).stdout
    require("offset out of mapped SRAM range" in seed_rows_err,
            "seed_rows bounds validation changed")

    uapi_layout = build_selftest_binary(script_dir, "rp1_hub75_uapi_layout")
    layout_out = run([str(uapi_layout)]).stdout
    require("rp1_hub75_uapi_layout=PASS" in layout_out,
            "uapi layout selftest failed")


def check_measurement_summary_tools(script_dir: Path, good: Path, bad_addr: Path,
                                    pre_first_clk: Path) -> None:
    result_summary = script_dir / "rp1_hub75_result_summary.py"
    suite_summary = script_dir / "rp1_hub75_suite_summary.py"
    checked_in_frontier = script_dir / "results" / "hub75-frontier-phase18v-full-20260429"

    bad_addr_summary = run([sys.executable, str(result_summary), str(bad_addr)]).stdout
    require("control_addr_edges_dominant=" in bad_addr_summary,
            "result summary lost dominant address victim line")
    require("control_addr_edges_victim=" in bad_addr_summary,
            "result summary lost normalized address victim line")
    pre_first_clk_summary = run([sys.executable, str(result_summary), str(pre_first_clk)]).stdout
    require("control_addr_edges_before_first_clk=" in pre_first_clk_summary,
            "result summary lost row-start address edge count")
    require("control_extra_addr_edges_before_first_clk_dominant=" in pre_first_clk_summary,
            "result summary lost row-start dominant victim line")

    if checked_in_frontier.exists():
        frontier_summary = run([sys.executable, str(result_summary), str(checked_in_frontier)]).stdout
        require("control_addr_short_edges_le32ns_dominant=" in frontier_summary,
                "result summary lost dominant short-pulse victim line")
        require("control_addr_short_edges_le32ns_victim=" in frontier_summary,
                "result summary lost normalized short-pulse victim line")

    suite_out = run([sys.executable, str(suite_summary), str(bad_addr.parent)]).stdout
    require("addr_chatter_dominant\taddr_chatter_victim\taddr_short_dominant\taddr_short_victim" in suite_out,
            "suite summary lost normalized victim columns")
    require("A:" in suite_out,
            "suite summary lost dominant victim payloads")

    with tempfile.TemporaryDirectory() as tmpdir:
        synthetic = Path(tmpdir) / "01-synthetic-dominant"
        synthetic.mkdir()
        (synthetic / "remote.txt").write_text(
            "ticks_per_frame=1 panels=1 per_panel_fps=300.0 "
            "aggregate_fps=300.0 target_aggregate=300.0 verdict=PASS\n"
            "bytes_per_tick=1024 MiB_s=1.500 MB_s=1.572\n"
        )
        (synthetic / "stats.txt").write_text(
            "target_verdict=PASS aggregate_fps:300.0 target:300.0 "
            "clk_high_over_400ns:0 clk_low_over_400ns:0\n"
            "CLK in_row_rise_period_over=100ns:0 200ns:0 400ns:0\n"
            "CLK in_row_stall_phase_over_400ns=high:0 low:0 high_fraction:0.000\n"
            "lat_without_oe_high=0\n"
        )
        (synthetic / "control.txt").write_text(
            "control_check=PASS\n"
            "rows_checked=3\n"
            "rows_bad_clock_count=0\n"
            "rows_with_addr_change_during_64_clks=2\n"
            "addr_edges_during_64_clks=6\n"
            "addr_edges_during_64_clks_by_signal=A:1,B:4,C:1\n"
            "addr_pulse_edges_le32ns_by_signal=A:1,B:1,D:3\n"
            "min_addr_to_first_clk_ns=24.0\n"
        )

        synthetic_summary = run([sys.executable, str(result_summary), str(synthetic)]).stdout
        require("control_addr_edges_dominant=B:4 share:0.667" in synthetic_summary,
                "result summary dominant chatter payload changed")
        require("control_addr_edges_victim=B amplification:2.500 raw:4 share:0.667" in synthetic_summary,
                "result summary normalized chatter victim payload changed")
        require("control_addr_short_edges_le32ns_dominant=D:3 share:0.600" in synthetic_summary,
                "result summary dominant short-pulse payload changed")
        require("control_addr_short_edges_le32ns_victim=D amplification:9.000 raw:3 share:0.600" in synthetic_summary,
                "result summary normalized short-pulse victim payload changed")

        synthetic_suite = run([sys.executable, str(suite_summary), str(synthetic.parent)]).stdout
        require("B:4:0.667\tB:2.500x\tD:3:0.600\tD:9.000x\t24.0\t1.500" in synthetic_suite,
                "suite summary normalized victim payload formatting changed")

        merged_suite = run(
            [
                sys.executable,
                str(suite_summary),
                str(bad_addr),
                str(synthetic.parent),
            ]
        ).stdout
        require("synthetic-dominant" in merged_suite,
                "suite summary lost multi-input measurement-dir support")
        require("bad-active-addr" in merged_suite,
                "suite summary lost direct measurement-dir support")


def check_counter_monitor_math() -> None:
    good_windows = [
        {"index": 0, "delta": 300, "per_panel_fps": 300.0},
        {"index": 1, "delta": 301, "per_panel_fps": 300.4},
        {"index": 2, "delta": 300, "per_panel_fps": 299.8},
    ]
    rates, fps_span, failures = counter_monitor.evaluate_counter_result(
        good_windows,
        status=0x52365368,
        expect_status_magic="0x52365368",
        min_per_panel_fps=299.5,
        max_per_panel_fps=302.0,
        max_fps_span=1.0,
        runner_rc=0,
    )
    require(not failures, f"counter monitor good windows failed: {failures}")
    require(rates == [300.0, 300.4, 299.8], "counter monitor rates changed")
    require(abs(fps_span - 0.6) < 0.001, "counter monitor span changed")

    bad_windows = [
        {"index": 0, "delta": 0, "per_panel_fps": 0.0},
        {"index": 1, "delta": 305, "per_panel_fps": 305.0},
        {"index": 2, "delta": 299, "per_panel_fps": 299.0},
    ]
    _, _, failures = counter_monitor.evaluate_counter_result(
        bad_windows,
        status=0xdeadbeef,
        expect_status_magic="0x52365368",
        min_per_panel_fps=299.5,
        max_per_panel_fps=302.0,
        max_fps_span=1.0,
        runner_rc=7,
    )
    require(any("status" in failure for failure in failures), "counter monitor missed bad status")
    require(any("runner exited" in failure for failure in failures), "counter monitor missed runner failure")
    require(any("counter stalled" in failure for failure in failures), "counter monitor missed stall")
    require(any("below" in failure for failure in failures), "counter monitor missed low FPS")
    require(any("above" in failure for failure in failures), "counter monitor missed high FPS")
    require(any("fps span" in failure for failure in failures), "counter monitor missed FPS span")


def check_abi_and_driver_sync(script_dir: Path) -> None:
    root = script_dir.parents[4]
    header = (root / "include" / "uapi" / "misc" / "rp1_hub75_if.h").read_text()
    tools_header = (root / "tools" / "include" / "uapi" / "misc" / "rp1_hub75_if.h").read_text()
    driver = (root / "drivers" / "misc" / "rp1-hub75.c").read_text()
    tools_probe = probe_tools_uapi_abi(root)

    require(define_value(header, "RP1H_DEVICE_NAME").strip('"') == RP1H_DEVICE_NAME,
            "RP1H_DEVICE_NAME drifted from UAPI header")
    require("miscdev.name = RP1H_DEVICE_NAME;" in driver,
            "rp1-hub75 misc device name drifted from UAPI RP1H_DEVICE_NAME")
    require(int(define_value(header, "RP1H_MAGIC"), 0) == RP1H_MAGIC,
            "RP1H_MAGIC drifted from UAPI header")
    require(int(define_value(header, "RP1H_VERSION"), 0) == RP1H_VERSION,
            "RP1H_VERSION drifted from UAPI header")
    require(int(define_value(header, "RP1H_MAX_PWM_BITS"), 0) == RP1H_MAX_PWM_BITS,
            "RP1H_MAX_PWM_BITS drifted from UAPI header")
    require(define_value(header, "RP1H_IOC_MAGIC") == "'H'",
            "RP1H_IOC_MAGIC drifted from UAPI header")
    require(enum_value(header, "rp1h_mapping", "RP1H_MAPPING_ADAFRUIT_HAT_PWM") ==
            RP1H_MAPPING_ADAFRUIT_HAT_PWM,
            "RP1H_MAPPING_ADAFRUIT_HAT_PWM drifted from UAPI header")
    require(enum_value(header, "rp1h_format", "RP1H_FORMAT_RGB888") == RP1H_FORMAT_RGB888,
            "RP1H_FORMAT_RGB888 drifted from UAPI header")
    require(enum_value(header, "rp1h_flags", "RP1H_F_E_LINE_PRESENT") == RP1H_F_E_LINE_PRESENT,
            "RP1H_F_E_LINE_PRESENT drifted from UAPI header")

    require(enum_value(header, "rp1h_stream_format", "RP1H_STREAM_RIO32") == RP1H_STREAM_RIO32,
            "RP1H_STREAM_RIO32 drifted from UAPI header")
    require(enum_value(header, "rp1h_stream_format", "RP1H_STREAM_RGB6_PACKED") == RP1H_STREAM_RGB6_PACKED,
            "RP1H_STREAM_RGB6_PACKED drifted from UAPI header")
    require(enum_value(header, "rp1h_stream_format", "RP1H_STREAM_RGB6_BYTE") == RP1H_STREAM_RGB6_BYTE,
            "RP1H_STREAM_RGB6_BYTE drifted from UAPI header")
    require(enum_value(header, "rp1h_stream_format", "RP1H_STREAM_STATE32") == RP1H_STREAM_STATE32,
            "RP1H_STREAM_STATE32 drifted from UAPI header")
    require(define_value(tools_header, "RP1H_DEVICE_NAME") == define_value(header, "RP1H_DEVICE_NAME"),
            "tools UAPI RP1H_DEVICE_NAME drifted from kernel UAPI header")
    require(define_value(tools_header, "RP1H_MAGIC") == define_value(header, "RP1H_MAGIC"),
            "tools UAPI RP1H_MAGIC drifted from kernel UAPI header")
    require(define_value(tools_header, "RP1H_VERSION") == define_value(header, "RP1H_VERSION"),
            "tools UAPI RP1H_VERSION drifted from kernel UAPI header")
    require(define_value(tools_header, "RP1H_MAX_PWM_BITS") == define_value(header, "RP1H_MAX_PWM_BITS"),
            "tools UAPI RP1H_MAX_PWM_BITS drifted from kernel UAPI header")
    require(define_value(tools_header, "RP1H_IOC_MAGIC") == define_value(header, "RP1H_IOC_MAGIC"),
            "tools UAPI RP1H_IOC_MAGIC drifted from kernel UAPI header")
    for enum_name, item in (
        ("rp1h_mapping", "RP1H_MAPPING_ADAFRUIT_HAT_PWM"),
        ("rp1h_format", "RP1H_FORMAT_RGB888"),
        ("rp1h_flags", "RP1H_F_E_LINE_PRESENT"),
        ("rp1h_queue_flags", "RP1H_QUEUE_F_NONBLOCK"),
        ("rp1h_queue_flags", "RP1H_QUEUE_F_REPLACE_PENDING"),
    ):
        require(enum_value(tools_header, enum_name, item) == enum_value(header, enum_name, item),
                f"tools UAPI {item} drifted from kernel UAPI header")
    for item in (
        "RP1H_STREAM_RIO32",
        "RP1H_STREAM_RGB6_PACKED",
        "RP1H_STREAM_RGB6_BYTE",
        "RP1H_STREAM_STATE32",
    ):
        require(enum_value(tools_header, "rp1h_stream_format", item) ==
                enum_value(header, "rp1h_stream_format", item),
                f"tools UAPI {item} drifted from kernel UAPI header")
    for name in (
        "rp1h_config",
        "rp1h_pack_frame",
        "rp1h_queue_frame",
        "rp1h_wait_present",
        "rp1h_vsync",
        "rp1h_stats",
        "rp1h_present_stats",
        "rp1h_mmap_header",
    ):
        require(extract_struct_body(tools_header, name) == extract_struct_body(header, name),
                f"tools UAPI struct {name} drifted from kernel UAPI header")
    for name in (
        "RP1H_CONFIG",
        "RP1H_PACK_FRAME",
        "RP1H_GET_STATS",
        "RP1H_QUEUE_FRAME",
        "RP1H_WAIT_PRESENT",
        "RP1H_SIGNAL_VSYNC",
        "RP1H_GET_PRESENT_STATS",
    ):
        require(define_line(tools_header, name) == define_line(header, name),
                f"tools UAPI ioctl macro {name} drifted from kernel UAPI header")
    for key, expected in (
        ("config_size", 88),
        ("config_stream_format_offset", 32),
        ("config_words_per_row_plane_aligned_offset", 52),
        ("config_lane_count_offset", 60),
        ("config_slot_count_offset", 72),
        ("config_reserved1_offset", 80),
        ("pack_frame_size", 16),
        ("pack_frame_data_offset", 8),
        ("queue_frame_size", 32),
        ("queue_frame_flags_offset", 8),
        ("queue_frame_slot_index_offset", 12),
        ("queue_frame_data_offset", 16),
        ("queue_frame_seq_offset", 24),
        ("wait_present_size", 24),
        ("wait_present_timeout_ns_offset", 8),
        ("wait_present_presented_seq_offset", 16),
        ("vsync_size", 24),
        ("vsync_flags_offset", 4),
        ("vsync_presented_seq_offset", 8),
        ("vsync_displayed_slot_offset", 12),
        ("stats_size", 24),
        ("stats_words_per_frame_offset", 20),
        ("present_stats_size", 36),
        ("present_stats_presented_seq_offset", 24),
        ("present_stats_displayed_slot_offset", 28),
        ("present_stats_pending_slot_offset", 32),
        ("mmap_header_size", 220),
        ("mmap_header_dwell_offset", 88),
        ("mmap_header_stream_format_offset", 132),
        ("mmap_header_words_per_row_plane_aligned_offset", 160),
        ("mmap_header_lane_count_offset", 168),
        ("mmap_header_slot_count_offset", 180),
        ("mmap_header_slot_stride_bytes_offset", 184),
        ("mmap_header_producer_head_offset", 188),
        ("mmap_header_consumer_tail_offset", 192),
        ("mmap_header_buffer_dma_addr_lo_offset", 196),
        ("mmap_header_slot_dma_addr_lo_offset", 204),
    ):
        require(tools_probe[key] == expected,
                f"tools UAPI {key} changed to {tools_probe[key]}")
    require(tools_probe["ioc_magic"] == ord("H"), "tools UAPI ioctl magic changed")
    require(tools_probe["ioc_config"] == 3227011136, "RP1H_CONFIG ioctl number changed")
    require(tools_probe["ioc_pack_frame"] == 2148550721,
            "RP1H_PACK_FRAME ioctl number changed")
    require(tools_probe["ioc_get_stats"] == 1075333186, "RP1H_GET_STATS ioctl number changed")
    require(tools_probe["ioc_queue_frame"] == 3223341123,
            "RP1H_QUEUE_FRAME ioctl number changed")
    require(tools_probe["ioc_wait_present"] == 3222816836,
            "RP1H_WAIT_PRESENT ioctl number changed")
    require(tools_probe["ioc_signal_vsync"] == 3222816837,
            "RP1H_SIGNAL_VSYNC ioctl number changed")
    require(tools_probe["ioc_get_present_stats"] == 1076119622,
            "RP1H_GET_PRESENT_STATS ioctl number changed")
    require(tools_probe["queue_f_nonblock"] == 1, "RP1H_QUEUE_F_NONBLOCK changed")
    require(tools_probe["queue_f_replace_pending"] == 2,
            "RP1H_QUEUE_F_REPLACE_PENDING changed")

    driver_gpio_expectations = {
        "RP1H_GPIO_R1": RP1H_GPIO_R1,
        "RP1H_GPIO_G1": RP1H_GPIO_G1,
        "RP1H_GPIO_B1": RP1H_GPIO_B1,
        "RP1H_GPIO_R2": RP1H_GPIO_R2,
        "RP1H_GPIO_G2": RP1H_GPIO_G2,
        "RP1H_GPIO_B2": RP1H_GPIO_B2,
        "RP1H_GPIO_CLK": RP1H_GPIO_CLK,
        "RP1H_GPIO_LAT": RP1H_GPIO_LAT,
        "RP1H_GPIO_OE": RP1H_GPIO_OE,
        "RP1H_GPIO_A": RP1H_GPIO_A,
        "RP1H_GPIO_B": RP1H_GPIO_B,
        "RP1H_GPIO_C": RP1H_GPIO_C,
        "RP1H_GPIO_D": RP1H_GPIO_D,
        "RP1H_GPIO_E": RP1H_GPIO_E,
    }
    for name, expected in driver_gpio_expectations.items():
        require(int(define_value(driver, name), 0) == expected, f"{name} drifted from driver")

    driver_geometry_expectations = {
        "RP1H_DEFAULT_COLS": RP1H_DEFAULT_COLS,
        "RP1H_DEFAULT_ROWS": RP1H_DEFAULT_ROWS,
        "RP1H_DEFAULT_PWM_BITS": RP1H_DEFAULT_PWM_BITS,
        "RP1H_MAX_COLS": RP1H_MAX_COLS,
        "RP1H_MAX_ROWS": RP1H_MAX_ROWS,
        "RP1H_MAX_PANELS": RP1H_MAX_PANELS,
    }
    for name, expected in driver_geometry_expectations.items():
        require(int(define_value(driver, name), 0) == expected, f"{name} drifted from driver")
    for needle, message in (
        ("queue.flags & RP1H_QUEUE_F_NONBLOCK", "rp1-hub75 lost nonblocking queue flag handling"),
        ("return -EBUSY;", "rp1-hub75 lost full-queue EBUSY handling"),
        ("if (!wait.timeout_ns)", "rp1-hub75 lost zero-timeout wait-present branch"),
        ("if (wait.timeout_ns < 0)", "rp1-hub75 lost negative-timeout wait-present branch"),
        ("return -EAGAIN;", "rp1-hub75 lost zero-timeout EAGAIN contract"),
        ("return -ETIMEDOUT;", "rp1-hub75 lost timed wait timeout contract"),
    ):
        require(needle in driver, message)


def check_packer_geometry(script_dir: Path) -> None:
    check_abi_and_driver_sync(script_dir)

    rio32 = validate_packer_geometry(
        cols=64,
        rows=64,
        pwm_bits=11,
        stream_format=RP1H_STREAM_RIO32,
        panels=1,
        flags=RP1H_F_E_LINE_PRESENT,
    )
    require(rio32["frame_bytes"] == 12288, "rio32 frame_bytes changed")
    require(rio32["lane_count"] == 1, "rio32 lane_count changed")
    require(rio32["chain_length"] == 1, "rio32 chain_length changed")
    require(rio32["addr_line_count"] == 5, "rio32 addr_line_count changed")
    require(rio32["words_per_row_plane"] == 130, "rio32 words_per_row_plane changed")
    require(rio32["bytes_per_row_plane"] == 520, "rio32 bytes_per_row_plane changed")
    require(rio32["words_per_row_plane_aligned"] == 192,
            "rio32 aligned words_per_row_plane changed")
    require(rio32["bytes_per_row_plane_aligned"] == 768,
            "rio32 aligned bytes_per_row_plane changed")
    require(rio32["words_per_frame"] == 45760, "rio32 words_per_frame changed")

    state32 = validate_packer_geometry(
        cols=64,
        rows=64,
        pwm_bits=11,
        stream_format=RP1H_STREAM_STATE32,
        panels=1,
        flags=RP1H_F_E_LINE_PRESENT,
    )
    require(state32["words_per_row_plane"] == 64, "state32 words_per_row_plane changed")
    require(state32["bytes_per_row_plane"] == 256, "state32 bytes_per_row_plane changed")
    require(state32["words_per_row_plane_aligned"] == 64,
            "state32 aligned words_per_row_plane changed")
    require(state32["bytes_per_row_plane_aligned"] == 256,
            "state32 aligned bytes_per_row_plane changed")
    require(state32["words_per_frame"] == 22528, "state32 words_per_frame changed")

    rgb6_packed = validate_packer_geometry(
        cols=64,
        rows=64,
        pwm_bits=11,
        stream_format=RP1H_STREAM_RGB6_PACKED,
        panels=4,
        flags=RP1H_F_E_LINE_PRESENT,
    )
    require(rgb6_packed["bits_per_pixel"] == 6, "rgb6 packed bits_per_pixel changed")
    require(rgb6_packed["words_per_row_plane"] == 48, "rgb6 packed words_per_row_plane changed")
    require(rgb6_packed["bytes_per_row_plane"] == 192, "rgb6 packed bytes_per_row_plane changed")
    require(rgb6_packed["words_per_row_plane_aligned"] == 64,
            "rgb6 packed aligned words_per_row_plane changed")
    require(rgb6_packed["bytes_per_row_plane_aligned"] == 256,
            "rgb6 packed aligned bytes_per_row_plane changed")
    require(rgb6_packed["words_per_frame"] == 16896, "rgb6 packed words_per_frame changed")

    rgb6_byte = validate_packer_geometry(
        cols=64,
        rows=64,
        pwm_bits=11,
        stream_format=RP1H_STREAM_RGB6_BYTE,
        panels=4,
        flags=RP1H_F_E_LINE_PRESENT,
    )
    require(rgb6_byte["bits_per_pixel"] == 8, "rgb6 byte bits_per_pixel changed")
    require(rgb6_byte["frame_bytes"] == 49152, "rgb6 byte frame_bytes changed")
    require(rgb6_byte["words_per_row_plane"] == 64, "rgb6 byte words_per_row_plane changed")
    require(rgb6_byte["bytes_per_row_plane"] == 256, "rgb6 byte bytes_per_row_plane changed")
    require(rgb6_byte["words_per_row_plane_aligned"] == 64,
            "rgb6 byte aligned words_per_row_plane changed")
    require(rgb6_byte["bytes_per_row_plane_aligned"] == 256,
            "rgb6 byte aligned bytes_per_row_plane changed")
    require(rgb6_byte["words_per_frame"] == 22528, "rgb6 byte words_per_frame changed")
    require(rgb6_byte["mmap_size"] == 94208, "rgb6 byte mmap_size changed")
    require(rgb6_byte["lane_count"] == 4, "rgb6 byte lane_count changed")
    require(rgb6_byte["chain_length"] == 1, "rgb6 byte chain_length changed")

    queued_state32 = validate_packer_geometry(
        cols=64,
        rows=64,
        pwm_bits=11,
        stream_format=RP1H_STREAM_STATE32,
        panels=1,
        flags=RP1H_F_E_LINE_PRESENT,
        slot_count=2,
    )
    require(queued_state32["slot_count"] == 2, "queued state32 slot_count changed")
    require(queued_state32["slot_stride_bytes"] == page_align(state32["words_per_frame"] * 4),
            "queued state32 slot stride changed")
    require(queued_state32["mmap_size"] == page_align(page_align(196) + 2 * queued_state32["slot_stride_bytes"]),
            "queued state32 mmap_size changed")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=11,
            stream_format=RP1H_STREAM_STATE32,
            panels=4,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("RGB6-only" in str(exc), "missing multi-panel validation message")
    else:
        raise AssertionError("state32 unexpectedly accepted multi-panel mode")

    try:
        validate_packer_geometry(
            cols=64,
            rows=32,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("64-row" in str(exc), "missing E-line validation message")
    else:
        raise AssertionError("32-row panel unexpectedly accepted E-line")

    try:
        validate_packer_geometry(
            cols=96,
            rows=64,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("power of two" in str(exc), "missing cols validation message")
    else:
        raise AssertionError("non-power-of-two cols unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=48,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=0,
        )
    except ValueError as exc:
        require("16 to 64" in str(exc), "missing rows validation message")
    else:
        raise AssertionError("non-power-of-two rows unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=8,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=0,
        )
    except ValueError as exc:
        require("16 to 64" in str(exc), "missing small-row validation message")
    else:
        raise AssertionError("too-small rows unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=12,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("pwm_bits" in str(exc), "missing pwm_bits validation message")
    else:
        raise AssertionError("out-of-range pwm_bits unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RGB6_PACKED,
            panels=5,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("panel_count" in str(exc), "missing panel_count validation message")
    else:
        raise AssertionError("out-of-range panel_count unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RGB6_PACKED,
            panels=4,
            lane_count=2,
            chain_length=2,
            flags=RP1H_F_E_LINE_PRESENT,
        )
    except ValueError as exc:
        require("chain_length" in str(exc), "missing chain_length validation message")
    else:
        raise AssertionError("unsupported chain_length unexpectedly accepted")

    for invalid_slot_count in (1, 3, 4):
        try:
            validate_packer_geometry(
                cols=64,
                rows=64,
                pwm_bits=11,
                stream_format=RP1H_STREAM_STATE32,
                panels=1,
                flags=RP1H_F_E_LINE_PRESENT,
                slot_count=invalid_slot_count,
            )
        except ValueError as exc:
            require("double-buffered value 2" in str(exc),
                    f"missing slot_count validation message for {invalid_slot_count}")
        else:
            raise AssertionError(f"invalid slot_count {invalid_slot_count} unexpectedly accepted")


def check_content_shaping_metrics() -> None:
    phase = content_transition_metrics("phase")
    redstagger = content_transition_metrics("phase-redstagger")
    graycode = content_transition_metrics("phase-graycode")
    redguard = content_transition_metrics("phase-graycode-redguard")
    pairguard = content_transition_metrics("phase-graycode-pairguard")

    require(phase["avg_flips"] > redstagger["avg_flips"],
            "phase-redstagger should reduce average bit flips")
    require(redstagger["avg_flips"] > graycode["avg_flips"],
            "phase-graycode should beat phase-redstagger on average bit flips")
    require(abs(graycode["avg_flips"] - redguard["avg_flips"]) < 0.001,
            "phase-graycode-redguard should keep graycode-level average bit flips")
    require(phase["pair_events"]["R"] > redstagger["pair_events"]["R"],
            "phase-redstagger should reduce simultaneous red-pair flips")
    require(redstagger["pair_events"]["R"] > graycode["pair_events"]["R"],
            "phase-graycode should reduce simultaneous red-pair flips further")
    require(graycode["pair_events"]["R"] > redguard["pair_events"]["R"],
            "phase-graycode-redguard should shift more pair events off red")
    require(pairguard["avg_flips"] < graycode["avg_flips"],
            "phase-graycode-pairguard should reduce average bit flips")
    require(pairguard["pair_events"]["R"] == 0,
            "phase-graycode-pairguard should eliminate red pair events")
    require(pairguard["pair_events"]["G"] == 0,
            "phase-graycode-pairguard should eliminate green pair events")
    require(pairguard["pair_events"]["B"] == 0,
            "phase-graycode-pairguard should eliminate blue pair events")
    require(graycode["pair_events"]["B"] == phase["pair_events"]["B"],
            "phase-graycode unexpectedly changed blue-pair events")
    require(redguard["pair_events"]["B"] == phase["pair_events"]["B"],
            "phase-graycode-redguard unexpectedly changed blue-pair events")

    rows32 = validate_packer_geometry(
        cols=64,
            rows=32,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=0,
        )
    require(rows32["row_pairs"] == 16, "32-row geometry changed")

    defaults = validate_packer_geometry(
        cols=0,
        rows=0,
        pwm_bits=0,
        stream_format=RP1H_STREAM_RIO32,
        panels=0,
        flags=0,
    )
    require(defaults["frame_bytes"] == 64 * 64 * 3, "default geometry changed")
    require(defaults["words_per_row_plane"] == 130, "default rio32 stride changed")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=11,
            stream_format=RP1H_STREAM_RIO32,
            panels=1,
            flags=2,
        )
    except ValueError as exc:
        require("unknown flags" in str(exc), "missing flags validation message")
    else:
        raise AssertionError("unknown flags unexpectedly accepted")

    try:
        validate_packer_geometry(
            cols=64,
            rows=64,
            pwm_bits=11,
            stream_format=99,
            panels=1,
            flags=0,
        )
    except ValueError as exc:
        require("unknown stream format" in str(exc), "missing stream validation message")
    else:
        raise AssertionError("unknown stream format unexpectedly accepted")

    require(addr_mask(0) == 0, "row 0 address mask changed")
    require(addr_mask(16) == pin(RP1H_GPIO_E), "row 16 no longer maps to E")
    require(
        addr_mask(31) == (
            pin(RP1H_GPIO_A)
            | pin(RP1H_GPIO_B)
            | pin(RP1H_GPIO_C)
            | pin(RP1H_GPIO_D)
            | pin(RP1H_GPIO_E)
        ),
        "row 31 no longer maps to A-E",
    )

    require(
        rgb6_bits(
            pwm_bits=11,
            top=(0x80, 0x80, 0x80),
            bottom=(0x80, 0x80, 0x80),
            plane=10,
        ) == 0x3F,
        "high-plane RGB6 expansion changed",
    )
    require(
        rgb6_bits(
            pwm_bits=11,
            top=(0x80, 0x80, 0x80),
            bottom=(0x80, 0x80, 0x80),
            plane=9,
        ) == 0x00,
        "high-plane RGB6 masking changed",
    )

    require(
        pack_rgb6_packed_row(
            cols=4,
            panels=2,
            pwm_bits=1,
            top_pixels=[
                [(0xFF, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
                [(0xFF, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
            ],
            bottom_pixels=[
                [(0x00, 0xFF, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
                [(0x00, 0x00, 0xFF), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
            ],
            plane=0,
        ) == [0x851, 0x0],
        "rgb6 packed word-spanning changed",
    )

    require(
        pack_rgb6_byte_row(
            cols=2,
            panels=2,
            pwm_bits=1,
            top_pixels=[
                [(0xFF, 0x00, 0x00), (0x00, 0x00, 0x00)],
                [(0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
            ],
            bottom_pixels=[
                [(0x00, 0x00, 0x00), (0x00, 0x00, 0x00)],
                [(0x00, 0x00, 0xFF), (0x00, 0x00, 0x00)],
            ],
            plane=0,
        ) == [0x01, 0x20, 0x00, 0x00],
        "rgb6 byte panel interleave changed",
    )
    require(
        pack_rgb6_byte_row(
            cols=2,
            panels=1,
            pwm_bits=1,
            top_pixels=[[(0xFF, 0x00, 0x00), (0x00, 0x00, 0x00)]],
            bottom_pixels=[[(0x00, 0x00, 0xFF), (0x00, 0x00, 0x00)]],
            plane=0,
        ) == [0x21, 0x00, 0x00, 0x00],
            "rgb6 byte tail padding changed",
    )


def check_queue_state_machine() -> None:
    frame_bytes = 64 * 64 * 3
    state = {
        "slot_count": 2,
        "displayed_slot": 0,
        "pending_slot": -1,
        "pending_seq": 0,
        "queued_seq": 0,
        "presented_seq": 0,
        "frames_packed": 0,
        "frames_queued": 0,
        "frames_presented": 0,
        "frames_dropped": 0,
        "vsync_count": 0,
        "bytes_packed": 0,
    }

    slot, replaced_pending = choose_queue_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
        flags=0,
    )
    require(slot == 1, "queue slot selection stopped preferring the free slot")
    require(not replaced_pending, "queue slot selection unexpectedly replaced pending")

    seq, queued_slot = queue_frame_state(state, flags=0, frame_bytes=frame_bytes)
    require(seq == 1, "first queued frame sequence changed")
    require(queued_slot == 1, "first queued frame slot changed")
    require(state["pending_slot"] == 1, "first queued frame pending slot changed")
    require(state["frames_packed"] == 1, "first queued frame pack count changed")
    require(state["frames_queued"] == 1, "first queued frame queue count changed")
    require(state["bytes_packed"] == frame_bytes, "first queued frame bytes packed changed")
    require(queue_header_snapshot(state) == {
        "frame_seq": 1,
        "producer_head": 1,
        "consumer_tail": 0,
    }, "queue header publication state changed after first queue")

    slot, replaced_pending = choose_queue_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
        flags=0,
    )
    require(slot == -1, "queue slot selection unexpectedly found a free slot")
    require(not replaced_pending, "queue slot selection replaced pending without the flag")
    action, detail = queue_attempt_state(state, flags=0)
    require(action == "wait", "full queued mode stopped advertising a blocking wait path")
    require(detail == 0, "blocking queue sentinel changed")
    action, detail = queue_attempt_state(state, flags=RP1H_QUEUE_F_NONBLOCK)
    require(action == "error", "nonblocking full queue stopped returning an error path")
    require(detail == EBUSY, "nonblocking full queue error changed")

    slot, replaced_pending = choose_queue_slot(
        slot_count=state["slot_count"],
        displayed_slot=state["displayed_slot"],
        pending_slot=state["pending_slot"],
        flags=RP1H_QUEUE_F_REPLACE_PENDING,
    )
    require(slot == 1, "replace-pending queue slot changed")
    require(replaced_pending, "replace-pending queue path stopped reporting replacement")

    seq, queued_slot = queue_frame_state(
        state,
        flags=RP1H_QUEUE_F_REPLACE_PENDING,
        frame_bytes=frame_bytes,
    )
    require(seq == 2, "replace-pending queued frame sequence changed")
    require(queued_slot == 1, "replace-pending queued frame slot changed")
    require(state["frames_dropped"] == 1, "replace-pending drop count changed")
    require(state["frames_packed"] == 2, "replace-pending pack count changed")
    require(state["frames_queued"] == 2, "replace-pending queue count changed")
    require(state["bytes_packed"] == frame_bytes * 2, "replace-pending bytes packed changed")
    require(queue_header_snapshot(state) == {
        "frame_seq": 2,
        "producer_head": 2,
        "consumer_tail": 0,
    }, "queue header publication state changed after replacement")

    presented_seq, displayed_slot = signal_vsync_state(state)
    require(presented_seq == 2, "vsync presented sequence changed")
    require(displayed_slot == 1, "vsync displayed slot changed")
    require(state["displayed_slot"] == 1, "vsync did not promote the pending slot")
    require(state["pending_slot"] == -1, "vsync did not clear the pending slot")
    require(state["pending_seq"] == 0, "vsync did not clear the pending sequence")
    require(state["frames_presented"] == 1, "vsync present count changed")
    require(state["vsync_count"] == 1, "vsync count changed")
    require(queue_header_snapshot(state) == {
        "frame_seq": 2,
        "producer_head": 2,
        "consumer_tail": 2,
    }, "queue header publication state changed after vsync")

    state.update({
        "displayed_slot": -1,
        "pending_slot": -1,
        "pending_seq": 0,
        "presented_seq": 7,
        "frames_presented": 3,
    })
    presented_seq, displayed_slot = signal_vsync_state(state)
    require(presented_seq == 7, "vsync without pending changed presented sequence")
    require(displayed_slot == U32_MAX, "vsync without pending changed displayed slot sentinel")
    require(state["frames_presented"] == 3, "vsync without pending changed present count")
    require(state["vsync_count"] == 2, "vsync without pending count changed")


def check_wait_present_and_poll_semantics() -> None:
    state = {
        "buf_configured": True,
        "slot_count": 2,
        "displayed_slot": 0,
        "pending_slot": -1,
        "presented_seq": 0,
    }

    require(
        poll_mask_state(state) == (EPOLLOUT | EPOLLWRNORM),
        "poll mask for writable queued mode changed",
    )

    presented_seq, ret = wait_present_state(state, seq=0, timeout_ns=0)
    require(ret == EAGAIN, "wait-present zero-timeout retry contract changed")
    require(presented_seq == 0, "wait-present zero-timeout presented_seq changed")

    state["presented_seq"] = 7
    require(
        poll_mask_state(state) == (EPOLLOUT | EPOLLWRNORM | EPOLLIN | EPOLLRDNORM),
        "poll mask for readable+writable queued mode changed",
    )

    presented_seq, ret = wait_present_state(state, seq=0, timeout_ns=0)
    require(ret == EAGAIN, "wait-present default next-seq timeout contract changed")
    require(presented_seq == 7, "wait-present default next-seq presented_seq changed")

    presented_seq, ret = wait_present_state(state, seq=7, timeout_ns=0)
    require(ret == 0, "wait-present immediate completion contract changed")
    require(presented_seq == 7, "wait-present immediate completion presented_seq changed")

    presented_seq, ret = wait_present_state(state, seq=8, timeout_ns=-1)
    require(ret == 1, "wait-present negative-timeout blocking contract changed")
    require(presented_seq == 7, "wait-present negative-timeout presented_seq changed before wake")

    state["pending_slot"] = 1
    require(
        poll_mask_state(state) == (EPOLLIN | EPOLLRDNORM),
        "poll mask for full queue changed",
    )

    presented_seq, ret = wait_present_state(state, seq=8, timeout_ns=1)
    require(ret == ETIMEDOUT, "wait-present timed wait timeout contract changed")
    require(presented_seq == 7, "wait-present timed wait presented_seq changed")

    state["buf_configured"] = False
    require(poll_mask_state(state) == 0, "poll mask without configured buffer changed")
    presented_seq, ret = wait_present_state(state, seq=8, timeout_ns=1)
    require(ret == EINVAL, "wait-present unconfigured-buffer contract changed")
    require(presented_seq == -1, "wait-present unconfigured-buffer sentinel changed")

    state["buf_configured"] = True
    state["slot_count"] = 0
    require(poll_mask_state(state) == 0, "poll mask without queue slots changed")
    presented_seq, ret = wait_present_state(state, seq=8, timeout_ns=1)
    require(ret == EINVAL, "wait-present non-queued contract changed")
    require(presented_seq == -1, "wait-present non-queued sentinel changed")


def check_pio_uapi_sync(script_dir: Path) -> None:
    root = script_dir.parents[4]
    header = (root / "include" / "uapi" / "misc" / "rp1_pio_if.h").read_text()
    tools_header = (root / "tools" / "include" / "uapi" / "misc" / "rp1_pio_if.h").read_text()
    tools_probe = probe_tools_pio_uapi_abi(root)

    for name in (
        "RP1_PIO_INSTRUCTION_COUNT",
        "RP1_PIO_SM_COUNT",
        "RP1_PIO_GPIO_COUNT",
        "RP1_GPIO_FUNC_PIO",
        "RP1_PIO_ORIGIN_ANY",
        "RP1_PIO_DIR_TO_SM",
        "RP1_PIO_DIR_FROM_SM",
        "RP1_PIO_DIR_COUNT",
        "PIO_IOC_MAGIC",
        "PIO_IOC_SM_CONFIG_XFER",
        "PIO_IOC_SM_XFER_DATA",
        "PIO_IOC_SM_XFER_DATA32",
        "PIO_IOC_SM_CONFIG_XFER32",
        "PIO_IOC_READ_HW",
        "PIO_IOC_WRITE_HW",
        "PIO_IOC_CAN_ADD_PROGRAM",
        "PIO_IOC_ADD_PROGRAM",
        "PIO_IOC_REMOVE_PROGRAM",
        "PIO_IOC_CLEAR_INSTR_MEM",
        "PIO_IOC_SM_CLAIM",
        "PIO_IOC_SM_UNCLAIM",
        "PIO_IOC_SM_IS_CLAIMED",
        "PIO_IOC_SM_INIT",
        "PIO_IOC_SM_SET_CONFIG",
        "PIO_IOC_SM_EXEC",
        "PIO_IOC_SM_CLEAR_FIFOS",
        "PIO_IOC_SM_SET_CLKDIV",
        "PIO_IOC_SM_SET_PINS",
        "PIO_IOC_SM_SET_PINDIRS",
        "PIO_IOC_SM_SET_ENABLED",
        "PIO_IOC_SM_RESTART",
        "PIO_IOC_SM_CLKDIV_RESTART",
        "PIO_IOC_SM_ENABLE_SYNC",
        "PIO_IOC_SM_PUT",
        "PIO_IOC_SM_GET",
        "PIO_IOC_SM_FIFO_STATE",
        "PIO_IOC_SM_DRAIN_TX",
        "PIO_IOC_GPIO_INIT",
        "PIO_IOC_GPIO_SET_FUNCTION",
        "PIO_IOC_GPIO_SET_PULLS",
        "PIO_IOC_GPIO_SET_OUTOVER",
        "PIO_IOC_GPIO_SET_INOVER",
        "PIO_IOC_GPIO_SET_OEOVER",
        "PIO_IOC_GPIO_SET_INPUT_ENABLED",
        "PIO_IOC_GPIO_SET_DRIVE_STRENGTH",
    ):
        require(define_line(tools_header, name) == define_line(header, name),
                f"tools PIO UAPI macro {name} drifted from kernel UAPI header")

    require(
        extract_typedef_struct_body(tools_header, "rp1_pio_sm_config") ==
        extract_typedef_struct_body(header, "rp1_pio_sm_config"),
        "tools PIO UAPI typedef rp1_pio_sm_config drifted from kernel UAPI header",
    )

    for name in (
        "rp1_pio_add_program_args",
        "rp1_pio_remove_program_args",
        "rp1_pio_sm_claim_args",
        "rp1_pio_sm_init_args",
        "rp1_pio_sm_set_config_args",
        "rp1_pio_sm_exec_args",
        "rp1_pio_sm_clear_fifos_args",
        "rp1_pio_sm_set_clkdiv_args",
        "rp1_pio_sm_set_pins_args",
        "rp1_pio_sm_set_pindirs_args",
        "rp1_pio_sm_set_enabled_args",
        "rp1_pio_sm_restart_args",
        "rp1_pio_sm_clkdiv_restart_args",
        "rp1_pio_sm_enable_sync_args",
        "rp1_pio_sm_put_args",
        "rp1_pio_sm_get_args",
        "rp1_pio_sm_set_dmactrl_args",
        "rp1_pio_sm_fifo_state_args",
        "rp1_gpio_init_args",
        "rp1_gpio_set_function_args",
        "rp1_gpio_set_pulls_args",
        "rp1_gpio_set_args",
        "rp1_pio_sm_config_xfer_args",
        "rp1_pio_sm_config_xfer32_args",
        "rp1_pio_sm_xfer_data_args",
        "rp1_pio_sm_xfer_data32_args",
        "rp1_access_hw_args",
    ):
        require(extract_struct_body(tools_header, name) == extract_struct_body(header, name),
                f"tools PIO UAPI struct {name} drifted from kernel UAPI header")

    require(tools_probe["sm_get_size"] == 8, "tools PIO UAPI sm_get size changed")
    require(tools_probe["sm_get_data_offset"] == 4, "tools PIO UAPI sm_get data offset changed")
    require(tools_probe["fifo_state_size"] == 8, "tools PIO UAPI fifo_state size changed")
    require(tools_probe["fifo_state_level_offset"] == 4,
            "tools PIO UAPI fifo_state level offset changed")


def check_device_node_docs(script_dir: Path) -> None:
    pack_source = (script_dir / "rp1_hub75_pack.c").read_text()
    require('#define DEFAULT_DEV\t"/dev/" RP1H_DEVICE_NAME' in pack_source,
            "hub75_pack source default device macro changed")
    require(re.search(r'default: /dev/"\s*RP1H_DEVICE_NAME', pack_source) is not None,
            "hub75_pack help default device text changed")
    require("--queue" in pack_source,
            "hub75_pack source lost queued-mode help text")

    doc_path = script_dir.parents[4] / "Documentation" / "misc-devices" / "rp1-hub75.rst"
    doc_text = doc_path.read_text()
    require(DEFAULT_DEVICE in doc_text,
            "rp1-hub75 documentation lost the default device path")


def check_branch_wiring(script_dir: Path) -> None:
    root = script_dir.parents[4]
    kconfig = (root / "drivers" / "misc" / "Kconfig").read_text()
    misc_makefile = (root / "drivers" / "misc" / "Makefile").read_text()
    docs_index = (root / "Documentation" / "misc-devices" / "index.rst").read_text()
    selftests_makefile = (root / "tools" / "testing" / "selftests" / "Makefile").read_text()
    selftest_makefile = (script_dir / "Makefile").read_text()
    doc_text = (root / "Documentation" / "misc-devices" / "rp1-hub75.rst").read_text()

    require(
        re.search(
            r"config RP1_HUB75\s+"
            r'tristate "Raspberry Pi RP1 HUB75 frame packer"\s+'
            r"depends on MMU",
            kconfig,
            re.S,
        ) is not None,
        "RP1_HUB75 Kconfig entry drifted",
    )
    require(
        "opt-in transport helper for an RP1-side GPIO worker; it does not\n"
        "\t\treplace existing routes or drive GPIO by itself" in kconfig,
        "RP1_HUB75 Kconfig help lost transport-only wording",
    )
    require(
        "obj-$(CONFIG_RP1_HUB75)\t\t+= rp1-hub75.o" in misc_makefile,
        "drivers/misc Makefile lost RP1_HUB75 object wiring",
    )
    require(
        re.search(r"^\s+rp1-hub75$", docs_index, re.M) is not None,
        "misc-devices index lost rp1-hub75 toctree entry",
    )
    require(
        "TARGETS += drivers/rp1-pio" in selftests_makefile,
        "top-level kselftest Makefile lost drivers/rp1-pio target",
    )
    require(
        "rp1_hub75_tool_selftest.py" in selftest_makefile,
        "rp1-pio selftest Makefile lost rp1_hub75_tool_selftest.py",
    )
    require(
        "rp1_hub75_uapi_layout" in selftest_makefile,
        "rp1-pio selftest Makefile lost rp1_hub75_uapi_layout build target",
    )
    for needle, message in (
        ("RP1H_QUEUE_FRAME", "rp1-hub75 documentation lost queue ioctl coverage"),
        ("RP1H_WAIT_PRESENT", "rp1-hub75 documentation lost wait ioctl coverage"),
        ("RP1H_SIGNAL_VSYNC", "rp1-hub75 documentation lost vsync ioctl coverage"),
        ("slot_count = 2", "rp1-hub75 documentation lost double-buffered queue contract"),
        ("producer_head", "rp1-hub75 documentation lost producer_head publication contract"),
        ("consumer_tail", "rp1-hub75 documentation lost consumer_tail publication contract"),
        ("release ordering", "rp1-hub75 documentation lost release-ordering guidance"),
        ("acquire ordering", "rp1-hub75 documentation lost acquire-ordering guidance"),
        ("poll`` reports writable", "rp1-hub75 documentation lost poll semantics"),
        (DEFAULT_DEVICE, "rp1-hub75 documentation lost device node reference"),
    ):
        require(needle in doc_text, message)


def check_driver_kunit_coverage(script_dir: Path) -> None:
    driver = (script_dir.parents[4] / "drivers" / "misc" / "rp1-hub75.c").read_text()

    require('#if IS_ENABLED(CONFIG_KUNIT)' in driver,
            "rp1-hub75 driver lost CONFIG_KUNIT coverage block")
    require('#include <kunit/test.h>' in driver,
            "rp1-hub75 driver lost KUnit header include")
    require('.name = "rp1_hub75"' in driver,
            "rp1-hub75 KUnit suite name changed")
    require('kunit_test_suite(rp1h_kunit_suite);' in driver,
            "rp1-hub75 KUnit suite registration changed")

    for test_name, message in (
        ("rp1h_kunit_validate_queue_slots",
         "rp1-hub75 KUnit suite lost queue-slot validation coverage"),
        ("rp1h_kunit_write_header_exports_queue_progress",
         "rp1-hub75 KUnit suite lost queue header publication coverage"),
        ("rp1h_kunit_signal_vsync_promotes_pending_frame",
         "rp1-hub75 KUnit suite lost vsync promotion coverage"),
        ("rp1h_kunit_pack_rio32_toggles_clk_and_lat",
         "rp1-hub75 KUnit suite lost rio32 packing coverage"),
        ("rp1h_kunit_pack_state32_is_data_only",
         "rp1-hub75 KUnit suite lost state32 packing coverage"),
        ("rp1h_kunit_pack_rgb6_packed_spans_words",
         "rp1-hub75 KUnit suite lost rgb6 packed coverage"),
        ("rp1h_kunit_pack_rgb6_byte_interleaves_panels_per_column",
         "rp1-hub75 KUnit suite lost rgb6 byte interleave coverage"),
        ("rp1h_kunit_pack_rgb6_byte_zero_pads_tail",
         "rp1-hub75 KUnit suite lost rgb6 byte tail padding coverage"),
    ):
        require(f"KUNIT_CASE({test_name})" in driver, message)

    for needle, message in (
        ("KUNIT_EXPECT_EQ(test, 11U, hdr->producer_head);",
         "rp1-hub75 KUnit queue header coverage lost producer_head assertion"),
        ("KUNIT_EXPECT_EQ(test, 10U, hdr->consumer_tail);",
         "rp1-hub75 KUnit queue header coverage lost consumer_tail assertion"),
        ("KUNIT_EXPECT_EQ(test, 1U, vsync.displayed_slot);",
         "rp1-hub75 KUnit vsync coverage lost displayed-slot assertion"),
        ("KUNIT_EXPECT_EQ(test, U32_MAX, vsync.displayed_slot);",
         "rp1-hub75 KUnit idle-vsync coverage lost displayed-slot sentinel assertion"),
    ):
        require(needle in driver, message)


def check_pio_dma_timeout_diagnostics(script_dir: Path) -> None:
    driver = (script_dir.parents[4] / "drivers" / "misc" / "rp1-pio.c").read_text()

    require(
        'module_param_named(dma_wait_timeout_ms, rp1_pio_dma_wait_timeout_ms, uint, 0644);' in driver,
        "rp1-pio lost dma_wait_timeout_ms module parameter",
    )
    require(
        '"Timeout in milliseconds while waiting for DMA bounce or completion events"' in driver,
        "rp1-pio lost dma_wait_timeout_ms parameter documentation",
    )

    for needle, message in (
        ("rp1_pio_log_dma_state", "rp1-pio lost DMA timeout/error state logger"),
        ("rp1_pio_log_dma_submit", "rp1-pio lost DMA submit logger"),
        ("DMA bounce timed out", "rp1-pio lost bounce-timeout diagnostic"),
        ("DMA wait timed out", "rp1-pio lost completion-timeout diagnostic"),
        ("dmaengine_submit failed", "rp1-pio lost submit-failure diagnostic"),
        ("msecs_to_jiffies(rp1_pio_dma_wait_timeout_ms)",
         "rp1-pio stopped using the tunable DMA timeout"),
    ):
        require(needle in driver, message)

    require(
        "rp1_pio_tx_mmio_blind" not in driver,
        "rp1-pio blind MMIO TX path unexpectedly returned",
    )
    require(
        "rp1_pio_sm_tx_user_mmio" not in driver,
        "rp1-pio MMIO TX helper unexpectedly returned",
    )


def check_tuning_helper_profiles(script_dir: Path) -> None:
    doc_path = script_dir / "HUB75_TUNING.md"
    doc_text = doc_path.read_text()
    measure_suite = script_dir / "rp1_hub75_measure_suite.py"
    si_matrix = script_dir / "rp1_hub75_si_matrix.py"
    measure_suite_text = measure_suite.read_text()

    measure_help = run([sys.executable, str(measure_suite), "--help"]).stdout
    matrix_help = run([sys.executable, str(si_matrix), "--help"]).stdout

    for needle, message in (
        ("--profile direct-pi-promotion", "tuning doc lost direct-pi promotion suite example"),
        ("--profile promotion", "tuning doc lost promotion SI matrix example"),
        ("--seed-profile state32-graycode-vs-black", "tuning doc lost content-seed sweep example"),
        ("--pad-profile-seq promotion-ladder", "tuning doc lost promotion-ladder alias example"),
        ("--pad-profile-seq d-victim-electrical,frontier-dclk-hybrid", "tuning doc lost ordered pad-profile ladder example"),
        ("--pad-profile b-victim-electrical", "tuning doc lost B-victim sweep example"),
        ("--pad-profile d-victim-electrical", "tuning doc lost D-victim sweep example"),
        ("--pad-profile bd-victim-electrical", "tuning doc lost B/D-victim sweep example"),
        ("--pad-profile frontier-dclk-hybrid", "tuning doc lost D/CLK hybrid sweep example"),
        ("--pad-profile frontier-asymmetric", "tuning doc lost asymmetric CLK sweep example"),
        ("--pad-profile frontier-bclk-hybrid", "tuning doc lost B/CLK hybrid sweep example"),
        ("--pad-profile frontier-bdclk-hybrid", "tuning doc lost B/D/CLK hybrid sweep example"),
        ("--profile blankwindow-frontier", "tuning doc lost blankwindow frontier follow-up"),
        ("--profile ctrlrgb-frontier", "tuning doc lost ctrlrgb frontier follow-up"),
        ("--profile ctrlrgb-dclk-frontier", "tuning doc lost combined ctrlrgb/DCLK frontier example"),
        ("--profile ctrlrgb-bdclk-frontier", "tuning doc lost combined ctrlrgb/B/D/CLK frontier example"),
    ):
        require(needle in doc_text, message)

    next_bench_section = doc_text.partition("## Next Bench Order")[2]
    require(next_bench_section, "tuning doc lost Next Bench Order section")
    for needle, message in (
        ("frontier-asymmetric", "Next Bench Order lost asymmetric CLK sweep"),
        ("frontier-dclk-hybrid", "Next Bench Order lost D/CLK hybrid sweep"),
        ("frontier-bclk-hybrid", "Next Bench Order lost B/CLK hybrid sweep"),
        ("frontier-bdclk-hybrid", "Next Bench Order lost B/D/CLK hybrid sweep"),
        ("ctrlrgb-dclk-frontier", "Next Bench Order lost combined ctrlrgb/DCLK follow-up"),
        ("ctrlrgb-bdclk-frontier", "Next Bench Order lost combined ctrlrgb/B/D/CLK follow-up"),
    ):
        require(needle in next_bench_section, message)

    for needle, message in (
        ("direct-pi-promotion", "measure_suite help lost direct-pi-promotion profile"),
        ("rowhold-frontier", "measure_suite help lost rowhold frontier profile"),
        ("blankhold-frontier", "measure_suite help lost blankhold frontier profile"),
        ("blankwindow-frontier", "measure_suite help lost blankwindow frontier profile"),
        ("ctrlrgb-frontier", "measure_suite help lost ctrlrgb frontier profile"),
    ):
        require(needle in measure_help, message)

    for needle, message in (
        ("promotion", "si_matrix help lost promotion profile"),
        ("rowhold-frontier", "si_matrix help lost rowhold frontier profile"),
        ("blankhold-frontier", "si_matrix help lost blankhold frontier profile"),
        ("blankwindow-frontier", "si_matrix help lost blankwindow frontier profile"),
        ("ctrlrgb-frontier", "si_matrix help lost ctrlrgb frontier profile"),
        ("ctrlrgb-dclk-frontier", "si_matrix help lost combined ctrlrgb/DCLK frontier profile"),
        ("ctrlrgb-bdclk-frontier", "si_matrix help lost combined ctrlrgb/B/D/CLK frontier profile"),
        ("--pad-profile-seq", "si_matrix help lost ordered pad-profile sequence option"),
        ("promotion-ladder", "si_matrix help lost promotion-ladder pad profile sequence alias"),
        ("frontier-electrical", "si_matrix help lost frontier-electrical pad profile"),
        ("b-victim-electrical", "si_matrix help lost B-victim pad profile"),
        ("d-victim-electrical", "si_matrix help lost D-victim pad profile"),
        ("bd-victim-electrical", "si_matrix help lost B/D-victim pad profile"),
        ("frontier-dclk-hybrid", "si_matrix help lost D/CLK hybrid pad profile"),
        ("frontier-asymmetric", "si_matrix help lost asymmetric CLK pad profile"),
        ("frontier-bclk-hybrid", "si_matrix help lost B/CLK hybrid pad profile"),
        ("frontier-bdclk-hybrid", "si_matrix help lost B/D/CLK hybrid pad profile"),
        ("--seed-profile", "si_matrix help lost seed-profile option"),
        ("pattern-vs-black", "si_matrix help lost pattern-vs-black seed profile"),
        ("state32-content-ladder", "si_matrix help lost state32 content ladder seed profile"),
        ("state32-graycode-vs-black", "si_matrix help lost graycode-vs-black seed profile"),
    ):
        require(needle in matrix_help, message)

    direct_pi_match = re.search(
        r"DIRECT_PI_PROMOTION_CANDIDATES\s*=\s*\[(?P<body>.*?)\n\]",
        measure_suite_text,
        re.S,
    )
    require(direct_pi_match is not None,
            "measure_suite lost DIRECT_PI_PROMOTION_CANDIDATES list")
    direct_pi_entries = re.findall(r'"([^"]+)"', direct_pi_match.group("body"))
    require(
        direct_pi_entries == [
            "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
            "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
            "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
        ],
        "direct-pi promotion suite drifted from the active receiver-first ladder",
    )


def check_recommend_tool(script_dir: Path, root: Path) -> None:
    recommend_script = script_dir / "rp1_hub75_recommend.py"

    suite = root / "recommend-suite"
    if suite.exists():
        shutil.rmtree(suite)
    suite.mkdir()

    clean = suite / "01-clean"
    noisy = suite / "02-noisy"
    shutil.copytree(root / "good", clean)
    shutil.copytree(root / "good", noisy)

    clean_remote = (clean / "remote.txt").read_text().replace(
        "aggregate_fps=1202.000", "aggregate_fps=1200.000"
    ).replace(
        "per_panel_fps=300.500", "per_panel_fps=300.000"
    )
    (clean / "remote.txt").write_text(clean_remote)

    noisy_remote = (noisy / "remote.txt").read_text().replace(
        "aggregate_fps=1202.000", "aggregate_fps=1212.000"
    ).replace(
        "per_panel_fps=300.500", "per_panel_fps=303.000"
    )
    (noisy / "remote.txt").write_text(noisy_remote)
    noisy_stats = re.sub(
        r"clocks_between_lat_non_nominal=expected:64 count:0 total:(\d+)",
        r"clocks_between_lat_non_nominal=expected:64 count:3 total:\1",
        (noisy / "stats.txt").read_text(),
        count=1,
    )
    (noisy / "stats.txt").write_text(noisy_stats)

    recommendation = run([sys.executable, str(recommend_script), str(suite)]).stdout
    require(
        "recommendation_promote=clean" in recommendation,
        "recommend tool promoted a candidate with non-nominal row clocks",
    )
    require(
        "clocks_non_nominal=0" in recommendation,
        "recommend tool output lost non-nominal clock count",
    )


def check_control_stream_reports(good: Path, bad_clock: Path, bad_addr: Path,
                                 pre_first_clk: Path) -> None:
    good_report = load_report(good / "control-stream.txt")
    require(good_report.get("control_check") == "PASS", "good control-stream verdict changed")
    require(good_report.get("rows_bad_clock_count") == "0",
            "good control-stream row clock count changed")
    require(good_report.get("bad_addr_sequence_mod16") == "0",
            "good control-stream LAT address sequence changed")
    require(good_report.get("bad_first_clk_addr_sequence_mod16") == "0",
            "good control-stream first-CLK address sequence changed")
    require(good_report.get("addr_edges_while_oe_active") == "0",
            "good control-stream active address edge count changed")
    require(good_report.get("rows_with_addr_change_during_64_clks") == "0",
            "good control-stream row address stability changed")
    require("min_lat_to_first_clk_ns" in good_report,
            "good control-stream lost LAT-to-CLK timing metric")
    require("min_addr_to_first_clk_ns" in good_report,
            "good control-stream lost address setup timing metric")
    require("first_clk_addr_sequence_mod16_prefix" in good_report,
            "good control-stream lost first-CLK address prefix")
    require(good_report.get("rows_with_extra_addr_change_before_first_clk") == "0",
            "good control-stream row-start stability changed")

    bad_clock_report = load_report(bad_clock / "control-stream.txt")
    require(bad_clock_report.get("control_check") == "FAIL",
            "bad-clock control-stream verdict changed")
    require(bad_clock_report.get("rows_bad_clock_count") == "1",
            "bad-clock control-stream stopped counting short rows")

    bad_addr_report = load_report(bad_addr / "control-stream.txt")
    require(bad_addr_report.get("control_check") == "FAIL",
            "bad-active-addr control-stream verdict changed")
    require(bad_addr_report.get("addr_edges_while_oe_active") == "1",
            "bad-active-addr control-stream stopped flagging active address edges")
    require(bad_addr_report.get("rows_with_addr_change_during_64_clks") == "1",
            "bad-active-addr control-stream stopped flagging in-row address changes")

    pre_first_clk_report = load_report(pre_first_clk / "control-stream.txt")
    require(pre_first_clk_report.get("control_check") == "PASS",
            "row-start-only control-stream verdict changed")
    require(pre_first_clk_report.get("rows_with_extra_addr_change_before_first_clk") == "1",
            "row-start-only control-stream stopped flagging pre-first-CLK address changes")
    require(pre_first_clk_report.get("rows_with_addr_change_during_64_clks") == "0",
            "row-start-only control-stream incorrectly flags in-row address changes")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", help="keep artifacts in this directory")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    check_script = script_dir / "rp1_hub75_stability_check.py"
    lint_script = script_dir / "rp1_hub75_artifact_lint.py"
    bundle_script = script_dir / "rp1_hub75_debug_bundle.py"
    compare_script = script_dir / "rp1_hub75_reduced_compare.py"
    static_audit_script = script_dir / "rp1_hub75_static_audit.py"

    tmp_context = tempfile.TemporaryDirectory() if not args.keep else None
    root = Path(args.keep or tmp_context.name)
    root.mkdir(parents=True, exist_ok=True)

    try:
        run([sys.executable, str(static_audit_script)])
        check_cli_tools(script_dir)
        check_counter_monitor_math()
        check_packer_geometry(script_dir)
        check_queue_state_machine()
        check_wait_present_and_poll_semantics()
        check_pio_uapi_sync(script_dir)
        check_device_node_docs(script_dir)
        check_branch_wiring(script_dir)
        check_driver_kunit_coverage(script_dir)
        check_pio_dma_timeout_diagnostics(script_dir)
        check_tuning_helper_profiles(script_dir)

        good_csv = root / "good.csv"
        bad_clock_csv = root / "bad-clock.csv"
        bad_addr_csv = root / "bad-active-addr.csv"
        pre_first_clk_csv = root / "pre-first-clk-addr.csv"
        long_gap_csv = root / "long-low-gap.csv"
        write_hub75_csv(good_csv)
        write_hub75_csv(bad_clock_csv, bad_clock_row=8)
        write_hub75_csv(bad_addr_csv, active_addr_edge_row=8)
        write_hub75_csv(pre_first_clk_csv, pre_first_clk_addr_edge_row=8)
        write_hub75_csv(long_gap_csv, long_low_gap_row=8)

        good = prepare_measurement(script_dir, root, "good", good_csv, control_expect=0)
        bad_clock = prepare_measurement(script_dir, root, "bad-clock", bad_clock_csv,
                                        control_expect=1)
        bad_addr = prepare_measurement(script_dir, root, "bad-active-addr", bad_addr_csv,
                                       control_expect=1)
        pre_first_clk = prepare_measurement(script_dir, root, "pre-first-clk-addr",
                                            pre_first_clk_csv, control_expect=0)
        long_gap = prepare_measurement(script_dir, root, "long-low-gap", long_gap_csv,
                                       control_expect=0)
        check_measurement_summary_tools(script_dir, good, bad_addr, pre_first_clk)
        check_control_stream_reports(good, bad_clock, bad_addr, pre_first_clk)
        check_recommend_tool(script_dir, root)

        good_lint_json = root / "good-lint.json"
        run(
            [
                sys.executable,
                str(lint_script),
                str(good),
                "--require-channels-txt",
                "--expect-status-magic",
                "0x52365368",
                "--require-control-pass",
                "--json-output",
                str(good_lint_json),
            ]
        )
        good_lint = load_json(good_lint_json)
        require(good_lint["schema"] == "rp1-hub75-artifact-lint-v1",
                "bad artifact lint JSON schema")
        require(good_lint["verdict"] == "PASS", "good artifact lint JSON verdict")

        lint_bad_root = root / "artifact-lint-bad"
        if lint_bad_root.exists():
            shutil.rmtree(lint_bad_root)
        lint_bad_root.mkdir()

        timing_only = lint_bad_root / "timing-only"
        shutil.copytree(good, timing_only)
        (timing_only / "control.txt").unlink()
        write_channels(timing_only / "channels.txt", "0,1,2")
        stats_lines = [
            line for line in (timing_only / "stats.txt").read_text().splitlines()
            if not line.startswith("edge_ratio_per_lat_edge=")
        ]
        (timing_only / "stats.txt").write_text("\n".join(stats_lines) + "\n")
        timing_lint_json = root / "timing-only-lint.json"
        run(
            [
                sys.executable,
                str(lint_script),
                str(timing_only),
                "--timing-only",
                "--expected-channels",
                "0,1,2",
                "--expect-status-magic",
                "0x52365368",
                "--json-output",
                str(timing_lint_json),
            ]
        )
        timing_lint = load_json(timing_lint_json)
        require(timing_lint["verdict"] == "PASS",
                "timing-only artifact lint JSON verdict")

        compare_json = root / "reduced-compare.json"
        compare_stdout = run(
            [
                sys.executable,
                str(compare_script),
                str(good),
                str(timing_only),
                "--json-output",
                str(compare_json),
            ]
        ).stdout
        require("edge_le128" in compare_stdout, "reduced compare table header")
        compare_data = load_json(compare_json)
        require(compare_data["schema"] == "rp1-hub75-reduced-compare-v1",
                "bad reduced compare JSON schema")
        require(compare_data["summary"]["runs"] == 2,
                "reduced compare JSON run count")

        missing_file = lint_bad_root / "missing-file"
        if missing_file.exists():
            shutil.rmtree(missing_file)
        shutil.copytree(good, missing_file)
        (missing_file / "stats.txt").unlink()
        run([sys.executable, str(lint_script), str(missing_file)], expect=1)

        bad_channels = lint_bad_root / "bad-channels"
        if bad_channels.exists():
            shutil.rmtree(bad_channels)
        shutil.copytree(good, bad_channels)
        write_channels(bad_channels / "channels.txt", "0,1,2,3,4,5")
        run(
            [
                sys.executable,
                str(lint_script),
                str(bad_channels),
                "--require-channels-txt",
            ],
            expect=1,
        )

        bad_status = lint_bad_root / "bad-status"
        if bad_status.exists():
            shutil.rmtree(bad_status)
        shutil.copytree(good, bad_status)
        (bad_status / "remote.txt").write_text(
            (bad_status / "remote.txt").read_text().replace("status=0x52365368", "status=0xdeadbeef")
        )
        run(
            [
                sys.executable,
                str(lint_script),
                str(bad_status),
                "--expect-status-magic",
                "0x52365368",
            ],
            expect=1,
        )

        good_json = root / "good-stability.json"
        run(
            [
                sys.executable,
                str(check_script),
                str(good),
                "--min-aggregate-fps",
                "1200",
                "--json-output",
                str(good_json),
            ]
        )
        good_stability = load_json(good_json)
        require(good_stability["schema"] == "rp1-hub75-stability-check-v1",
                "bad stability JSON schema")
        require(good_stability["verdict"] == "PASS", "good stability JSON verdict")
        require(good_stability["summary"]["failure_count"] == 0,
                "good stability JSON failure count")
        run([sys.executable, str(check_script), str(root / "bad-clock")], expect=1)
        run([sys.executable, str(check_script), str(root / "bad-active-addr")], expect=1)
        long_gap_json = root / "long-low-gap-stability.json"
        run(
            [
                sys.executable,
                str(check_script),
                str(long_gap),
                "--json-output",
                str(long_gap_json),
            ],
            expect=1,
        )
        long_gap_stability = load_json(long_gap_json)
        require(long_gap_stability["verdict"] == "FAIL",
                "long-gap stability JSON verdict")
        require(
            any("in-row CLK rise periods >100 ns" in failure for failure in long_gap_stability["failures"]),
            "long-gap stability JSON missed rise-period failure",
        )
        require(
            any("in-row CLK low widths >100 ns" in failure for failure in long_gap_stability["failures"]),
            "long-gap stability JSON missed low-width failure",
        )

        good_bundle = root / "good-bundle.json"
        run(
            [
                sys.executable,
                str(bundle_script),
                str(good),
                "--candidate",
                "tool-selftest-good",
                "--note",
                "offline fixture",
                "--output",
                str(good_bundle),
            ]
        )
        good_data = load_json(good_bundle)
        require(good_data["schema"] == "rp1-hub75-debug-bundle-v1", "bad bundle schema")
        require(good_data["summary"]["runs"] == 1, "good bundle run count")
        require(good_data["summary"]["all_remote_pass"], "good bundle remote verdict")
        require(good_data["summary"]["all_control_pass"], "good bundle control verdict")
        require(good_data["summary"]["all_clock_counts_nominal"], "good bundle clock verdict")
        require(good_data["measurements"][0]["status_magic"] == "0x52365368", "good bundle status magic")
        require(good_data["measurements"][0]["loaded_bin"], "good bundle loaded binary")
        require(good_data["measurements"][0]["seed"], "good bundle seed metadata")

        mixed_bundle = root / "mixed-bundle.json"
        run(
            [
                sys.executable,
                str(bundle_script),
                str(root),
                "--candidate",
                "tool-selftest-mixed",
                "--output",
                str(mixed_bundle),
            ]
        )
        mixed_data = load_json(mixed_bundle)
        require(mixed_data["summary"]["runs"] == 5, "mixed bundle run count")
        require(mixed_data["summary"]["all_remote_pass"], "mixed bundle remote verdict")
        require(not mixed_data["summary"]["all_control_pass"], "mixed bundle should report control failure")
        require(
            not mixed_data["summary"]["all_clock_counts_nominal"],
            "mixed bundle should report non-nominal clock count",
        )

        drift_root = root / "fps-drift"
        if drift_root.exists():
            shutil.rmtree(drift_root)
        drift_root.mkdir()
        prepare_measurement(script_dir, drift_root, "run-01", good_csv,
                            control_expect=0, per_panel_fps=300.5)
        prepare_measurement(script_dir, drift_root, "run-02", good_csv,
                            control_expect=0, per_panel_fps=303.0)
        run(
            [
                sys.executable,
                str(check_script),
                str(drift_root),
                "--max-per-panel-fps",
                "304",
                "--max-per-panel-fps-span",
                "1.0",
            ],
            expect=1,
        )

        run(
            [
                sys.executable,
                str(check_script),
                str(good),
                "--max-edge-ratio",
                "A:0.40",
            ],
            expect=1,
        )

        check_content_shaping_metrics()

        print(f"tool_selftest=PASS artifacts={root}")
        return 0
    finally:
        if tmp_context is not None:
            tmp_context.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
