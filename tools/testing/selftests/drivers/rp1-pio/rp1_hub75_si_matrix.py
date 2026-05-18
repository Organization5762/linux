#!/usr/bin/env python3
"""Run a receiver-first HUB75 signal-integrity matrix across channel subsets."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


DEFAULT_TARGET = "michael@totem1.local"
DEFAULT_REMOTE_DIR = "/tmp/rp1-hacking/launch_core1"

FAST_SI_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
]

ROWHOLD_FRONTIER_CANDIDATES = [
    *FAST_SI_CANDIDATES,
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
]

BLANKHOLD_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blankhold2-lat2-regcount-dwell1",
]

BLANKWINDOW_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1",
]

CTRLRGB_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
]

CTRLRGB_OEENABLE_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-oeenable2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-oeenable2-lat2-regcount-dwell1",
]

CTRLRGB_DCLK_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
]

CTRLRGB_BDCLK_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blanklead1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-blanklead1-lat2-regcount-dwell1",
]

PROMOTION_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
    *FAST_SI_CANDIDATES,
]

DEFAULT_CHANNEL_SETS = [
    ("clk-lat-oe", "0,1,2"),
    ("clk-lat-oe-b", "0,1,2,4"),
    ("full", "0,1,2,3,4,5,6"),
]

SEED_PROFILE_VARIANTS = {
    "none": [
        ("default", []),
    ],
    "pattern-vs-black": [
        ("pattern", []),
        ("black", ["RP1_HUB75_SEED_SOLID=black"]),
    ],
    "state32-content-ladder": [
        ("phase", []),
        ("graycode", ["RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode"]),
        ("redstagger", ["RP1_HUB75_SEED_STATE32_PATTERN=phase-redstagger"]),
        ("redguard", ["RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-redguard"]),
        ("pairguard", ["RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-pairguard"]),
        ("black", ["RP1_HUB75_SEED_SOLID=black"]),
    ],
    "state32-graycode-vs-black": [
        ("graycode", ["RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode"]),
        ("black", ["RP1_HUB75_SEED_SOLID=black"]),
    ],
}

PAD_PROFILE_VARIANTS = {
    "none": [
        ("binary-default", []),
    ],
    "frontier-asymmetric": [
        ("binary-default", []),
        ("clk4fast-bundle2slow", [
            "RP1_HUB75_PAD_DRIVE=2",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
        ]),
        ("clk8fast-bundle2slow", [
            "RP1_HUB75_PAD_DRIVE=2",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
        ]),
        ("clk4fast-bundle4slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
        ]),
        ("clk8fast-bundle4slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
        ]),
    ],
    "frontier-bclk-hybrid": [
        ("binary-default", []),
        ("clk4fast-bundle4slow-b2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
        ]),
        ("clk8fast-bundle4slow-b2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
        ]),
        ("clk4fast-bundle4slow-b4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
        ]),
        ("clk8fast-bundle4slow-b4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
        ]),
    ],
    "frontier-bdclk-hybrid": [
        ("binary-default", []),
        ("clk4fast-bundle4slow-b2d2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("clk8fast-bundle4slow-b2d2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("clk4fast-bundle4slow-b4d4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
        ("clk8fast-bundle4slow-b4d4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
    ],
    "frontier-dclk-hybrid": [
        ("binary-default", []),
        ("clk4fast-bundle4slow-d2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("clk8fast-bundle4slow-d2slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("clk4fast-bundle4slow-d4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
        ("clk8fast-bundle4slow-d4fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
    ],
    "clock-descent": [
        ("binary-default", []),
        ("clk-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=2",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("clk-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("clk-8ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("clk-4ma-fast", [
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=fast",
        ]),
    ],
    "frontier-electrical": [
        ("binary-default", []),
        ("clk-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=2",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("clk-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=4",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("clk-8ma-slow", [
            "RP1_HUB75_PAD_DRIVE_CLK=8",
            "RP1_HUB75_PAD_SLEW_CLK=slow",
        ]),
        ("bundle-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE=2",
            "RP1_HUB75_PAD_SLEW=slow",
        ]),
        ("bundle-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=slow",
        ]),
        ("bundle-8ma-slow", [
            "RP1_HUB75_PAD_DRIVE=8",
            "RP1_HUB75_PAD_SLEW=slow",
        ]),
        ("bundle-4ma-fast", [
            "RP1_HUB75_PAD_DRIVE=4",
            "RP1_HUB75_PAD_SLEW=fast",
        ]),
    ],
    "b-victim-electrical": [
        ("binary-default", []),
        ("b-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
        ]),
        ("b-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=slow",
        ]),
        ("b-8ma-slow", [
            "RP1_HUB75_PAD_DRIVE_B=8",
            "RP1_HUB75_PAD_SLEW_B=slow",
        ]),
        ("b-4ma-fast", [
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
        ]),
    ],
    "d-victim-electrical": [
        ("binary-default", []),
        ("d-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("d-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("d-8ma-slow", [
            "RP1_HUB75_PAD_DRIVE_D=8",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("d-4ma-fast", [
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
    ],
    "bd-victim-electrical": [
        ("binary-default", []),
        ("bd-2ma-slow", [
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("bd-4ma-slow", [
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("b4slow-d2slow", [
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=2",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("b2slow-d4slow", [
            "RP1_HUB75_PAD_DRIVE_B=2",
            "RP1_HUB75_PAD_SLEW_B=slow",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=slow",
        ]),
        ("bd-4ma-fast", [
            "RP1_HUB75_PAD_DRIVE_B=4",
            "RP1_HUB75_PAD_SLEW_B=fast",
            "RP1_HUB75_PAD_DRIVE_D=4",
            "RP1_HUB75_PAD_SLEW_D=fast",
        ]),
    ],
}
PAD_PROFILE_SEQUENCE_ALIASES = {
    "promotion-ladder": [
        "d-victim-electrical",
        "frontier-dclk-hybrid",
        "bd-victim-electrical",
        "b-victim-electrical",
        "frontier-asymmetric",
        "frontier-bclk-hybrid",
        "frontier-bdclk-hybrid",
    ],
}
EXPECTED_ADDR_EDGE_SHARE = {
    "A": 8 / 15,
    "B": 4 / 15,
    "C": 2 / 15,
    "D": 1 / 15,
}

REMOTE_FPS_RE = re.compile(
    r"per_panel_fps=(?P<per>[0-9.]+) aggregate_fps=(?P<agg>[0-9.]+) "
    r"target_aggregate=(?P<target>[0-9.]+) verdict=(?P<verdict>\w+)"
)
LOGIC_VERDICT_RE = re.compile(
    r"target_verdict=(?P<verdict>\w+) aggregate_fps:(?P<agg>[0-9.]+) "
    r"target:(?P<target>[0-9.]+) clk_high_over_400ns:(?P<high>\S+) "
    r"clk_low_over_400ns:(?P<low>\S+)"
)
LOGIC_CLK_COUNT_RE = re.compile(
    r"clocks_between_lat_non_nominal=expected:(?P<expected>\d+) "
    r"count:(?P<count>\d+) total:(?P<total>\d+)"
)
CONTROL_VERDICT_RE = re.compile(r"control_check=(?P<verdict>\w+)")
CONTROL_ROWS_CHECKED_RE = re.compile(r"rows_checked=(?P<count>\d+)")
CONTROL_BAD_CLOCKS_RE = re.compile(r"rows_bad_clock_count=(?P<count>\d+)")
CONTROL_ADDR_CHATTER_RE = re.compile(
    r"rows_with_addr_change_during_64_clks=(?P<count>\d+)"
)
CONTROL_ADDR_EDGES_RE = re.compile(r"addr_edges_during_64_clks=(?P<count>\d+)")
CONTROL_ADDR_PULSE_LE32_RE = re.compile(r"addr_pulse_edges_le32ns=(?P<count>\d+)")
CONTROL_ADDR_EDGES_BY_SIGNAL_RE = re.compile(
    r"addr_edges_during_64_clks_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_ADDR_SHORT_BY_SIGNAL_RE = re.compile(
    r"addr_pulse_edges_le32ns_by_signal=(?P<signals>[^\n]+)"
)
CONTROL_MIN_LAT_SETUP_RE = re.compile(r"min_lat_to_first_clk_ns=(?P<value>[0-9.]+)")
CONTROL_MIN_ADDR_SETUP_RE = re.compile(r"min_addr_to_first_clk_ns=(?P<value>[0-9.]+)")


def read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def find(pattern: re.Pattern[str], text: str) -> dict[str, str] | None:
    match = pattern.search(text)
    return match.groupdict() if match else None


def parse_signal_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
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


def dominant_signal_metrics(counts: dict[str, int]) -> tuple[str | None, int | None, float | None]:
    if not counts:
        return None, None, None
    total = sum(counts.values())
    if total <= 0:
        return None, 0, 0.0
    signal, count = max(counts.items(), key=lambda item: (item[1], item[0]))
    return signal, count, count / total


def format_dominant(signal: str | None, count: int | None, share: float | None) -> str:
    if signal is None or count is None or share is None:
        return ""
    return f"{signal}:{count}:{share:.3f}"


def dominant_victim_metrics(counts: dict[str, int]) -> tuple[str | None, int | None, float | None, float | None]:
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


def format_victim(signal: str | None, amplification: float | None) -> str:
    if signal is None or amplification is None:
        return ""
    return f"{signal}:{amplification:.3f}x"


def slug_threshold(value: float) -> str:
    return f"{value:.1f}".replace(".", "p") + "v"


def parse_thresholds(text: str) -> list[float]:
    return [float(item.strip()) for item in text.split(",") if item.strip()]


def parse_pad_profile_sequence(text: str) -> list[str]:
    names = [item.strip() for item in text.split(",") if item.strip()]
    if not names:
        raise ValueError("pad profile sequence is empty")
    if len(names) == 1 and names[0] in PAD_PROFILE_SEQUENCE_ALIASES:
        return PAD_PROFILE_SEQUENCE_ALIASES[names[0]]
    unknown = [name for name in names if name not in PAD_PROFILE_VARIANTS]
    if unknown:
        raise ValueError(
            "unknown pad profile(s): " + ", ".join(sorted(dict.fromkeys(unknown)))
        )
    return names


def expand_pad_variants(profile_names: list[str]) -> list[tuple[str, list[str]]]:
    variants: list[tuple[str, list[str]]] = []
    multi_profile = len(profile_names) > 1

    for profile_name in profile_names:
        for label, env in PAD_PROFILE_VARIANTS[profile_name]:
            out_label = f"{profile_name}-{label}" if multi_profile else label
            variants.append((out_label, env))

    return variants


def expand_seed_variants(profile_name: str) -> list[tuple[str, list[str]]]:
    return list(SEED_PROFILE_VARIANTS[profile_name])


def parse_channel_set(item: str) -> tuple[str, str]:
    label, sep, channels = item.partition("=")
    if not sep or not label or not channels:
        raise ValueError(f"invalid channel-set {item!r}, expected label=0,1,2")
    return label, channels


def candidate_short_name(name: str) -> str:
    parts = name.split("-")

    if "ctrlrgbblank" in parts and "blankhold2" in parts:
        return "ctrlrgbblank+hold2-2761"
    if "ctrlrgbblank" in parts and "blankhold1" in parts:
        return "ctrlrgbblank+hold1-2761"
    if "ctrlrgbblank" in parts and "blanklead1" in parts:
        return "ctrlrgbblank+lead1-2761"
    if "ctrlrgbblank" in parts and "oeenable2" in parts:
        return "ctrlrgbblank+oe2-2761"
    if "ctrlrgbblank" in parts and "oeenable1" in parts:
        return "ctrlrgbblank+oe1-2761"
    if "ctrlrgbblank" in parts:
        return "ctrlrgbblank-2761"
    if "blankhold2" in parts:
        return "blankhold2-2761"
    if "blankhold1" in parts:
        return "blankhold1-2761"
    if "blanklead2" in parts:
        return "blanklead2-2761"
    if "blanklead1" in parts:
        return "blanklead1-2761"
    if "oeenable2" in parts:
        return "oeenable2-2761"
    if "oeenable1" in parts:
        return "oeenable1-2761"
    if "rowhold2" in parts:
        return "rowhold2-2761"
    if "rowhold1" in parts:
        return "rowhold1-2761"
    if "rowpad1" in parts:
        return "rowpad1-2761"
    if "clkfast" in parts and "directctrl" in parts:
        return "clkfast-2574"
    if "allslow" in parts:
        return "allslow-2525"
    return name


def parse_measurement(outdir: Path) -> dict[str, object]:
    remote = read_text(outdir / "remote.txt")
    stats = read_text(outdir / "stats.txt")
    control = read_text(outdir / "control.txt")
    remote_fps = find(REMOTE_FPS_RE, remote)
    logic = find(LOGIC_VERDICT_RE, stats)
    logic_clk = find(LOGIC_CLK_COUNT_RE, stats)
    control_verdict = find(CONTROL_VERDICT_RE, control)
    control_rows_checked = find(CONTROL_ROWS_CHECKED_RE, control)
    control_bad_clock = find(CONTROL_BAD_CLOCKS_RE, control)
    control_chatter = find(CONTROL_ADDR_CHATTER_RE, control)
    control_addr_edges = find(CONTROL_ADDR_EDGES_RE, control)
    control_addr_pulse_le32 = find(CONTROL_ADDR_PULSE_LE32_RE, control)
    control_addr_edges_by_signal = find(CONTROL_ADDR_EDGES_BY_SIGNAL_RE, control)
    control_addr_short_by_signal = find(CONTROL_ADDR_SHORT_BY_SIGNAL_RE, control)
    control_min_lat_setup = find(CONTROL_MIN_LAT_SETUP_RE, control)
    control_min_addr_setup = find(CONTROL_MIN_ADDR_SETUP_RE, control)
    control_addr_edges_by_signal_counts = parse_signal_counts(
        control_addr_edges_by_signal["signals"] if control_addr_edges_by_signal else ""
    )
    control_addr_short_by_signal_counts = parse_signal_counts(
        control_addr_short_by_signal["signals"] if control_addr_short_by_signal else ""
    )
    dominant_addr_signal, dominant_addr_count, dominant_addr_share = dominant_signal_metrics(
        control_addr_edges_by_signal_counts
    )
    dominant_short_signal, dominant_short_count, dominant_short_share = dominant_signal_metrics(
        control_addr_short_by_signal_counts
    )
    victim_addr_signal, _, _, victim_addr_amplification = dominant_victim_metrics(
        control_addr_edges_by_signal_counts
    )
    victim_short_signal, _, _, victim_short_amplification = dominant_victim_metrics(
        control_addr_short_by_signal_counts
    )

    return {
        "remote_verdict": remote_fps["verdict"] if remote_fps else None,
        "remote_aggregate_fps": float(remote_fps["agg"]) if remote_fps else None,
        "logic_verdict": logic["verdict"] if logic else None,
        "logic_aggregate_fps": float(logic["agg"]) if logic else None,
        "logic_non_nominal_clk_rows": int(logic_clk["count"]) if logic_clk else None,
        "control_verdict": control_verdict["verdict"] if control_verdict else None,
        "control_rows_checked": int(control_rows_checked["count"]) if control_rows_checked else None,
        "control_bad_clock_rows": int(control_bad_clock["count"]) if control_bad_clock else None,
        "control_addr_chatter_rows": int(control_chatter["count"]) if control_chatter else None,
        "control_addr_edges_during_64_clks": int(control_addr_edges["count"]) if control_addr_edges else None,
        "control_addr_pulse_edges_le32ns": int(control_addr_pulse_le32["count"]) if control_addr_pulse_le32 else None,
        "control_addr_edges_by_signal": control_addr_edges_by_signal["signals"] if control_addr_edges_by_signal else None,
        "control_addr_short_edges_le32ns_by_signal": (
            control_addr_short_by_signal["signals"] if control_addr_short_by_signal else None
        ),
        "control_addr_edges_dominant_signal": dominant_addr_signal,
        "control_addr_edges_dominant_count": dominant_addr_count,
        "control_addr_edges_dominant_share": dominant_addr_share,
        "control_addr_edges_victim_signal": victim_addr_signal,
        "control_addr_edges_victim_amplification": victim_addr_amplification,
        "control_addr_short_edges_dominant_signal": dominant_short_signal,
        "control_addr_short_edges_dominant_count": dominant_short_count,
        "control_addr_short_edges_dominant_share": dominant_short_share,
        "control_addr_short_edges_victim_signal": victim_short_signal,
        "control_addr_short_edges_victim_amplification": victim_short_amplification,
        "control_min_lat_to_first_clk_ns": float(control_min_lat_setup["value"]) if control_min_lat_setup else None,
        "control_min_addr_to_first_clk_ns": float(control_min_addr_setup["value"]) if control_min_addr_setup else None,
    }


def print_table(rows: list[dict[str, object]]) -> None:
    header = (
        "candidate\tpad_variant\tseed_variant\tthreshold\tchannel_set\tchannels\tremote_verdict\t"
        "remote_agg_fps\tlogic_verdict\tlogic_non_nominal_clk_rows\t"
        "control_verdict\tcontrol_rows_checked\tcontrol_bad_clock_rows\t"
        "control_addr_chatter_rows\tcontrol_addr_edges_during_64_clks\t"
        "control_addr_pulse_edges_le32ns\tcontrol_addr_edges_dominant\t"
        "control_addr_edges_victim\tcontrol_addr_short_edges_dominant\t"
        "control_addr_short_edges_victim\tcontrol_min_lat_to_first_clk_ns\t"
        "control_min_addr_to_first_clk_ns\toutdir"
    )
    print(header)
    for row in rows:
        print(
            f"{row['candidate_short']}\t"
            f"{row['pad_variant']}\t"
            f"{row['seed_variant']}\t"
            f"{row['threshold']}\t"
            f"{row['channel_set']}\t"
            f"{row['channels']}\t"
            f"{row['remote_verdict'] or ''}\t"
            f"{row['remote_aggregate_fps'] if row['remote_aggregate_fps'] is not None else ''}\t"
            f"{row['logic_verdict'] or ''}\t"
            f"{row['logic_non_nominal_clk_rows'] if row['logic_non_nominal_clk_rows'] is not None else ''}\t"
            f"{row['control_verdict'] or ''}\t"
            f"{row['control_rows_checked'] if row['control_rows_checked'] is not None else ''}\t"
            f"{row['control_bad_clock_rows'] if row['control_bad_clock_rows'] is not None else ''}\t"
            f"{row['control_addr_chatter_rows'] if row['control_addr_chatter_rows'] is not None else ''}\t"
            f"{row['control_addr_edges_during_64_clks'] if row['control_addr_edges_during_64_clks'] is not None else ''}\t"
            f"{row['control_addr_pulse_edges_le32ns'] if row['control_addr_pulse_edges_le32ns'] is not None else ''}\t"
            f"{format_dominant(row['control_addr_edges_dominant_signal'], row['control_addr_edges_dominant_count'], row['control_addr_edges_dominant_share'])}\t"
            f"{format_victim(row['control_addr_edges_victim_signal'], row['control_addr_edges_victim_amplification'])}\t"
            f"{format_dominant(row['control_addr_short_edges_dominant_signal'], row['control_addr_short_edges_dominant_count'], row['control_addr_short_edges_dominant_share'])}\t"
            f"{format_victim(row['control_addr_short_edges_victim_signal'], row['control_addr_short_edges_victim_amplification'])}\t"
            f"{row['control_min_lat_to_first_clk_ns'] if row['control_min_lat_to_first_clk_ns'] is not None else ''}\t"
            f"{row['control_min_addr_to_first_clk_ns'] if row['control_min_addr_to_first_clk_ns'] is not None else ''}\t"
            f"{row['outdir']}"
        )


def write_tsv(path: Path, rows: list[dict[str, object]]) -> None:
    lines = [
        "candidate\tpad_variant\tseed_variant\tthreshold\tchannel_set\tchannels\tremote_verdict\t"
        "remote_agg_fps\tlogic_verdict\tlogic_non_nominal_clk_rows\t"
        "control_verdict\tcontrol_rows_checked\tcontrol_bad_clock_rows\t"
        "control_addr_chatter_rows\tcontrol_addr_edges_during_64_clks\t"
        "control_addr_pulse_edges_le32ns\tcontrol_addr_edges_dominant\t"
        "control_addr_edges_victim\tcontrol_addr_short_edges_dominant\t"
        "control_addr_short_edges_victim\tcontrol_min_lat_to_first_clk_ns\t"
        "control_min_addr_to_first_clk_ns\toutdir"
    ]
    for row in rows:
        lines.append(
            f"{row['candidate_short']}\t"
            f"{row['pad_variant']}\t"
            f"{row['seed_variant']}\t"
            f"{row['threshold']}\t"
            f"{row['channel_set']}\t"
            f"{row['channels']}\t"
            f"{row['remote_verdict'] or ''}\t"
            f"{row['remote_aggregate_fps'] if row['remote_aggregate_fps'] is not None else ''}\t"
            f"{row['logic_verdict'] or ''}\t"
            f"{row['logic_non_nominal_clk_rows'] if row['logic_non_nominal_clk_rows'] is not None else ''}\t"
            f"{row['control_verdict'] or ''}\t"
            f"{row['control_rows_checked'] if row['control_rows_checked'] is not None else ''}\t"
            f"{row['control_bad_clock_rows'] if row['control_bad_clock_rows'] is not None else ''}\t"
            f"{row['control_addr_chatter_rows'] if row['control_addr_chatter_rows'] is not None else ''}\t"
            f"{row['control_addr_edges_during_64_clks'] if row['control_addr_edges_during_64_clks'] is not None else ''}\t"
            f"{row['control_addr_pulse_edges_le32ns'] if row['control_addr_pulse_edges_le32ns'] is not None else ''}\t"
            f"{format_dominant(row['control_addr_edges_dominant_signal'], row['control_addr_edges_dominant_count'], row['control_addr_edges_dominant_share'])}\t"
            f"{format_victim(row['control_addr_edges_victim_signal'], row['control_addr_edges_victim_amplification'])}\t"
            f"{format_dominant(row['control_addr_short_edges_dominant_signal'], row['control_addr_short_edges_dominant_count'], row['control_addr_short_edges_dominant_share'])}\t"
            f"{format_victim(row['control_addr_short_edges_victim_signal'], row['control_addr_short_edges_victim_amplification'])}\t"
            f"{row['control_min_lat_to_first_clk_ns'] if row['control_min_lat_to_first_clk_ns'] is not None else ''}\t"
            f"{row['control_min_addr_to_first_clk_ns'] if row['control_min_addr_to_first_clk_ns'] is not None else ''}\t"
            f"{row['outdir']}"
        )
    path.write_text("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("outroot")
    parser.add_argument("candidates", nargs="*")
    parser.add_argument(
        "--profile",
        choices=("fast-si", "promotion", "rowhold-frontier", "blankhold-frontier", "blankwindow-frontier", "ctrlrgb-frontier", "ctrlrgb-oeenable-frontier", "ctrlrgb-dclk-frontier", "ctrlrgb-bdclk-frontier"),
        default="fast-si",
        help="default candidate set when no explicit candidates are supplied",
    )
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--remote-dir", default=DEFAULT_REMOTE_DIR)
    parser.add_argument("--run-seconds", type=float, default=5.0)
    parser.add_argument("--capture-seconds", type=float, default=0.005)
    parser.add_argument("--capture-delay", type=float, default=0.5)
    parser.add_argument("--sample-rate", type=int, default=250_000_000)
    parser.add_argument(
        "--thresholds",
        default="1.8,1.2",
        help="comma-separated Saleae thresholds to sweep",
    )
    parser.add_argument(
        "--channel-set",
        action="append",
        default=[],
        help="matrix channel set as label=0,1,2; repeat to add more",
    )
    parser.add_argument(
        "--pad-profile",
        choices=tuple(PAD_PROFILE_VARIANTS),
        default="none",
        help="named RP1 pad drive/slew sweep to apply after worker launch",
    )
    parser.add_argument(
        "--pad-profile-seq",
        help=(
            "comma-separated ordered pad profiles to concatenate into one sweep; "
            "overrides --pad-profile; aliases: "
            + ", ".join(sorted(PAD_PROFILE_SEQUENCE_ALIASES))
        ),
    )
    parser.add_argument(
        "--seed-profile",
        choices=tuple(SEED_PROFILE_VARIANTS),
        default="none",
        help="named content/seed sweep to apply alongside each pad/capture variant",
    )
    parser.add_argument("--wait-timeout", type=float, default=300.0)
    parser.add_argument("--wait-interval", type=float, default=2.0)
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--continue-on-fail", action="store_true")
    parser.add_argument(
        "--remote-env",
        action="append",
        default=[],
        help="environment assignment to pass through to each remote runner",
    )
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    measure_script = script_dir / "rp1_hub75_measure_candidate.py"
    outroot = Path(args.outroot).expanduser().resolve()
    outroot.mkdir(parents=True, exist_ok=True)

    if args.candidates:
        candidates = args.candidates
    elif args.profile == "rowhold-frontier":
        candidates = ROWHOLD_FRONTIER_CANDIDATES
    elif args.profile == "blankhold-frontier":
        candidates = BLANKHOLD_FRONTIER_CANDIDATES
    elif args.profile == "blankwindow-frontier":
        candidates = BLANKWINDOW_FRONTIER_CANDIDATES
    elif args.profile == "ctrlrgb-frontier":
        candidates = CTRLRGB_FRONTIER_CANDIDATES
    elif args.profile == "ctrlrgb-oeenable-frontier":
        candidates = CTRLRGB_OEENABLE_FRONTIER_CANDIDATES
    elif args.profile == "ctrlrgb-dclk-frontier":
        candidates = CTRLRGB_DCLK_FRONTIER_CANDIDATES
    elif args.profile == "ctrlrgb-bdclk-frontier":
        candidates = CTRLRGB_BDCLK_FRONTIER_CANDIDATES
    elif args.profile == "promotion":
        candidates = PROMOTION_CANDIDATES
    else:
        candidates = FAST_SI_CANDIDATES

    thresholds = parse_thresholds(args.thresholds)
    channel_sets = (
        [parse_channel_set(item) for item in args.channel_set]
        if args.channel_set
        else DEFAULT_CHANNEL_SETS
    )
    try:
        pad_profile_names = (
            parse_pad_profile_sequence(args.pad_profile_seq)
            if args.pad_profile_seq
            else [args.pad_profile]
        )
    except ValueError as exc:
        parser.error(str(exc))
    pad_variants = expand_pad_variants(pad_profile_names)
    seed_variants = expand_seed_variants(args.seed_profile)

    rows: list[dict[str, object]] = []
    failures = 0
    total = (
        len(candidates)
        * len(thresholds)
        * len(channel_sets)
        * len(pad_variants)
        * len(seed_variants)
    )
    index = 0
    for candidate in candidates:
        candidate_slug = candidate_short_name(candidate)
        for pad_label, pad_env in pad_variants:
            for seed_label, seed_env in seed_variants:
                for threshold in thresholds:
                    threshold_slug = slug_threshold(threshold)
                    for label, channels in channel_sets:
                        index += 1
                        outdir = outroot / candidate_slug / pad_label
                        if len(seed_variants) > 1 or args.seed_profile != "none":
                            outdir = outdir / seed_label
                        outdir = outdir / f"{threshold_slug}-{label}"
                        cmd = [
                            sys.executable,
                            str(measure_script),
                            candidate,
                            str(outdir),
                            "--target",
                            args.target,
                            "--remote-dir",
                            args.remote_dir,
                            "--run-seconds",
                            str(args.run_seconds),
                            "--capture-seconds",
                            str(args.capture_seconds),
                            "--capture-delay",
                            str(args.capture_delay),
                            "--sample-rate",
                            str(args.sample_rate),
                            "--threshold",
                            str(threshold),
                            "--channels",
                            channels,
                            "--wait-clean",
                            "--wait-timeout",
                            str(args.wait_timeout),
                            "--wait-interval",
                            str(args.wait_interval),
                        ]
                        if args.no_save:
                            cmd.append("--no-save")
                        for item in args.remote_env:
                            cmd.extend(["--remote-env", item])
                        for item in pad_env:
                            cmd.extend(["--remote-env", item])
                        for item in seed_env:
                            cmd.extend(["--remote-env", item])

                        print(
                            "si_matrix_run="
                            f"{index}/{total} candidate={candidate_slug} "
                            f"pad_variant={pad_label} seed_variant={seed_label} "
                            f"threshold={threshold} channel_set={label} "
                            f"channels={channels}",
                            flush=True,
                        )
                        rc = subprocess.run(cmd).returncode
                        if rc:
                            failures += 1
                            print(
                                f"si_matrix_failed candidate={candidate_slug} "
                                f"pad_variant={pad_label} seed_variant={seed_label} "
                                f"threshold={threshold} channel_set={label} rc={rc}",
                                file=sys.stderr,
                            )
                            if not args.continue_on_fail:
                                return rc

                        parsed = parse_measurement(outdir)
                        row = {
                            "candidate": candidate,
                            "candidate_short": candidate_slug,
                            "pad_variant": pad_label,
                            "seed_variant": seed_label,
                            "threshold": threshold,
                            "channel_set": label,
                            "channels": channels,
                            "outdir": str(outdir),
                            **parsed,
                        }
                        rows.append(row)

    print_table(rows)

    json_path = outroot / "si-matrix-summary.json"
    tsv_path = outroot / "si-matrix-summary.tsv"
    write_tsv(tsv_path, rows)
    json_path.write_text(
        json.dumps(
            {
                "schema": "rp1-hub75-si-matrix-v2",
                    "summary": {
                        "runs": len(rows),
                        "failure_count": failures,
                        "thresholds": thresholds,
                        "pad_profile": args.pad_profile,
                        "pad_profile_sequence": pad_profile_names,
                        "seed_profile": args.seed_profile,
                        "seed_variants": [
                            {"label": label, "remote_env": env}
                            for label, env in seed_variants
                        ],
                        "pad_variants": [
                            {"label": label, "remote_env": env}
                            for label, env in pad_variants
                        ],
                    "channel_sets": [
                        {"label": label, "channels": channels}
                        for label, channels in channel_sets
                    ],
                    "candidates": candidates,
                },
                "results": rows,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    print(f"si_matrix_summary_tsv={tsv_path}")
    print(f"si_matrix_summary_json={json_path}")
    print(f"si_matrix_done runs={len(rows)} failures={failures} outroot={outroot}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
