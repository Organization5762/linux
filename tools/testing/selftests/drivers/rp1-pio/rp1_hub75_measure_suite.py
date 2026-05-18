#!/usr/bin/env python3
"""Run an ordered RP1 HUB75 candidate suite across clean power cycles."""

import argparse
import subprocess
import sys
from pathlib import Path


DEFAULT_CANDIDATES = [
    "sram-row64-copy-dsram-bench",
    "sram-row64-copy10-dsram-bench",
    "sram-row64-safe8-dsram-bench",
    "state32-dsramcache-refillplane-fastpad-unroll8-dwell0",
    "state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell0",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell64",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell128",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell192",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell255",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell320",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell340",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell344",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell348",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell352",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell384",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell360",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell504",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell508",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell512",
    "state32-dsramcache-refillplane-fastpad-unroll8-dwell20",
    "state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell20",
    "state32-dsramcache-refillplane-fastpad-unroll8-dwell24",
    "state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell24",
    "state32-rowrefill-fastpad-loop-dwell0",
    "state32-rowrefill-fastpad-loop-dwell20",
    "state32-rowrefill-fastpad-loop-dwell24",
    "state32-tailrefill-fastpad-loop-dwell0",
    "state32-tailrefill-fastpad-loop-dwell20",
    "state32-tailrefill-fastpad-loop-dwell24",
    "state32-tailrefill-regcount-fastpad-loop-dwell0",
    "state32-tailrefill-regcount-fastpad-loop-dwell20",
    "state32-tailrefill-regcount-fastpad-loop-dwell24",
    "state32-tailrefill-batch10-fastpad-loop-dwell0",
    "state32-tailrefill-batch10-fastpad-loop-dwell20",
    "state32-tailrefill-batch10-fastpad-loop-dwell24",
    "state32-tailrefill-stream1-fastpad-loop-dwell0",
    "state32-tailrefill-stream1-fastpad-loop-dwell20",
    "state32-tailrefill-stream1-fastpad-loop-dwell24",
    "state32-tailrefill-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-setclr-fastpad-loop-dwell20",
    "state32-tailrefill-setclr-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-setclr-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch-setclr-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell24",
    "rgb6cache-refillplane-fastpad-unroll8-dwell0",
    "rgb6cache-refillplane-fastpad-unroll8-dwell20",
    "rgb6cache-refillplane-fastpad-unroll8-dwell24",
]

QUICK_1200_CANDIDATES = [
    "sram-row64-safe8-dsram-bench",
    "state32-tailrefill-regcount-fastpad-loop-dwell0",
    "state32-tailrefill-batch10-fastpad-loop-dwell0",
    "state32-tailrefill-stream1-fastpad-loop-dwell0",
    "state32-tailrefill-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch4-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell0",
]

SIGNAL_1200_CANDIDATES = [
    "sram-row64-safe8-dsram-bench",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell0",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell64",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell128",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell192",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell255",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell320",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell340",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell344",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell348",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell352",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell384",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell360",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell504",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell508",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell512",
    "state32-tailrefill-regcount-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch4-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell0",
]

ADDRSETUP_SIGNAL_CANDIDATES = [
    "sram-row64-safe8-dsram-bench",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell0",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell64",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-regcount-dwell32",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-regcount-dwell32",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-addr2slow-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay4-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-copyrgbonly-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5predec-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-clknop-regcount-dwell0",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-copyrgbonly-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay8-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-lat2-clknop-regcount-dwell1-postcopy32",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell0",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell2",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell4",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell8",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell16",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-lat2-clknop-regcount-dwell32",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-forceoe-regcount-dwell64",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-forceoe-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-latguard-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-setctrl-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell508",
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell508",
]

ADDRSETUP_SETCTRL_SIGNAL_CANDIDATES = [
    "sram-row64-safe8-dsram-bench",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop4-setctrl-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell508",
    "state32-dsramcache-copy11plane-clkout-addrsetup-setctrl-regcount-dwell508",
]

RGB6_SPEED_SIGNAL_CANDIDATES = [
    "rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr",
    "rgb6cache-refillplane-fastpad-rowloop-dwell0-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr",
    "rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop7-rgbsetclr",
    "rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop6-rgbsetclr",
    "rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop5-rgbsetclr",
    "rgb6cache-refillplane-fastpad-rowloop-dwell181-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-clkhold1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell181-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop5-rgbsetclr-clkhold1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2",
]

PRECLK_SPEED_SIGNAL_CANDIDATES = [
    "rgb6cache-refillplane-fastpad-rowloop-dwell181-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell150-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell100-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell50-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell25-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell5-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell2-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-expandframe-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat1-addrnop8-rgbsetclr-preclk1",
    "state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk0",
    "state32-copyframe-fastpad-rowloop-dwell1-addr4slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "state32-copyonce-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-expandonce-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop7-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell1-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-explicitclklow",
    "rgb6cache-refillplane-fastpad-rowloop-dwell1-rgbonly-addr4slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-rgb4slow",
    "rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr4slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk2",
    "rgb6cache-refillplane-fastpad-rowloop-dwell0-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
]

HYBRID_SIGNAL_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-regcount-dwell480",
    "state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-copyrgbonly-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop4-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk0-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy2",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy4",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy8",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy16",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy32",
]

CLK_PAD_SIGNAL_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk4fast-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk8fast-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk12fast-lat2-regcount-dwell1",
]

DIRECT_PI_PROMOTION_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
]

ROWHOLD_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1",
    "state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1",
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

BOUNDARY_FRONTIER_CANDIDATES = [
    "state32-dsramcache-copy11plane-copyrgbonly-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop4-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk1-postcopy1",
    "state32-dsramcache-copy11plane-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop0-rgbsetclr-preclk0-postcopy0",
]

DWELL_1200_CANDIDATES = [
    "sram-row64-safe8-dsram-bench",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell0",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell64",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell128",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell192",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell255",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell320",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell340",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell344",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell348",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell352",
    "state32-dsramcache-copy10plane-clkout-regcount-dwell384",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell360",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell480",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell504",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell508",
    "state32-dsramcache-copy11plane-clkout-regcount-dwell512",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch10-setclr-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch4-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch4-setclr-r10-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch4-setclr-r10-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch-setclr-r10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch-setclr-r10-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch-setclr-r10-fastpad-loop-dwell24",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell0",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell20",
    "state32-tailrefill-lowprefetch10-fastpad-loop-dwell24",
]

REDUCED_1200_CANDIDATES = [
    "state32-dsramcache-copy10plane-clkout-regcount-frame6-dwell0",
    "state32-dsramcache-copyplane-copylatclr-clkout-regcount-frame5-dwell0",
    "rgb6-dsramcache-expandplane-clkout-nonop-regcount-frame4-dwell0",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("outroot", help="local directory for per-candidate results")
    parser.add_argument("candidates", nargs="*", help="override candidate list")
    parser.add_argument("--profile", choices=("full", "quick-1200", "signal-1200", "addrsetup-signal", "addrsetup-setctrl-signal", "rgb6-speed-signal", "preclk-speed-signal", "hybrid-signal", "clk-pad-signal", "direct-pi-promotion", "rowhold-frontier", "blankhold-frontier", "blankwindow-frontier", "ctrlrgb-frontier", "ctrlrgb-oeenable-frontier", "boundary-frontier", "dwell-1200", "reduced-1200"),
                        default="full",
                        help="default candidate ordering to use when no candidates are supplied")
    parser.add_argument("--target", default="michael@totem1.local")
    parser.add_argument("--remote-dir", default="/tmp/rp1-hacking/launch_core1")
    parser.add_argument("--run-seconds", type=float, default=5.0)
    parser.add_argument("--capture-seconds", type=float, default=0.005)
    parser.add_argument("--capture-delay", type=float, default=0.5)
    parser.add_argument("--sample-rate", type=int,
                        help="Saleae digital sample rate for each capture")
    parser.add_argument("--threshold", type=float,
                        help="Saleae digital threshold voltage for each capture")
    parser.add_argument("--channels",
                        help="comma-separated Saleae digital channels to capture")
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
    summary_script = script_dir / "rp1_hub75_suite_summary.py"
    outroot = Path(args.outroot)
    outroot.mkdir(parents=True, exist_ok=True)

    if args.candidates:
        candidates = args.candidates
    elif args.profile == "reduced-1200":
        candidates = REDUCED_1200_CANDIDATES
    elif args.profile == "signal-1200":
        candidates = SIGNAL_1200_CANDIDATES
    elif args.profile == "addrsetup-signal":
        candidates = ADDRSETUP_SIGNAL_CANDIDATES
    elif args.profile == "addrsetup-setctrl-signal":
        candidates = ADDRSETUP_SETCTRL_SIGNAL_CANDIDATES
    elif args.profile == "rgb6-speed-signal":
        candidates = RGB6_SPEED_SIGNAL_CANDIDATES
    elif args.profile == "preclk-speed-signal":
        candidates = PRECLK_SPEED_SIGNAL_CANDIDATES
    elif args.profile == "hybrid-signal":
        candidates = HYBRID_SIGNAL_CANDIDATES
    elif args.profile == "clk-pad-signal":
        candidates = CLK_PAD_SIGNAL_CANDIDATES
    elif args.profile == "direct-pi-promotion":
        candidates = DIRECT_PI_PROMOTION_CANDIDATES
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
    elif args.profile == "boundary-frontier":
        candidates = BOUNDARY_FRONTIER_CANDIDATES
    elif args.profile == "dwell-1200":
        candidates = DWELL_1200_CANDIDATES
    elif args.profile == "quick-1200":
        candidates = QUICK_1200_CANDIDATES
    else:
        candidates = DEFAULT_CANDIDATES
    failures = 0
    for idx, candidate in enumerate(candidates, 1):
        outdir = outroot / f"{idx:02d}-{candidate}"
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
            "--wait-clean",
            "--wait-timeout",
            str(args.wait_timeout),
            "--wait-interval",
            str(args.wait_interval),
        ]
        if args.no_save:
            cmd.append("--no-save")
        if args.sample_rate:
            cmd.extend(["--sample-rate", str(args.sample_rate)])
        if args.threshold is not None:
            cmd.extend(["--threshold", str(args.threshold)])
        if args.channels:
            cmd.extend(["--channels", args.channels])
        for item in args.remote_env:
            cmd.extend(["--remote-env", item])

        print(f"suite_candidate={idx}/{len(candidates)} name={candidate}", flush=True)
        rc = subprocess.run(cmd).returncode
        if rc:
            failures += 1
            print(f"suite_candidate_failed name={candidate} rc={rc}", file=sys.stderr)
            if not args.continue_on_fail:
                return rc

    if failures:
        print(f"suite_failures={failures}", file=sys.stderr)
        return 1
    subprocess.run([sys.executable, str(summary_script), str(outroot)], text=True)
    recommend_script = script_dir / "rp1_hub75_recommend.py"
    if recommend_script.exists():
        subprocess.run([sys.executable, str(recommend_script), str(outroot)], text=True)
    print(f"suite_done candidates={len(candidates)} outroot={outroot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
