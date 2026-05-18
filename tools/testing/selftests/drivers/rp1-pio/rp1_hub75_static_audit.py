#!/usr/bin/env python3
"""Static sanity checks for RP1 HUB75 core1 assembly candidates.

These checks are intentionally offline.  They catch drift in the named
hardware-validated candidates before a Saleae run or a totem launch is needed.
"""

import argparse
import re
import sys
from pathlib import Path


STATUS_RE = re.compile(r"STATUS_MAGIC,\s*(0x[0-9a-fA-F]+)")
EQU_RE = re.compile(r"^\s*\.equ\s+([A-Za-z0-9_]+),\s*([^/\n]+)", re.M)
CASE_RE = re.compile(r"^([A-Za-z0-9_.+-]+)\)\n(?P<body>.*?)(?:\n\s*;;)", re.M | re.S)
ASSIGN_RE = re.compile(r"^\s*([A-Za-z0-9_]+)=\"([^\"]*)\"", re.M)
SUITE_LIST_RE = re.compile(
    r"^([A-Z0-9_]+_CANDIDATES)\s*=\s*\[(?P<body>.*?)^\]",
    re.M | re.S,
)
SUITE_ITEM_RE = re.compile(r'"([^"]+)"')
SUITE_REF_RE = re.compile(r"\*([A-Z0-9_]+_CANDIDATES)")

PROMOTED_CANDIDATES = {
    "rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr": {
        "bin": "rp1_core1_rgb6cache_refillplane_fastpad_rowloop_frame11_dwell213_rgbonly_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr.bin",
        "status_magic": "0x5236535e",
        "equ": {
            "STATUS_MAGIC": "0x5236535e",
            "DWELL_ITERS": "213",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_RGB6_EXPAND_CACHE": "1",
            "USE_RGB_ONLY_CACHE": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_CONST_RGB_CLKONLY"],
    },
    "rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2": {
        "bin": "rp1_core1_rgb6cache_refillplane_fastpad_rowloop_frame11_dwell214_constred_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_clkonly_h2l2.bin",
        "status_magic": "0x52365368",
        "seed_prog": "rp1_hub75_seed_rgb6_bytes",
        "seed_stride": "2048",
        "equ": {
            "STATUS_MAGIC": "0x52365368",
            "DWELL_ITERS": "214",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_RGB6_EXPAND_CACHE": "1",
            "USE_RGB_ONLY_CACHE": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_CONST_RGB_CLKONLY": "1",
            "CONST_RGB_CLK_HIGH_NOP2": "1",
            "CONST_RGB_CLK_LOW_NOP2": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": [],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy1.bin",
        "status_magic": "0x5336534b",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x5336534b",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-copyrgbonly-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_copyrgbonly_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy1.bin",
        "status_magic": "0x53365353",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365353",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_COPY_RGB_ONLY": "1",
            "POST_PLANE_COPY_NOPS": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE", "USE_COPY_FORCE_OE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop4-rgbsetclr-preclk1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop4_rgbsetclr_preclk1_postcopy1.bin",
        "status_magic": "0x5336534c",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x5336534c",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP4": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": [
            "USE_ROW_ADDR_STAGE_NOP8",
            "USE_RECOPY_EACH_FRAME",
            "USE_RGB6_EXPAND_CACHE",
            "USE_RGB_ONLY_CACHE",
        ],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop0_rgbsetclr_preclk1_postcopy1.bin",
        "status_magic": "0x5336534d",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x5336534d",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": [
            "USE_ROW_ADDR_STAGE_NOP4",
            "USE_ROW_ADDR_STAGE_NOP5",
            "USE_ROW_ADDR_STAGE_NOP6",
            "USE_ROW_ADDR_STAGE_NOP7",
            "USE_ROW_ADDR_STAGE_NOP8",
            "USE_RECOPY_EACH_FRAME",
            "USE_RGB6_EXPAND_CACHE",
            "USE_RGB_ONLY_CACHE",
        ],
    },
}

ADDRSETUP_CANDIDATES = {
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetup_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374130",
        "equ": {
            "STATUS_MAGIC": "0x53374130",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
        },
        "absent_equ": ["USE_ROW_ADDR_SETUP_NOP4"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374e34",
        "equ": {
            "STATUS_MAGIC": "0x53374e34",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
        },
        "absent_equ": [],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_forceoe_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374634",
        "equ": {
            "STATUS_MAGIC": "0x53374634",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell0": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_forceoe_regcount_frame11_dwell0.bin",
        "status_magic": "0x53374630",
        "equ": {
            "STATUS_MAGIC": "0x53374630",
            "DWELL_ITERS": "0",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell64": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_forceoe_regcount_frame11_dwell64.bin",
        "status_magic": "0x53374636",
        "equ": {
            "STATUS_MAGIC": "0x53374636",
            "DWELL_ITERS": "64",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-regcount-dwell64": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_regcount_frame11_dwell64.bin",
        "status_magic": "0x53374638",
        "equ": {
            "STATUS_MAGIC": "0x53374638",
            "DWELL_ITERS": "64",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-regcount-dwell32": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_regcount_frame11_dwell32.bin",
        "status_magic": "0x53374632",
        "equ": {
            "STATUS_MAGIC": "0x53374632",
            "DWELL_ITERS": "32",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-regcount-dwell32": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_regcount_frame11_dwell32.bin",
        "status_magic": "0x5337464c",
        "equ": {
            "STATUS_MAGIC": "0x5337464c",
            "DWELL_ITERS": "32",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell32": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell32.bin",
        "status_magic": "0x53374643",
        "equ": {
            "STATUS_MAGIC": "0x53374643",
            "DWELL_ITERS": "32",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell16": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell16.bin",
        "status_magic": "0x53374631",
        "equ": {
            "STATUS_MAGIC": "0x53374631",
            "DWELL_ITERS": "16",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell8": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell8.bin",
        "status_magic": "0x53374608",
        "equ": {
            "STATUS_MAGIC": "0x53374608",
            "DWELL_ITERS": "8",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell4": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell4.bin",
        "status_magic": "0x53374604",
        "equ": {
            "STATUS_MAGIC": "0x53374604",
            "DWELL_ITERS": "4",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell2": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell2.bin",
        "status_magic": "0x53374602",
        "equ": {
            "STATUS_MAGIC": "0x53374602",
            "DWELL_ITERS": "2",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e01",
        "equ": {
            "STATUS_MAGIC": "0x53374e01",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-addr2slow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_addr2slow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e42",
        "equ": {
            "STATUS_MAGIC": "0x53374e42",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL_ADDR": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay8-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay8_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e18",
        "equ": {
            "STATUS_MAGIC": "0x53374e18",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "8",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay4-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay4_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e14",
        "equ": {
            "STATUS_MAGIC": "0x53374e14",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "4",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e16",
        "equ": {
            "STATUS_MAGIC": "0x53374e16",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-rgbslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_rgbslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e48",
        "equ": {
            "STATUS_MAGIC": "0x53374e48",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-addrrgbslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_addrrgbslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e49",
        "equ": {
            "STATUS_MAGIC": "0x53374e49",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e4a",
        "equ": {
            "STATUS_MAGIC": "0x53374e4a",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-allslow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_allslow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e4b",
        "equ": {
            "STATUS_MAGIC": "0x53374e4b",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": ["USE_CLK_OUT_NOP", "USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-clknop-regcount-dwell0": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_lat2_clknop_regcount_frame11_dwell0.bin",
        "status_magic": "0x53374e06",
        "equ": {
            "STATUS_MAGIC": "0x53374e06",
            "DWELL_ITERS": "0",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e26",
        "equ": {
            "STATUS_MAGIC": "0x53374e26",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_CLK_OUT_NOP", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-copyrgbonly-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_copyrgbonly_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374f15",
        "equ": {
            "STATUS_MAGIC": "0x53374f15",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_COPY_RGB_ONLY": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-first8-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_first8_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e56",
        "equ": {
            "STATUS_MAGIC": "0x53374e56",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_FIRST8_EXTRA_DELAY_NOPS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-firstburst1-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_firstburst1_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e54",
        "equ": {
            "STATUS_MAGIC": "0x53374e54",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_FIRST_EXTRA_DELAY_NOPS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-firstburst1post2-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_firstburst1post2_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e55",
        "equ": {
            "STATUS_MAGIC": "0x53374e55",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_FIRST_EXTRA_DELAY_NOPS": "1",
            "COPY11_FIRST_POST_STORE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-copyrgbonly-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay6_copyrgbonly_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374f16",
        "equ": {
            "STATUS_MAGIC": "0x53374f16",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "6",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_COPY_RGB_ONLY": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e15",
        "equ": {
            "STATUS_MAGIC": "0x53374e15",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e4c",
        "equ": {
            "STATUS_MAGIC": "0x53374e4c",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-allslow-lat2-clknop-regcount-dwell1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_allslow_lat2_clknop_regcount_frame11_dwell1_postcopy1.bin",
        "status_magic": "0x53374e4d",
        "equ": {
            "STATUS_MAGIC": "0x53374e4d",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "POST_PLANE_COPY_NOPS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-head16-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_head16_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e4e",
        "equ": {
            "STATUS_MAGIC": "0x53374e4e",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_HEAD_EXTRA_DELAY_COUNT": "16",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead16-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead16_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e4f",
        "equ": {
            "STATUS_MAGIC": "0x53374e4f",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "16",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e53",
        "equ": {
            "STATUS_MAGIC": "0x53374e53",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell0": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_allslow_lat2_clknop_regcount_frame11_dwell0.bin",
        "status_magic": "0x53374e61",
        "equ": {
            "STATUS_MAGIC": "0x53374e61",
            "DWELL_ITERS": "0",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat1-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_allslow_lat1_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e58",
        "equ": {
            "STATUS_MAGIC": "0x53374e58",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "1",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_allslow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e59",
        "equ": {
            "STATUS_MAGIC": "0x53374e59",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e5a",
        "equ": {
            "STATUS_MAGIC": "0x53374e5a",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-clknop4-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_clknop4_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e60",
        "equ": {
            "STATUS_MAGIC": "0x53374e60",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP_EVERY4": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e62",
        "equ": {
            "STATUS_MAGIC": "0x53374e62",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-addr4slow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_addr4slow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e63",
        "equ": {
            "STATUS_MAGIC": "0x53374e63",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
            "PAD_CTRL_ADDR": "0x52",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-b4slow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_b4slow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e64",
        "equ": {
            "STATUS_MAGIC": "0x53374e64",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
            "PAD_CTRL_ADDR_B": "0x52",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e65",
        "equ": {
            "STATUS_MAGIC": "0x53374e65",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop15-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop15_seedoe_copydelay5_splithead1_clkfast_directctrl_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e66",
        "equ": {
            "STATUS_MAGIC": "0x53374e66",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP1": "1",
            "USE_ROW_ADDR_SETUP_NOP2": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad7-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad7_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e67",
        "equ": {
            "STATUS_MAGIC": "0x53374e67",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad5-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad5_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e68",
        "equ": {
            "STATUS_MAGIC": "0x53374e68",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD5": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad3-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad3_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e69",
        "equ": {
            "STATUS_MAGIC": "0x53374e69",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD3": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e6a",
        "equ": {
            "STATUS_MAGIC": "0x53374e6a",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e6b",
        "equ": {
            "STATUS_MAGIC": "0x53374e6b",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_blankhold1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375073",
        "equ": {
            "STATUS_MAGIC": "0x53375073",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_HOLD_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_blanklead1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375075",
        "equ": {
            "STATUS_MAGIC": "0x53375075",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_LEAD_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead2-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_blanklead2_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375076",
        "equ": {
            "STATUS_MAGIC": "0x53375076",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_LEAD_NOPS": "2",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375079",
        "equ": {
            "STATUS_MAGIC": "0x53375079",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_blanklead1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x5337507a",
        "equ": {
            "STATUS_MAGIC": "0x5337507a",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_LEAD_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_blankhold1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x5337507b",
        "equ": {
            "STATUS_MAGIC": "0x5337507b",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_HOLD_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_blankhold2_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x5337507c",
        "equ": {
            "STATUS_MAGIC": "0x5337507c",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_HOLD_NOPS": "2",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_oeenable1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x5337507d",
        "equ": {
            "STATUS_MAGIC": "0x5337507d",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_ENABLE_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable2-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_ctrlrgbblank_oeenable2_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x5337507e",
        "equ": {
            "STATUS_MAGIC": "0x5337507e",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_CTRL_RGB_BLANK": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_ENABLE_NOPS": "2",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold2-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_blankhold2_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375074",
        "equ": {
            "STATUS_MAGIC": "0x53375074",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_BLANK_HOLD_NOPS": "2",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_oeenable1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375077",
        "equ": {
            "STATUS_MAGIC": "0x53375077",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_ENABLE_NOPS": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_oeenable2_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375078",
        "equ": {
            "STATUS_MAGIC": "0x53375078",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "OE_ENABLE_NOPS": "2",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-addr4slow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_addr4slow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53375063",
        "equ": {
            "STATUS_MAGIC": "0x53375063",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
            "PAD_CTRL_ADDR": "0x52",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop13-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop13_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e70",
        "equ": {
            "STATUS_MAGIC": "0x53374e70",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP1": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop15-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop15_seedoe_copydelay5_splithead1_clkfast_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e6c",
        "equ": {
            "STATUS_MAGIC": "0x53374e6c",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP1": "1",
            "USE_ROW_ADDR_SETUP_NOP2": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x56",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clk4fast-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clk4fast_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e6d",
        "equ": {
            "STATUS_MAGIC": "0x53374e6d",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x53",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clk2slow-directctrl-rowpad1-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop12_seedoe_copydelay5_splithead1_clk2slow_directctrl_rowpad1_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e6e",
        "equ": {
            "STATUS_MAGIC": "0x53374e6e",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_DIRECT_CTRL_TAIL_SELFLOAD": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_LOOP_ENTRY_PAD1": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk12fast-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clk12fast_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e5c",
        "equ": {
            "STATUS_MAGIC": "0x53374e5c",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x73",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk8fast-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clk8fast_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e5d",
        "equ": {
            "STATUS_MAGIC": "0x53374e5d",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x63",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk4fast-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clk4fast_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e5e",
        "equ": {
            "STATUS_MAGIC": "0x53374e5e",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x53",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk4slow-lat2-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1_clk4slow_lat2_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e5f",
        "equ": {
            "STATUS_MAGIC": "0x53374e5f",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
            "PAD_CTRL_CLK": "0x52",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_CLK_OUT_NOP",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1predec-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead1predec_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e57",
        "equ": {
            "STATUS_MAGIC": "0x53374e57",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "1",
            "USE_COPY11_PREDEC_STORE": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "COPY11_FIRST_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_COPY_RGB_ONLY",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead2-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead2_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e52",
        "equ": {
            "STATUS_MAGIC": "0x53374e52",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead4-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead4_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e51",
        "equ": {
            "STATUS_MAGIC": "0x53374e51",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "4",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead8-allslow-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5_splithead8_allslow_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e50",
        "equ": {
            "STATUS_MAGIC": "0x53374e50",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS": "1",
            "COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT": "8",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "PAD_CTRL": "0x42",
        },
        "absent_equ": [
            "COPY11_HEAD_EXTRA_DELAY_NOPS",
            "USE_COPY_FORCE_OE",
            "USE_LAT_SETCLR",
            "USE_OE_SETCLR",
        ],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-lat2-clknop-regcount-dwell1-postcopy32": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_lat2_clknop_regcount_frame11_dwell1_postcopy32.bin",
        "status_magic": "0x53374e32",
        "equ": {
            "STATUS_MAGIC": "0x53374e32",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "POST_PLANE_COPY_NOPS": "32",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5predec-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_seedoe_copydelay5predec_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374e25",
        "equ": {
            "STATUS_MAGIC": "0x53374e25",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "COPY11_STORE_DELAY_NOPS": "5",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_COPY11_PREDEC_STORE": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": ["USE_COPY_FORCE_OE", "USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell1.bin",
        "status_magic": "0x53374601",
        "equ": {
            "STATUS_MAGIC": "0x53374601",
            "DWELL_ITERS": "1",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell0": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_forceoe_lat2_clknop_regcount_frame11_dwell0.bin",
        "status_magic": "0x53374600",
        "equ": {
            "STATUS_MAGIC": "0x53374600",
            "DWELL_ITERS": "0",
            "LAT_PULSE_NOPS": "2",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_CLK_OUT_NOP": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
            "USE_COPY_FORCE_OE": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-latguard-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_latguard_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374734",
        "equ": {
            "STATUS_MAGIC": "0x53374734",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_LAT_LOW_GUARD": "1",
        },
        "absent_equ": ["USE_LAT_SETCLR", "USE_OE_SETCLR"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop8_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374e38",
        "equ": {
            "STATUS_MAGIC": "0x53374e38",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP8": "1",
        },
        "absent_equ": [],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell508": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetup_regcount_frame11_dwell508.bin",
        "status_magic": "0x53374138",
        "equ": {
            "STATUS_MAGIC": "0x53374138",
            "DWELL_ITERS": "508",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
        },
        "absent_equ": ["USE_ROW_ADDR_SETUP_NOP4"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetup_setctrl_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374330",
        "equ": {
            "STATUS_MAGIC": "0x53374330",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_LAT_SETCLR": "1",
            "USE_OE_SETCLR": "1",
            "USE_LAT_LOW_GUARD": "1",
        },
        "absent_equ": ["USE_ROW_ADDR_SETUP_NOP4"],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-setctrl-regcount-dwell480": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetupnop4_setctrl_regcount_frame11_dwell480.bin",
        "status_magic": "0x53374334",
        "equ": {
            "STATUS_MAGIC": "0x53374334",
            "DWELL_ITERS": "480",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_ROW_ADDR_SETUP_NOP4": "1",
            "USE_LAT_SETCLR": "1",
            "USE_OE_SETCLR": "1",
            "USE_LAT_LOW_GUARD": "1",
        },
        "absent_equ": [],
    },
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell508": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_addrsetup_setctrl_regcount_frame11_dwell508.bin",
        "status_magic": "0x53374338",
        "equ": {
            "STATUS_MAGIC": "0x53374338",
            "DWELL_ITERS": "508",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_LOW_PREFETCH4": "1",
            "USE_CLK_IN_OUT_R5": "1",
            "USE_ROW_REGCOUNT_R7": "1",
            "USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK": "1",
            "USE_LAT_SETCLR": "1",
            "USE_OE_SETCLR": "1",
            "USE_LAT_LOW_GUARD": "1",
        },
        "absent_equ": ["USE_ROW_ADDR_SETUP_NOP4"],
    },
}

FRONTIER_CANDIDATES = {
    "rgb6cache-expandframe-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1": {
        "bin": "rp1_core1_rgb6cache_expandframe_fastpad_rowloop_frame11_dwell1_rgbonly_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1.bin",
        "status_magic": "0x5236537f",
        "seed_prog": "rp1_hub75_seed_rgb6_bytes",
        "seed_stride": "2048",
        "equ": {
            "STATUS_MAGIC": "0x5236537f",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "USE_RECOPY_EACH_FRAME": "1",
            "USE_RGB6_EXPAND_CACHE": "1",
            "USE_RGB_ONLY_CACHE": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["RECOPY_EACH_PLANE", "USE_COPY11"],
    },
    "state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1": {
        "bin": "rp1_core1_state32_copyframe_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1.bin",
        "status_magic": "0x53365340",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365340",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "USE_RECOPY_EACH_FRAME": "1",
            "USE_COPY11": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["RECOPY_EACH_PLANE", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1.bin",
        "status_magic": "0x53365345",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365345",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy32": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy32.bin",
        "status_magic": "0x53365346",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365346",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "32",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy16": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy16.bin",
        "status_magic": "0x53365347",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365347",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "16",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy8": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy8.bin",
        "status_magic": "0x53365348",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365348",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "8",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy4": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy4.bin",
        "status_magic": "0x53365349",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365349",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "4",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy2": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy2.bin",
        "status_magic": "0x5336534a",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x5336534a",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "2",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1_postcopy1.bin",
        "status_magic": "0x5336534b",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x5336534b",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "POST_PLANE_COPY_NOPS": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["USE_RECOPY_EACH_FRAME", "USE_RGB6_EXPAND_CACHE", "USE_RGB_ONLY_CACHE"],
    },
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk0-postcopy0": {
        "bin": "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_fastpad_rowloop_frame11_dwell1_addr2slow_clk2slow_latoe2slow_lat2_addrnop0_rgbsetclr_preclk0_postcopy0.bin",
        "status_magic": "0x53365350",
        "seed_prog": "rp1_hub75_seed_state32",
        "seed_stride": "8192",
        "equ": {
            "STATUS_MAGIC": "0x53365350",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "RECOPY_EACH_PLANE": "1",
            "USE_COPY11": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": [
            "POST_PLANE_COPY_NOPS",
            "USE_ROW_ADDR_STAGE_NOP4",
            "USE_ROW_ADDR_STAGE_NOP5",
            "USE_ROW_ADDR_STAGE_NOP6",
            "USE_ROW_ADDR_STAGE_NOP7",
            "USE_ROW_ADDR_STAGE_NOP8",
            "USE_PRECLK_SETUP_NOP1",
            "USE_PRECLK_SETUP_NOP2",
            "USE_RECOPY_EACH_FRAME",
            "USE_RGB6_EXPAND_CACHE",
            "USE_RGB_ONLY_CACHE",
        ],
    },
    "rgb6cache-expandonce-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1": {
        "bin": "rp1_core1_rgb6cache_expandonce_fastpad_rowloop_frame11_dwell1_rgbonly_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1.bin",
        "status_magic": "0x5236537e",
        "seed_prog": "rp1_hub75_seed_rgb6_bytes",
        "seed_stride": "2048",
        "equ": {
            "STATUS_MAGIC": "0x5236537e",
            "DWELL_ITERS": "1",
            "STATE32_BASE": "0x10002000",
            "USE_DSRAM_CACHE": "1",
            "USE_RGB6_EXPAND_CACHE": "1",
            "USE_RGB_ONLY_CACHE": "1",
            "USE_ROW_REGCOUNT_RGB_SETCLR": "1",
            "USE_ROW_ADDR_STAGE_NOP8": "1",
            "USE_PRECLK_SETUP_NOP1": "1",
            "LAT_PULSE_NOPS": "2",
            "PAD_CTRL_CLK": "0x42",
            "PAD_CTRL_LAT": "0x42",
            "PAD_CTRL_OE": "0x42",
            "PAD_CTRL_ADDR": "0x42",
            "PAD_CTRL_RGB": "0x42",
        },
        "absent_equ": ["RECOPY_EACH_PLANE", "USE_RECOPY_EACH_FRAME", "USE_COPY11"],
    },
}

REQUIRED_TEST_FILES = {
    "rp1_hub75_artifact_lint.py",
    "rp1_hub75_control_check.py",
    "rp1_hub75_control_selftest.py",
    "rp1_hub75_control_stream_check.py",
    "rp1_hub75_counter_monitor.py",
    "rp1_hub75_debug_bundle.py",
    "rp1_hub75_reduced_compare.py",
    "rp1_hub75_static_audit.py",
    "rp1_hub75_static_audit_selftest.py",
    "rp1_hub75_stability_check.py",
    "rp1_hub75_stability_run.py",
    "rp1_hub75_tool_selftest.py",
    "rp1_logic_csv_stats.py",
}

UNSUPPORTED_MEASURE_SUITE_CANDIDATES = {
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-addr8-rgb8",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-clk8-addr8-rgb8",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-addr4-rgb4",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-slow12",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-slow8",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480-pad-clkfast-slowctl8",
}

ARCHIVED_CANDIDATES = {
    (
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-"
        "copydelay5-splithead1-clkfast-directctrl-rowpad1-addrprime-"
        "lat2-regcount-dwell1"
    ): (
        "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_"
        "addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_"
        "rowpad1_addrprime_lat2_regcount_frame11_dwell1.s"
    ),
    (
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-"
        "copydelay5-splithead1-clkfast-directctrl-rowpad1-addrprime-"
        "rgbsetup1-lat2-regcount-dwell1"
    ): (
        "rp1_core1_sram_procrio_state32_dsramcache_copy11plane_clkout_"
        "addrsetupnop12_seedoe_copydelay5_splithead1_clkfast_directctrl_"
        "rowpad1_addrprime_rgbsetup1_lat2_regcount_frame11_dwell1.s"
    ),
}

ARCHIVE_DIR = Path("archive/failed-experiments-20260430")

EXPECTED_MEASURE_SUITE_PROFILE_CANDIDATES = {
    "DIRECT_PI_PROMOTION_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
    ],
    "ROWHOLD_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
    ],
    "BLANKHOLD_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold2-lat2-regcount-dwell1",
    ],
    "BLANKWINDOW_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead2-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1",
    ],
    "CTRLRGB_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
    ],
    "CTRLRGB_OEENABLE_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable2-lat2-regcount-dwell1",
    ],
}

EXPECTED_CTRLRGB_CROSS_TERM_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
]

EXPECTED_SI_MATRIX_PROFILE_CANDIDATES = {
    "FAST_SI_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    ],
    "PROMOTION_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    ],
    "ROWHOLD_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
    ],
    "BLANKHOLD_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold2-lat2-regcount-dwell1",
    ],
    "BLANKWINDOW_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead2-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1",
    ],
    "CTRLRGB_FRONTIER_CANDIDATES": [
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
        "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
    ],
    "CTRLRGB_DCLK_FRONTIER_CANDIDATES": EXPECTED_CTRLRGB_CROSS_TERM_CANDIDATES,
    "CTRLRGB_BDCLK_FRONTIER_CANDIDATES": EXPECTED_CTRLRGB_CROSS_TERM_CANDIDATES,
}


def read(path):
    return path.read_text(errors="replace")


def norm_value(value):
    value = value.strip()
    if "/*" in value:
        value = value.split("/*", 1)[0].strip()
    return re.sub(r"\s+", " ", value)


def status_magic_failures(paths):
    seen = {}
    failures = []
    for path in paths:
        for magic in STATUS_RE.findall(read(path)):
            if magic in seen:
                failures.append(f"duplicate STATUS_MAGIC {magic}: {seen[magic]} and {path}")
            else:
                seen[magic] = path
    return failures


def setclr_r10_failures(common_path, asm_paths):
    text = read(common_path)
    failures = []
    if "USE_CLK_SETCLR" not in text:
        failures.append(f"{common_path}: missing USE_CLK_SETCLR path")
    if re.search(r"str\s+r9,\s*\[r10\]", text) and "USE_CLK_CLR_R10" not in text:
        failures.append(
            f"{common_path}: CLK SET/CLR path stores through r10 without "
            "the USE_CLK_CLR_R10 guard; 10-word scan variants use r10 as pixel data"
        )
    for path in asm_paths:
        path_text = read(path)
        if (
            re.search(r"\.equ\s+USE_LOW_PREFETCH10\b", path_text)
            and re.search(r"\.equ\s+USE_CLK_CLR_R10\b", path_text)
        ):
            failures.append(
                f"{path}: low-prefetch10 cannot use USE_CLK_CLR_R10 because "
                "r10 is pixel data in the 10-word scan path"
            )
    return failures


def lowprefetch_tail_failures(common_path):
    text = read(common_path)
    failures = []
    match = re.search(
        r"\.macro\s+SHIFT_ROW_STATE32_LOW_PREFETCH10(?P<body>.*?)\.endm",
        text,
        re.S,
    )
    if not match:
        failures.append(f"{common_path}: missing SHIFT_ROW_STATE32_LOW_PREFETCH10")
        return failures

    body = match.group("body")
    if "ldmia r12!, {r0-r3}" not in body:
        failures.append(f"{common_path}: low-prefetch10 tail no longer loads r0-r3")
    if not re.search(r"CLK_LOW\s+mov\s+r11,\s*r3", body):
        failures.append(
            f"{common_path}: low-prefetch10 must restore r11 from final tail pixel r3 "
            "before row-tail LAT/OE writes"
        )
    return failures


def parse_equ(path):
    return {name: norm_value(value) for name, value in EQU_RE.findall(read(path))}


def parse_runner(path):
    cases = {}
    for match in CASE_RE.finditer(read(path)):
        cases[match.group(1)] = dict(ASSIGN_RE.findall(match.group("body")))
    return cases


def parse_measure_suite(path):
    lists = {}

    for match in SUITE_LIST_RE.finditer(read(path)):
        name = match.group(1)
        body = match.group("body")
        items = []

        for token in re.finditer(r'"([^"]+)"|\*([A-Z0-9_]+_CANDIDATES)', body):
            if token.group(1) is not None:
                items.append(token.group(1))
                continue

            ref_name = token.group(2)
            items.extend(lists.get(ref_name, []))

        lists[name] = items

    return lists


def expected_profile_candidate_failures(path, expected_lists):
    failures = []
    actual_lists = parse_measure_suite(path)

    for list_name, expected in expected_lists.items():
        actual = actual_lists.get(list_name)
        if actual is None:
            failures.append(f"{path}: missing profile candidate list {list_name}")
            continue
        if actual != expected:
            failures.append(
                f"{path}: {list_name} drifted from the staged frontier ordering"
            )

    return failures


def promoted_candidate_failures(root):
    failures = []
    runner_path = root / "rp1_hub75_run_candidate.sh"
    runner = parse_runner(runner_path)

    for name, expected in PROMOTED_CANDIDATES.items():
        case = runner.get(name)
        if case is None:
            failures.append(f"{runner_path}: missing promoted candidate {name}")
            continue

        for key in ("bin", "status_magic"):
            if case.get(key) != expected[key]:
                failures.append(
                    f"{runner_path}: {name} {key}={case.get(key)!r}, "
                    f"expected {expected[key]!r}"
                )
        if case.get("seed_prog") != expected.get("seed_prog", "rp1_hub75_seed_rgb6_bytes"):
            failures.append(
                f"{runner_path}: {name} seed_prog={case.get('seed_prog')!r}, "
                f"expected {expected.get('seed_prog', 'rp1_hub75_seed_rgb6_bytes')!r}"
            )
        if case.get("seed_stride") != expected.get("seed_stride", "2048"):
            failures.append(
                f"{runner_path}: {name} seed_stride={case.get('seed_stride')!r}, "
                f"expected {expected.get('seed_stride', '2048')!r}"
            )

        source = root / expected["bin"].replace(".bin", ".s")
        if not source.exists():
            failures.append(f"{runner_path}: {name} source is missing: {source}")
            continue

        equ = parse_equ(source)
        for key, value in expected["equ"].items():
            if equ.get(key) != value:
                failures.append(
                    f"{source}: {key}={equ.get(key)!r}, expected {value!r} "
                    f"for promoted candidate {name}"
                )
        for key in expected["absent_equ"]:
            if key in equ:
                failures.append(
                    f"{source}: {key} must not be defined for promoted candidate {name}"
                )

    promoted_magics = {}
    for name, expected in PROMOTED_CANDIDATES.items():
        magic = expected["status_magic"]
        if magic in promoted_magics:
            failures.append(
                f"duplicate promoted status_magic {magic}: "
                f"{promoted_magics[magic]} and {name}"
            )
        promoted_magics[magic] = name

    return failures


def addrsetup_candidate_failures(root):
    failures = []
    runner_path = root / "rp1_hub75_run_candidate.sh"
    runner = parse_runner(runner_path)

    for name, expected in ADDRSETUP_CANDIDATES.items():
        case = runner.get(name)
        if case is None:
            failures.append(f"{runner_path}: missing addrsetup candidate {name}")
            continue

        for key in ("bin", "status_magic"):
            if case.get(key) != expected[key]:
                failures.append(
                    f"{runner_path}: {name} {key}={case.get(key)!r}, "
                    f"expected {expected[key]!r}"
                )
        if case.get("seed_prog") != "rp1_hub75_seed_state32":
            failures.append(
                f"{runner_path}: {name} seed_prog={case.get('seed_prog')!r}, "
                "expected 'rp1_hub75_seed_state32'"
            )
        if case.get("seed_stride") != "8192":
            failures.append(
                f"{runner_path}: {name} seed_stride={case.get('seed_stride')!r}, "
                "expected '8192'"
            )
        if case.get("bytes_per_tick") != "90112":
            failures.append(
                f"{runner_path}: {name} bytes_per_tick={case.get('bytes_per_tick')!r}, "
                "expected '90112'"
            )

        source = root / expected["bin"].replace(".bin", ".s")
        if not source.exists():
            failures.append(f"{runner_path}: {name} source is missing: {source}")
            continue

        equ = parse_equ(source)
        for key, value in expected["equ"].items():
            if equ.get(key) != value:
                failures.append(
                    f"{source}: {key}={equ.get(key)!r}, expected {value!r} "
                    f"for addrsetup candidate {name}"
                )
        for key in expected["absent_equ"]:
            if key in equ:
                failures.append(
                    f"{source}: {key} must not be defined for addrsetup candidate {name}"
                )

    return failures


def frontier_candidate_failures(root):
    failures = []
    runner_path = root / "rp1_hub75_run_candidate.sh"
    runner = parse_runner(runner_path)

    for name, expected in FRONTIER_CANDIDATES.items():
        case = runner.get(name)
        if case is None:
            failures.append(f"{runner_path}: missing frontier candidate {name}")
            continue

        for key in ("bin", "status_magic", "seed_prog", "seed_stride"):
            if case.get(key) != expected[key]:
                failures.append(
                    f"{runner_path}: {name} {key}={case.get(key)!r}, "
                    f"expected {expected[key]!r}"
                )
        if "RECOPY_EACH_PLANE" in expected["equ"] and case.get("bytes_per_tick") != "90112":
            failures.append(
                f"{runner_path}: {name} bytes_per_tick={case.get('bytes_per_tick')!r}, "
                "expected '90112' for full-PWM per-plane traffic"
            )

        source = root / expected["bin"].replace(".bin", ".s")
        if not source.exists():
            failures.append(f"{runner_path}: {name} source is missing: {source}")
            continue

        equ = parse_equ(source)
        for key, value in expected["equ"].items():
            if equ.get(key) != value:
                failures.append(
                    f"{source}: {key}={equ.get(key)!r}, expected {value!r} "
                    f"for frontier candidate {name}"
                )
        for key in expected["absent_equ"]:
            if key in equ:
                failures.append(
                    f"{source}: {key} must not be defined for frontier candidate {name}"
                )

    return failures


def audited_candidate_sources():
    sources = set()

    for candidate_group in (
        PROMOTED_CANDIDATES,
        ADDRSETUP_CANDIDATES,
        FRONTIER_CANDIDATES,
    ):
        for expected in candidate_group.values():
            sources.add(expected["bin"].replace(".bin", ".s"))

    return sources


def makefile_manifest_failures(root):
    makefile = root / "Makefile"
    text = read(makefile)
    failures = []
    for name in sorted(REQUIRED_TEST_FILES | audited_candidate_sources()):
        if name not in text:
            failures.append(f"{makefile}: missing {name} from selftest manifest")
    return failures


def kconfig_metadata_failures(root):
    config = root / "config"
    failures = []

    if not config.exists():
        return [f"{config}: missing kselftest kernel config metadata"]

    lines = {
        line.strip()
        for line in read(config).splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }

    for entry in ("CONFIG_RP1_PIO=m", "CONFIG_RP1_HUB75=m"):
        if entry not in lines:
            failures.append(f"{config}: missing required config entry {entry}")

    return failures


def measure_suite_candidate_failures(root):
    failures = []
    suite_path = root / "rp1_hub75_measure_suite.py"

    for list_name, candidates in parse_measure_suite(suite_path).items():
        for name in candidates:
            if name in UNSUPPORTED_MEASURE_SUITE_CANDIDATES:
                failures.append(
                    f"{suite_path}: {list_name} still includes unsupported candidate {name}"
                )

    failures.extend(
        expected_profile_candidate_failures(
            suite_path, EXPECTED_MEASURE_SUITE_PROFILE_CANDIDATES
        )
    )

    return failures


def si_matrix_profile_failures(root):
    matrix_path = root / "rp1_hub75_si_matrix.py"
    return expected_profile_candidate_failures(
        matrix_path, EXPECTED_SI_MATRIX_PROFILE_CANDIDATES
    )


def archived_candidate_failures(root):
    failures = []
    makefile_text = read(root / "Makefile")
    runner = parse_runner(root / "rp1_hub75_run_candidate.sh")
    suite_lists = parse_measure_suite(root / "rp1_hub75_measure_suite.py")

    for name, source in ARCHIVED_CANDIDATES.items():
        archived_source = root / ARCHIVE_DIR / source
        if not archived_source.exists():
            failures.append(f"{archived_source}: archived candidate source is missing")
        if (root / source).exists():
            failures.append(
                f"{root / source}: archived candidate still exists in active root"
            )
        if source in makefile_text:
            failures.append(
                f"{root / 'Makefile'}: archived candidate source still in "
                f"TEST_FILES: {source}"
            )
        if name in runner:
            failures.append(
                f"{root / 'rp1_hub75_run_candidate.sh'}: archived candidate "
                f"still runnable: {name}"
            )
        for list_name, candidates in suite_lists.items():
            if name in candidates:
                failures.append(
                    f"{root / 'rp1_hub75_measure_suite.py'}: {list_name} "
                    f"still includes archived candidate {name}"
                )

    return failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parent,
        type=Path,
        help="rp1-pio selftest directory",
    )
    parser.add_argument(
        "--asm-glob",
        action="append",
        default=None,
        help="assembly glob to audit, relative to --root; defaults to *.s",
    )
    parser.add_argument(
        "--check-all-status-magic",
        action="store_true",
        help="also require every audited assembly file to have a unique STATUS_MAGIC",
    )
    args = parser.parse_args()

    root = args.root
    globs = args.asm_glob or ["*.s"]
    asm_paths = sorted({path for glob in globs for path in root.glob(glob)})
    common = root / "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"

    failures = []
    if args.check_all_status_magic:
        failures.extend(status_magic_failures(asm_paths))
    failures.extend(setclr_r10_failures(common, asm_paths))
    failures.extend(lowprefetch_tail_failures(common))
    failures.extend(promoted_candidate_failures(root))
    failures.extend(addrsetup_candidate_failures(root))
    failures.extend(frontier_candidate_failures(root))
    failures.extend(makefile_manifest_failures(root))
    failures.extend(kconfig_metadata_failures(root))
    failures.extend(measure_suite_candidate_failures(root))
    failures.extend(si_matrix_profile_failures(root))
    failures.extend(archived_candidate_failures(root))

    if failures:
        print("rp1_hub75_static_audit=FAIL", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1

    print(
        "rp1_hub75_static_audit=PASS "
        f"asm_files={len(asm_paths)} "
        f"promoted_candidates={len(PROMOTED_CANDIDATES)} "
        f"addrsetup_candidates={len(ADDRSETUP_CANDIDATES)} "
        f"frontier_candidates={len(FRONTIER_CANDIDATES)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
