.. SPDX-License-Identifier: GPL-2.0

===================
RP1 HUB75 research
===================

Goal
====

The working target is 1200 Hz aggregate refresh for four 64x64 HUB75 panels.
The viable interpretation is four panels driven in parallel at 300 Hz each,
sharing CLK/LAT/OE/address timing while carrying independent RGB data.

Current findings
================

Source-backed hardware constraints:

* The official RP1 documentation describes RP1 as a PCIe 2.0 x4 I/O
  controller with two Cortex-M3 processors, local tightly-coupled memories, an
  8-channel DMA controller and 64 KiB of shared SRAM.
* The RP1 peripheral datasheet maps the processor view of shared SRAM at
  ``0x20000000``, local ISRAM at ``0x10000000``, local DSRAM at
  ``0x10002000``, and processor-local AHB peripherals at ``0xf0000000``.
* The same datasheet says the shared SRAM is accessible by the AP and RP1 bus
  masters, and documents 128-bit interconnect data width with 16-beat naturally
  aligned bursts matching 256-byte PCIe packets.  That supports aligned
  row-plane buffers and local DSRAM refill, not per-pixel host writes.
* Public Raspberry Pi forum guidance warns that current RP1 firmware expects
  access to the entire shared SRAM and that arbitrary modification can have
  serious side effects.  So the production path must reserve a formal window;
  hardcoded ``0xc000`` remains prototype-only.
* The same datasheet documents RIO SET/CLEAR/XOR aliases and calls out PCIe
  write/read latency for host-driven RIO, which is why the host must not be in
  the per-pixel pin loop.
* The ``rp1-hacking`` reference documents launching RP1 core1 at
  ``0x20008000`` and notes that RP1-local RIO banks are reachable at
  ``0xf0004000``, ``0xf0008000`` and ``0xf000c000``.  The current payloads use
  the first of these private banks.

Public references checked on 2026-04-27:

* Raspberry Pi RP1 overview:
  ``https://www.raspberrypi.com/documentation/computers/io-controllers.html``
* Raspberry Pi RP1 peripherals datasheet:
  ``https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf``
* Raspberry Pi forum warning about RP1 firmware shared-SRAM ownership:
  ``https://forums.raspberrypi.com/viewtopic.php?t=363644``
* Raspberry Pi forum notes on BCM2712-visible RP1 SRAM mapping:
  ``https://forums.raspberrypi.com/viewtopic.php?t=368402``

The direct core1/RIO path is useful as a pin-toggle ceiling measurement, but it
is not the final transport shape.  The best measured direct frame-shaped loop
is about 7.73 MHz CLK for a 64-column, 32-row-pair, 11-bitplane scan.  That is
enough for a 300 Hz shared scan:

* clocks per frame: 64 * 32 * 11 = 22,528
* 300 Hz required CLK: 6.758 MHz
* 1200 Hz serial required CLK: 27.034 MHz

So a literal single serial chain at 1200 Hz is not on path.  Four parallel
panels at 300 Hz is on path if the RGB transport is compact.

The active implementation path is a custom RP1 core1 entrypoint that reads a
known shared-SRAM window and drives the HUB75 pins directly through private
``PROC_RIO`` writes.  Linux is only the SRAM producer.  The RP1 PIO controller
is kept out of the hot path because repeated testing showed the controller path
is not trustworthy enough under this load.

For this project, "no PIO" means no PIO state machines, no PIO TX FIFO, no
PIOLib transfer path, and no hybrid timing split in the display runtime.  Any
current use of ``/dev/pio0`` is only a prototype launch trampoline inherited
from the hacking setup.  It is not part of the display transport, and the stable
path must replace it with a firmware/EEPROM launch or service hook that starts
core1 directly and exposes a reserved SRAM window.

Historical PIO-assisted measurements are retained only as dead-end timing
references.  They must not guide the implementation path.  A
direct RP1-private PIO smoke test can generate GPIO17 clock pulses far above
the HUB75 target: a two-instruction ``set pins, 1`` / ``set pins, 0`` loop
measured about 100 MHz on GPIO17 with ``CLKDIV=1``.  That proves the pad can
move quickly, but it is not the product path.

The best historical PIO-token candidate was
``rp1_core1_pio_token_sram_proxy.s``:

* core1 reads a 64-entry output table from shared SRAM,
* core1 writes scattered data/control pins through private ``PROC_RIO``,
* core1 writes one token to PIO TXF0,
* a custom PIO SM emits exactly one GPIO17 clock pulse per token.

Measured on the wired Logic channels at 250 MS/s:

* median CLK rise-to-rise period while shifting: 72 ns, 13.89 MHz
* CLK high width: 8/12/12 ns min/median/max
* 64 clocks between LAT pulses, consistently
* LAT rises 20-24 ns after the previous CLK rising edge
* LAT high width: 32-36 ns
* next row's first CLK rises 492-496 ns after LAT rises
* A/B proxy data setup before CLK rise: at least 48 ns

That gives a measured 64-clock group period of about 6.85 us including the row
transition.  For a 64-column, 32-row-pair, 11-plane scan this is about 2.41 ms
of shift time, or roughly 414 Hz per panel when four panels share the scan.
The remaining frame budget to hit 300 Hz per panel is therefore about 0.92 ms
for OE dwell and any extra row-plane bookkeeping.

A more realistic generated-control candidate, ``rp1_core1_pio_token_sram_rowctl.s``,
keeps A/B/C/D stable as row address, emits LAT/OE once per row, and ORs the
generated address word into each SRAM RGB word before writing RIO.  That measured
64 clocks every about 9.50 us, or only about 6.74 MHz effective row-clock rate.
This is too close to the 6.758 MHz shift-only requirement and leaves effectively
no useful dwell budget.

The better measured split is ``rp1_core1_pio_token_sram_splitbank.s``:

* GPIO17 is custom-PIO CLK,
* LAT/OE/A/B/C/D are SYS_RIO and change once per row,
* RGB pins are PROC_RIO and change once per pixel from SRAM.

Because RGB and control pins use different RIO producers, the per-pixel store no
longer needs to include row address bits.  That measured:

* median CLK rise-to-rise while shifting: 72 ns, 13.89 MHz
* 64 clocks between LAT pulses, consistently
* LAT/OE row group period: about 7.244 us
* effective row-clock rate including LAT/OE/address: about 8.84 MHz
* LAT rises 52-56 ns after the previous CLK rising edge
* next row's first CLK rises 452-612 ns after LAT rises

This PIO-assisted path is not the implementation target.

No-PIO direct-RIO candidates
============================

The active direction is RP1 core1 reading SRAM and driving GPIO only through
RIO/PROC_RIO.  The useful measured candidates are:

``rp1_core1_sram_splitrio_setclr.s``
  RGB is written to ``PROC_RIO_OUT`` from SRAM, while CLK is explicitly driven
  through ``SYS_RIO_SET`` and ``SYS_RIO_CLEAR``.  This fixes the clock-high idle
  problem, but measures only about 5.57 MHz effective row-clock rate:
  64 clocks every about 11.48 us.

``rp1_core1_sram_rio_highlow_pairs.s``
  SRAM contains precomputed high/low ``SYS_RIO_OUT`` pairs.  This gives clean
  44 ns high and 44 ns low in-burst clock pulses, but doubles the pixel SRAM
  reads and measures only about 5.96 MHz effective row-clock rate:
  64 clocks every about 10.66 us.

``rp1_core1_sram_rio_lowxorclr.s``
  SRAM contains one packed low/data word per pixel.  Core1 writes that word,
  XORs CLK high, then XORs CLK low.  This keeps one SRAM word per pixel and
  avoids leaving CLK high across refill gaps, but the extra RIO store still
  measures only about 5.59 MHz effective row-clock rate:
  64 clocks every about 11.44 us.

``rp1_core1_sram_procrio_lowxorclr.s``
  The same one-word data + XOR high + XOR low structure, but using the
  RP1-private ``PROC_RIO`` bank for all wired pins.  This is much faster than
  the public ``SYS_RIO`` version and measures about 6.76 MHz effective
  row-clock rate: 64 clocks every about 9.464 us.  That is barely above the
  6.758 MHz shift-only requirement for 300 Hz per panel at 64x64 PWM11, but it
  leaves effectively no dwell margin.

``rp1_core1_sram_procrio_batchclr.s``
  SRAM still contains one packed low/data word per pixel.  Core1 writes the
  data word and XORs CLK high for every pixel.  Instead of XORing CLK low after
  every pixel, it relies on the next pixel's low/data word to create the normal
  falling edge, and emits an explicit XOR-low only at SRAM refill boundaries.
  This keeps the long refill gaps low without paying a third store on every
  pixel.  This is the current best no-PIO direct-SRAM candidate:

  * median in-burst CLK period: 72 ns, about 13.89 MHz
  * row group period: about 7.436 us for 64 clocks
  * effective row-clock rate including row tail: about 8.61 MHz
  * CLK high width: 32/36/192 ns min/median/max
  * CLK low width: 32/36/1080 ns min/median/max
  * LAT spacing: exactly 64 clocks

This puts PWM11 shift time at about 2.62 ms for 64 * 32 * 11 clocks.  A 300 Hz
frame is 3.33 ms, so this candidate leaves roughly 0.72 ms for OE dwell and
remaining bookkeeping.  It is now the direct-SRAM path closest to the 1200 Hz
aggregate goal.

OE dwell sweep
==============

The batch-clear loop now has a disabled ``DWELL_ITERS`` hook after OE is enabled
at the end of each row-plane.  Temporary builds with that constant changed
measured:

.. list-table::
   :header-rows: 1

   * - ``DWELL_ITERS``
     - row-plane time
     - PWM11 frame time
     - 300 Hz frame slack
     - aggregate rate for 4 panels
   * - 0
     - 7.436 us
     - 2.617 ms
     - 0.716 ms
     - 1528 Hz
   * - 8
     - 7.996 us
     - 2.815 ms
     - 0.519 ms
     - 1421 Hz
   * - 16
     - 8.556 us
     - 3.012 ms
     - 0.322 ms
     - 1328 Hz
   * - 24
     - 9.116 us
     - 3.209 ms
     - 0.125 ms
     - 1247 Hz
   * - 28
     - 9.396 us
     - 3.307 ms
     - 0.026 ms
     - 1209 Hz
   * - 32
     - 9.676 us
     - 3.406 ms
     - -0.073 ms
     - 1174 Hz

``DWELL_ITERS=28`` is the near-limit PWM11 timing point and still clears the
1200 Hz aggregate target, but it is too tight for a real product loop.
``DWELL_ITERS=24`` is a more realistic next target: it still estimates around
1247 Hz aggregate and leaves about 125 us per frame for bookkeeping jitter.

External SRAM row table
=======================

``rp1_core1_sram_procrio_extrows_batchclr.s`` moves the row table out of the
payload image and reads it from a fixed shared-SRAM framebuffer window at
``0x2000c000``.  ``rp1_hub75_seed_rows`` seeds that window from Linux with
32 rows * 68 words per row.  This validates the real transport shape better
than the inline row-table tests:

* code/payload: ``0x20008000``
* framebuffer row table: ``0x2000c000``
* row table size: 8,704 bytes
* hot path still uses private ``PROC_RIO`` batch-clear timing

Measured external-row results:

.. list-table::
   :header-rows: 1

   * - ``DWELL_ITERS``
     - row-plane time
     - PWM11 frame time
     - 300 Hz frame slack
     - aggregate rate for 4 panels
   * - 0
     - 7.404 us
     - 2.606 ms
     - 0.727 ms
     - 1535 Hz
   * - 16
     - 9.052 us
     - 3.186 ms
     - 0.147 ms
     - 1255 Hz
   * - 18
     - 9.260 us
     - 3.260 ms
     - 0.074 ms
     - 1227 Hz
   * - 24
     - counter: 312 Hz
     - 3.205 ms
     - 0.128 ms
     - 1248 Hz
   * - 28
     - counter: 303 Hz
     - 3.300 ms
     - 0.033 ms
     - 1212 Hz
   * - 29
     - counter: 301 Hz
     - 3.325 ms
     - 0.009 ms
     - 1203 Hz
   * - 20
     - 9.472 us
     - 3.334 ms
     - -0.001 ms
     - 1200 Hz
   * - 30
     - counter: 298 Hz
     - 3.352 ms
     - -0.019 ms
     - 1193 Hz

The current real-SRAM operating point should be ``DWELL_ITERS=28``.  A full
11-plane frame worker measured about 303 frames/s per panel, or about 1212 Hz
aggregate for four panels.  ``DWELL_ITERS=29`` technically still clears the
target at about 300.8 frames/s, but the margin is only about 9 us/frame.
``DWELL_ITERS=30`` misses.

The full-frame counter payload is
``rp1_core1_sram_procrio_extrows_frame11_dwell18.s``.  It loops 11 planes over
the external row table and increments ``0x20008ff0`` once per complete frame.
Measured with ``rp1_sram_counter``:

* ``DWELL_ITERS=18``: about 327 frames/s per panel, 1310 Hz aggregate
* ``DWELL_ITERS=24``: about 312 frames/s per panel, 1248 Hz aggregate
* ``DWELL_ITERS=28``: about 303 frames/s per panel, 1212 Hz aggregate
* ``DWELL_ITERS=29``: about 301 frames/s per panel, 1203 Hz aggregate
* ``DWELL_ITERS=30``: about 298 frames/s per panel, 1193 Hz aggregate

SRAM producer budget
====================

``rp1_sram_write_bench`` writes already-built host data into the shared-SRAM
BAR window.  It is the transfer-only ceiling benchmark; it does not rebuild the
row-plane inside the timed loop.  The default is an 8 KiB write to the
prototype-safe ``0xc000`` window, matching one ``STATE32`` row-plane.

On ``totem1``, one-second transfer-only runs against ``0xc000`` measured:

.. list-table::
   :header-rows: 1

   * - bytes
     - method
     - MiB/s
     - MB/s
   * - 6,144
     - ``word32``
     - 79.3
     - 83.1
   * - 6,144
     - ``memcpy``
     - 308.8
     - 323.8
   * - 8,192
     - ``word32``
     - 81.8
     - 85.8
   * - 8,192
     - ``memcpy``
     - 312.5
     - 327.7
   * - 8,704
     - ``word32``
     - 81.6
     - 85.6
   * - 8,704
     - ``memcpy``
     - 311.0
     - 326.1

The ``word32`` result is the conservative one-word-at-a-time publish cost.  The
``memcpy`` result is the host-side ceiling for already-packed contiguous blocks.
Both are well above the four-panel 300 Hz input requirement; the display limit
remains the RP1-side scan/refill loop.

Use repeated passes for new measurements so cold first-pass effects do not
dominate the result:

.. code-block:: sh

   sudo ./rp1_sram_write_bench --offset 0xc000 --bytes 8192 \
       --seconds 0.5 --passes 3 --method word32
   sudo ./rp1_sram_write_bench --offset 0xc000 --bytes 8192 \
       --seconds 0.5 --passes 3 --method memcpy

By default the tool refuses to write outside ``0xc000..0xefff``.  Set
``RP1_HUB75_ALLOW_UNSAFE_SRAM_BENCH=1`` only on a manually power-cycled
owned-device test boot when intentionally probing other SRAM regions.

``rp1_hub75_sram_publish_bench`` measures the same bandwidth in row-plane units
while generating realistic 32-row HUB75 row-plane tables in the host loop.  It
accepts a final stream mode argument: ``rio32``, ``rgbmask``, ``state32``,
``rgb6byte`` or ``rgb6packed``.  With the candidate safe table window at
``0xc000`` the original ``rio32`` mode measured:

* row-plane size: 8,704 bytes
* row-plane publish rate: about 19,840 row-planes/s
* write bandwidth: about 164.7 MiB/s
* equivalent PWM11 panel rate: about 1,804 frames/s
* equivalent four-panel aggregate rate: about 7,215 Hz

That is enough for a row-plane ring:

* row-plane buffer: 32 rows * 68 words = 8,704 bytes
* PWM11 row-plane updates at 300 Hz: 11 * 300 = 3,300 buffers/s
* preexpanded row-plane traffic: about 27.4 MiB/s
* measured host-to-SRAM write margin: about 6x

The compact candidates should be measured after a clean power cycle with:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   sudo ./rp1_hub75_sram_publish_bench 0xc000 2.0 11 4 rgbmask
   sudo ./rp1_hub75_sram_publish_bench 0xc000 2.0 11 4 state32
   sudo ./rp1_hub75_sram_publish_bench 0xc000 2.0 11 4 rgb6byte
   sudo ./rp1_hub75_sram_publish_bench 0xc000 2.0 11 4 rgb6packed

These tests write only the same ``0xc000`` SRAM data window used by the current
payloads.  They should not be used to validate arbitrary SRAM regions until the
firmware-reserved window is known.

On ``totem1``, one-second producer-only runs against ``0xc000`` measured:

* ``rio32``: 8,704 bytes/row-plane, 164.4 MiB/s, 1,800.7 fps/panel
* ``rgbmask``: 8,192 bytes/row-plane, 138.5 MiB/s, 1,612.1 fps/panel
* ``state32``: 8,192 bytes/row-plane, 74.6 MiB/s, 868.0 fps/panel
* ``rgb6byte`` with four-panel-equivalent payload: 8,192 bytes/row-plane,
  47.4 MiB/s, 551.4 fps/panel
* ``rgb6packed`` with four-panel-equivalent payload: 6,144 bytes/row-plane,
  40.8 MiB/s, 632.5 fps/panel

The compact packed generator is CPU-heavier on the Linux side, so its measured
MiB/s is lower than the larger ``STATE32`` format.  It still clears the 300
Hz/panel, four-panel-equivalent target with about 2.1x measured stream margin
against the 19.3 MiB/s packed-RGB requirement.  This keeps the current bottleneck
on the RP1-side scan/refill loop, not on host publication into shared SRAM.

``rp1_core1_sram_readbench_isram.s`` measures RP1 core1 shared-SRAM read
bandwidth directly.  It runs from local ISRAM, repeatedly reads one 8 KiB
``RGBMASK32`` row-plane from ``0x2000c000``, and increments ``0x80f4`` once per
row-plane.  After a clean power cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   ./rp1_hub75_run_candidate.sh sram-readbench-isram 5.0

The throughput is:

.. code-block:: text

   MiB/s = counter_delta * 8192 / seconds / 1048576

This benchmark does not touch GPIOs.  If it is far above the 25.8 MiB/s
``RGBMASK32`` requirement, the remaining limit is RIO store cadence or control
generation, not SRAM read bandwidth.

``rp1_core1_sram_copy_to_dsram_bench.s`` measures the row-plane refill primitive
used by the local-cache product path.  It runs from local ISRAM and repeatedly
copies 8 KiB from shared SRAM at ``0x2000c000`` into local DSRAM at
``0x10002000``.  It increments ``0x80f4`` once per 8 KiB copied and does not
touch GPIOs:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   ./rp1_hub75_run_candidate.sh sram-copy-dsram-bench 5.0

The runner passes ``bytes_per_tick=8192`` so the output prints MiB/s directly.
It also passes ``ticks_per_frame=11`` and ``panels=4`` so the output prints a
1200 Hz aggregate pass/fail verdict directly.  For the product path, the useful
conversion is still:

.. code-block:: text

   refill_time_per_plane_us = 8192 / MiB_s
                              * 1000000 / 1048576
   refill_time_per_frame_us = refill_time_per_plane_us * 11

This isolates whether the per-plane refill variants are missing the target
because the copy itself consumes too much frame budget, or because the
subsequent RIO scan loop is still the limiter.

``rp1_core1_sram_copy_row64_to_dsram_bench.s``,
``rp1_core1_sram_copy_row64_to_dsram_copy10_bench.s`` and
``rp1_core1_sram_copy_row64_to_dsram_safe8_bench.s`` measure the same refill
problem at row granularity.  Each tick copies one 64-column ``STATE32`` row,
or 256 bytes, from shared SRAM into local DSRAM.  The normal version uses
8-word copy batches, the copy10 version uses six 10-word batches plus a 4-word
tail, and the safe8 version uses eight 8-word batches with the same register
set as the tail-refill display worker:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   ./rp1_hub75_run_candidate.sh sram-row64-copy-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh sram-row64-copy10-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh sram-row64-safe8-dsram-bench 5.0

The runner passes ``bytes_per_tick=256`` and ``ticks_per_frame=352``.  The
derived frame verdict answers a different question from the 8 KiB copy bench:
whether a future worker can distribute refill into row-tail/OE time rather
than paying one full-plane copy gap.  At 300 Hz/panel, the practical budget is
about 1.19 us of non-shift time per row-plane, so a row-copy rate below about
840 krows/s cannot be fully hidden inside the current dwell budget.

``rp1_core1_rgb6_to_dsram_expand_bench.s`` measures the compact-transport
alternative.  It reads a 2 KiB RGB6-byte row-plane from shared SRAM at
``0x2000c000`` and expands it into the same 8 KiB local-DSRAM ``STATE32`` cache.
It ticks once per row-plane expanded and does not touch GPIOs:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   ./rp1_hub75_run_candidate.sh rgb6-expand-dsram-bench 5.0

The runner passes ``bytes_per_tick=2048`` so the MiB/s number is source shared
SRAM traffic.  It also prints per-panel FPS and four-panel aggregate FPS using
11 row-plane ticks per frame.  The counter rate is the key value: if RGB6
expansion produces more row-planes/s than raw 8 KiB copy, compact shared
transport should replace ``STATE32`` in the ring.  If it is slower, keep
``STATE32`` and spend effort on overlapping or reducing refill frequency.

``rp1_hub75_measure_candidate.py`` now runs
``rp1_hub75_result_summary.py`` after a successful Saleae capture.  The summary
combines:

* the core1-side counter verdict from ``remote.txt``,
* optional shared-SRAM bandwidth from ``bytes_per_tick``,
* the Logic-derived FPS and long-clock-gap verdict from ``stats.txt``,
* in-row CLK rise-period counters that exclude LAT/OE row-tail gaps.

For GPIO-driving candidates, both paths must pass: the core1 counter proves
the worker loop reached the target cadence, while the Logic verdict proves the
actual wired HUB75 signals remained at or above the 1200 Hz aggregate target
without excessive >400 ns CLK high/low gaps.  For memory-only candidates,
``logic_timing=missing`` is expected.  The ``logic_in_row_clk`` line is the
first place to look when tuning the hot loop: nonzero >400 ns in-row rise
periods mean the pixel shifter itself is stalling, while only row-tail long
periods point at LAT/OE/address sequencing or dwell budget.

``rp1_core1_rgb6cache_refillplane_fastpad_unroll8_frame11_dwell24.s``
``rp1_core1_rgb6cache_refillplane_fastpad_unroll8_frame11_dwell20.s``
``rp1_core1_rgb6cache_refillplane_fastpad_unroll8_frame11_dwell0.s``
  Compact transport end-to-end candidates.  Before every PWM plane, the worker
  reads the 2 KiB RGB6 row-plane from shared SRAM, expands it into the 8 KiB
  local-DSRAM ``STATE32`` cache, then scans from local DSRAM with the same
  fast-pad unroll8 ``PROC_RIO`` loop.  The binaries are 6,680 bytes for
  dwell20/dwell24 and 6,632 bytes for dwell0, so they still fit below the
  ``0x10002000`` DSRAM cache boundary.  Compare these directly against
  ``state32-dsramcache-refillplane-fastpad-unroll8-*``:

  * If RGB6 wins, the shared-SRAM ring should carry compact RGB6 and expand on
    RP1 core1.
  * If STATE32 wins, host-side pre-expanded row-planes are cheaper despite the
    4x larger shared-SRAM payload.

``rp1_core1_sram_procrio_state32_dsramcache_refillplane_copy10_fastpad_unroll8_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_dsramcache_refillplane_copy10_fastpad_unroll8_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_dsramcache_refillplane_copy10_fastpad_unroll8_frame11_dwell0.s``
  Same product-cost ``STATE32`` refill path as
  ``state32-dsramcache-refillplane-fastpad-unroll8-*``, but the refill copy
  uses 10-word ``ldmia/stmia`` batches plus an 8-word tail instead of 256
  8-word batches.  This reduces copy-loop branch overhead while preserving the
  same shared-SRAM format, local-DSRAM cache address, and GPIO scan loop.  The
  built binaries are 5,172 bytes for dwell0 and 5,220 bytes for dwell20/24, so
  they still fit below the ``0x10002000`` DSRAM cache boundary.  Compare
  copy10 dwell0 against the normal refillplane dwell0 first; if it only moves
  the result a few percent, the remaining target gap is in RIO sequencing, not
  shared-SRAM refill-loop overhead.

``rp1_core1_sram_procrio_state32_rowrefill_fastpad_loop_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_rowrefill_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_rowrefill_fastpad_loop_frame11_dwell0.s``
  A product-shaped row-refill candidate.  Instead of copying the whole 8 KiB
  row-plane before each PWM plane, it copies one 256-byte row from shared SRAM
  into local DSRAM, scans that local row through ``PROC_RIO``, then advances to
  the next row.  The worker is looped rather than fully row-unrolled, so the
  copied local-ISRAM image is only about 1 KiB and stays well below the
  ``0x10002000`` DSRAM row cache.  If the row64 copy benchmarks clear the
  840 krows/s hide threshold but this candidate still misses, the extra row
  loop bookkeeping or RIO scan cadence is the limit.  If this candidate passes,
  the stable worker should use row-granular refill from the shared-SRAM ring
  instead of full-plane refill gaps.

``rp1_core1_sram_procrio_state32_tailrefill_fastpad_loop_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_tailrefill_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_fastpad_loop_frame11_dwell0.s``
  The row-granular refill path, but scheduled in the useful row tail.  The
  worker preloads row 0, shifts it, latches it, enables OE, then copies the next
  256-byte row from shared SRAM into local DSRAM while the just-latched row is
  being displayed.  This is closer to the intended stable timing strategy than
  ``rowrefill``, which copies before the row scan.  In Logic stats, this should
  move refill gaps out of in-row CLK timing and into row-tail time.  If
  ``tailrefill-dwell0`` clears the 1200 Hz aggregate target with clean in-row
  CLK gaps, the next task is brightness/PWM dwell allocation rather than SRAM
  refill plumbing.

``rp1_core1_sram_procrio_state32_tailrefill_regcount_fastpad_loop_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_tailrefill_regcount_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_regcount_fastpad_loop_frame11_dwell0.s``
  The same tail-refill schedule, but it saves the PWM plane counter once per
  plane and uses ``r7`` as the 31-row countdown while copying the next row
  during OE-active tail time.  This removes the per-row ``ROW_CACHE_COUNT``
  load/store/compare sequence from the looped tail-refill worker.  The built
  binaries are about 1.8 KiB, still well below the local DSRAM row cache.  This
  is the preferred tail-refill timing candidate if the register-count change
  improves Logic's in-row gap counts or aggregate frame rate.

``rp1_core1_sram_procrio_state32_tailrefill_batch10_fastpad_loop_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_tailrefill_batch10_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_batch10_fastpad_loop_frame11_dwell0.s``
  Tail-refill with the 10-word ``STATE32`` pixel scan.  This keeps the
  memory-backed row counter because the 10-word pixel batch uses ``r7`` as a
  pixel register.  The point is to reduce the number of in-row CLK-low refill
  guard points from eight per 64-column row to seven.  Compare this directly
  against ``tailrefill-regcount``: if batch10 has better in-row gap stats but
  similar or worse aggregate frame rate, the next optimization target is a
  register-preserving 9/10-word scan shape; if regcount wins, row bookkeeping is
  still more expensive than the extra in-row refill break.

A full preexpanded 64x64 PWM11 frame would be 8,704 * 11 = 95,744 bytes, which
does not fit in a single 64 KiB SRAM window.  The stable design should therefore
use a ring of row-plane buffers, not a whole-frame buffer.  The worker consumes
one row-plane buffer repeatedly for its 32 rows, while Linux writes future
row-plane buffers into free ring slots.

Ring prototype
==============

``rp1_core1_sram_procrio_ring2_frame11_dwell28.s`` is the next prototype.  It
uses two 8,704-byte row-plane slots and alternates slots by plane number while
running the full 11-plane frame loop.  The intended safe-ish prototype layout is:

* payload: ``0x20008000``
* frame counter: ``0x20008ff0``
* ring slot 0: ``0x2000b000``
* ring slot 1: ``0x2000d200``
* spare/control space: ``0x2000f400`` to ``0x2000ffff``

Do not seed ring slots in low shared SRAM.  A test that wrote two slots starting
at ``0x20002000`` disturbed the current firmware enough that the READ_HW hook
stopped triggering.  On this prototype firmware that requires a manual power
cycle to recover.

``rp1_core1_sram_procrio_ring2_unrolled_frame11_dwell28.s`` is the preferred
validation target in principle.  It keeps the same two-slot ring layout but
unrolls all 32 rows inside each plane so the hot path no longer pushes and pops
row counters once per row.  However, the fully-unrolled binary is about 20 KiB,
so loading it at ``0x20008000`` overlaps ring slot 0 at ``0x2000b000``.  Do not
use it with the two-slot high-SRAM layout.

``rp1_core1_sram_procrio_ring2_unroll16_frame11_dwell28.s`` is the current
validation target.  It processes one 16-row unrolled block twice per plane.  The
binary is 10,080 bytes (``0x2760``), ending at about ``0x2000a760``.  Its status,
counter and start gate live in the payload header area before ``.org 0x100``, so
they do not overwrite executable code:

* status word: ``0x200080f0``
* frame counter: ``0x200080f4``
* control word: ``0x200080f8``
* start magic: ``0x48553537`` (``HU57``)

It now uses the previously measured-safe external row table window at
``0x2000c000..0x2000e200`` instead of the experimental two-slot high-SRAM ring.
This is required because the prototype SRAM window is not formally reserved.
Seeding the two high-SRAM slots before launching can corrupt the current RP1
firmware mailbox state and make ``rp1-pio`` stop probing until a power cycle.

The compact ``ring2`` payload remains useful as a fallback because it is only
about 1 KiB.

The unrolled ring worker is ready for validation after power cycling:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1
   sudo ./core1_test_730_safe rp1_core1_sram_procrio_ring2_unroll16_frame11_dwell28.bin
   sudo ./rp1_hub75_seed_rows 0xc000 1 8704
   sudo ./rp1_sram_poke32 0x80f8 0x48553537
   sudo ./rp1_sram_counter 0x80f4 5.0

The next route toward 1200 Hz aggregate is therefore:

* keep the private ``PROC_RIO`` batch-clear timing structure,
* use the external shared-SRAM row-table path as the baseline,
* validate the half-unrolled worker against the known-safe ``0xc000`` row table,
* return to a row-plane SRAM ring only after finding or reserving a safe window,
* use ``DWELL_ITERS=28`` as the practical PWM11 target and ``29`` only as an
  edge measurement,
* measure the cost of host-side row-plane generation into the SRAM ring.

Prototype launch-hook status
============================

This section is only about how the current personal-device prototype starts
core1.  It is not an endorsement of using PIO for the runtime display path.
The runtime display path remains shared SRAM plus core1 ``PROC_RIO`` only.

The timing payload is no longer the immediate blocker.  The current booted RP1
state does not reliably enter the adapted READ_HW hook:

* RP1 firmware hash in ``dmesg``: ``23fca1cd776798b50bd3e640ecb242215778e7f8``
* bootloader version from ``vcgencmd bootloader_version``:
  ``2226a853bb9f5fd80392e3a4a89e457aeca88008``
* READ_HW handler word at ``0x20000730`` still matches ``0xf47f2908``
* READ_HW branch patch for ``0x20000730 -> 0x20007000`` is ``0xbc66f006``
* PIO_SM_RESTART handler word at ``0x200005fc`` is ``0xd1d02902``
* PIO_SM_RESTART branch patch for ``0x200005fc -> 0x20007000`` is
  ``0xbd00f006``

``rp1_sram_dump`` can dump the live 64 KiB SRAM BAR window for disassembly.
``rp1_pio_read_hw`` and ``rp1_pio_ioctl_diag`` print raw ioctl return values;
on the current boot they show PIO firmware operations returning packed firmware
error codes such as ``0x80200008`` rather than normal Linux ``errno`` values.
Those diagnostics are for finding a harmless one-time trampoline only; they
must not become part of the HUB75 display transport.

Do not run the original ``rp1-hacking`` ``mmio_disable_hook`` or ``core1_test``
against this firmware.  The old ``0x200007c8`` restore word belongs to the
2024-01-05 firmware.  On this firmware, the live word at ``0x200007c8`` is
``0x8810aeec``.  Writing the old ``0xf04f281f`` value corrupts the dispatcher
until the word is restored or the device is power-cycled.

``rp1_core1_launch_5fc.s`` and ``rp1_core1_launch_5fc_safe.c`` are an alternate
launcher attempt using the aligned PIO_SM_RESTART dispatch target.  It restores
``0x200005fc`` and resumes at ``0x200005fd``.  On the current boot this also
does not trigger, which points at the active firmware execution path or mailbox
state rather than at the HUB75 worker.

After seeding the prototype two-slot high-SRAM ring and reloading ``rp1_pio``,
the firmware version readback became garbage and ``rp1-pio`` failed probe with
``-EOPNOTSUPP``.  This confirms again that arbitrary shared SRAM is not free on
the shipping firmware.  The next hardware validation needs a manual power cycle,
then this order:

* launch the wait-gated core1 worker while the firmware mailbox is still clean,
* seed one 8,704-byte row table at ``0xc000`` through ``/dev/mem``,
* write ``0x48553537`` to ``0x80f8`` with ``rp1_sram_poke32``,
* measure ``0x80f4`` and capture the seven wired logic channels.

Transport shape
===============

The full-RIO stream transfers every output state as a 32-bit word.  It is good
for debugging because the worker only stores words to RIO, but it spends memory
bandwidth on generated timing bits:

* RIO32 words per 64x64 PWM11 frame: 45,760
* RIO32 traffic at 300 Hz: 52.4 MiB/s
* RIO32 traffic at 1200 Hz: 209.5 MiB/s

The compact stream transfers only RGB data as a continuous RGB6 bitstream.  The
RP1-side timing engine must generate CLK, LAT, OE and row address:

* one panel at 1200 Hz: 4,224 words/frame, 19.3 MiB/s
* four panels at 300 Hz: 16,896 words/frame group, 19.3 MiB/s

The current best product-shaped compromise is ``RGBMASK32``: one 32-bit SRAM
word per shared column containing all parallel RGB output pins, with core1
generating CLK/LAT/OE/address.  At 64x64 PWM11 and 300 Hz, this is:

* words per frame: 64 * 32 * 11 = 22,528
* stream rate: about 25.8 MiB/s
* measured host-to-SRAM margin at 164.7 MiB/s: about 6.4x

That makes the memory side plausible even without bit-packing.  The remaining
hard part is consistent pin timing while core1 expands compact RGB into actual
GPIO states.

``rp1_hub75_budget`` also prints the row-refill target.  With the current
defaults, the worker needs to service 105.6 k row copies/s in total, but hiding
one 256-byte row refill entirely inside the available row-tail/OE budget
requires about 840 k row copies/s:

.. code-block:: sh

   ./rp1_hub75_budget --stream-mibs 40.767

The next compromise is ``STATE32``: still one 32-bit SRAM word per shared
column, but the host includes the repeated row address and OE blanking bits in
that word.  This does not increase the SRAM word count versus ``RGBMASK32``;
it only spends otherwise-unused bits in the same 32-bit word.  The benefit is
that the core1 pixel loop can write the word directly and toggle CLK, avoiding
one ``ORR`` per pixel.  LAT/OE row timing remains generated by core1.

No-PIO compact candidates
=========================

Two no-PIO compact candidates are now ready for the next clean-boot hardware
run.  Both use the wait-gated payload control word at ``0x200080f8`` and the
frame counter at ``0x200080f4``.  Both keep the SRAM data window at the
previously measured-safe ``0x2000c000`` base.

``rp1_core1_sram_procrio_rgbmask_frame11_dwell28.s``
  Shared SRAM contains only 64 32-bit RGB masks per row.  Core1 generates
  row address, OE, LAT and CLK directly through private ``PROC_RIO``.  This is
  the likely fast-path shape for four parallel panels because one 32-bit word
  can carry all parallel RGB pins for a shared column.  The current single-panel
  seed helper is ``rp1_hub75_seed_rgb_masks`` and writes 8,192 bytes per
  row-plane.

``rp1_core1_sram_procrio_rgbmask_unroll16_frame11_dwell28.s``
  The same RGB-mask stream, but with the 16-row address sequence unrolled and
  executed twice per plane.  The binary is 14,624 bytes and ends at about
  ``0x2000b910``, leaving the ``0x2000c000`` SRAM data window clear.  This is
  the preferred first compact candidate because it removes the per-row
  push/pop overhead from ``rgbmask`` without colliding with the prototype SRAM
  window.  A fully 32-row-unrolled version assembled to about 28 KiB and is not
  safe with the current ``0xc000`` data window.

``rp1_core1_sram_procrio_rgbmask_isram_frame11_dwell28.s``
  The same looped RGB-mask stream, but the shared-SRAM entry stub copies the
  worker into core-local ISRAM at ``0x10000000`` before running it.  This tests
  whether fetching instructions from shared SRAM is contending with the RGB
  data loads.  The copied image is about 1.2 KiB, comfortably under the 8 KiB
  local ISRAM budget described in the RP1 peripherals documentation.  It should
  be compared against ``rgbmask`` and ``rgbmask-unroll16``; if it wins, the
  final service should keep the hot worker in local memory and reserve shared
  SRAM only for the stream data and control ring.

``rp1_core1_sram_procrio_rgbmask_isram_unroll16_frame11_dwell28.s``
  The 16-row-unrolled RGB-mask worker copied into core-local ISRAM before
  execution.  This is the current fastest candidate on paper: instruction
  fetches come from local memory, while shared SRAM only carries RGB masks.
  The assembled payload is 14,204 bytes.  The copied local image ends around
  ``0x10003738``, leaving about ``0x8c4`` bytes below the ``0x10003ffc`` stack
  pointer used by the launch vector.  That margin is tight but acceptable for
  this payload because the hot loop only pushes a couple of registers at a
  time and does not recurse or call into firmware.

``rp1_core1_sram_procrio_rgbmask_isram_unroll8_frame11_dwell28.s``
  A safer local-ISRAM midpoint.  It unrolls 8 rows and repeats that block four
  times per plane.  The assembled payload is 7,244 bytes and the copied local
  image ends around ``0x10001c08``, leaving about ``0x23f4`` bytes below the
  ``0x10003ffc`` stack pointer.  This should be run if ``isram-unroll16`` shows
  any sign of stack/local-memory fragility, or as a speed-vs-margin comparison.

``rp1_core1_sram_procrio_state32_isram_unroll8_frame11_dwell28.s``
  The current best speed candidate.  SRAM carries one full low-state word per
  column: row address, OE and RGB pins, but not CLK or LAT.  The worker runs
  from local ISRAM and only stores the low-state word then toggles CLK in the
  pixel loop.  It still uses 8,192 bytes per row-plane, the same as
  ``RGBMASK32``.  The assembled payload is only 5,196 bytes, because removing
  the per-pixel ``ORR`` also shrinks the unrolled hot loop.

``rp1_core1_sram_procrio_state32_isram_unroll16_frame11_dwell28.s``
  The preferred current speed candidate.  It uses the same ``STATE32`` stream
  but unrolls 16 row addresses and repeats the block twice per plane.  The
  assembled payload is 10,108 bytes; the copied local image ends around
  ``0x10002738``, leaving about ``0x18c4`` bytes below the ``0x10003ffc`` stack
  pointer.  That is materially safer than the RGBMASK unroll16 worker while
  keeping the smallest current pixel loop: one SRAM load, one RIO OUT store,
  one CLK XOR store.

``rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s``
  The current first-choice timing candidate.  It uses the same ``STATE32``
  stream and 16-row local-ISRAM unroll, but reuses the final shifted pixel word
  as the blanked row-tail state instead of rebuilding row address/OE constants
  after every row.  That leaves RGB data pins at the last shifted value during
  LAT/OE transitions, which is acceptable for this HUB75 path because no clock
  edge occurs there and the output drivers are controlled by OE/LAT/address.
  The assembled payload is 9,980 bytes; the copied local image ends around
  ``0x100026b8``, leaving about ``0x1944`` bytes below the stack pointer.

``rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell0.s``
  The same local-ISRAM ``STATE32`` tail-fast worker with only ``DWELL_ITERS``
  changed.  ``dwell24`` and ``dwell20`` are margin probes around the 1200 Hz
  aggregate target.  ``dwell0`` is not a display-driving candidate; it removes
  OE dwell so the frame counter and Logic capture expose the worker/RIO ceiling
  for this SRAM format.

``rp1_core1_sram_procrio_state32_isram_tailfast_fastpad_unroll16_frame11_dwell28.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_fastpad_unroll16_frame11_dwell24.s``
  The same ``STATE32`` tail-fast workers, but with pad control changed from the
  earlier conservative ``0x56`` value to ``0x73``: input enable, 12 mA drive,
  Schmitt input and fast slew, with no output-disable or pull-down bits.  The
  RP1 datasheet documents the pad drive-strength and slew bits.  This should
  not materially change the core/RIO instruction cadence, but it is the correct
  signal-integrity comparison when the Logic capture shows inconsistent edge
  widths.

``rp1_core1_sram_procrio_state32_isram_tailfast_nopush_unroll16_frame11_dwell28.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_nopush_unroll16_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_fastpad_nopush_unroll16_frame11_dwell24.s``
  The same ``STATE32`` tail-fast loop, but using ``r10`` as the two-block
  16-row repeat counter.  This removes the ``push {r4, r7}`` /
  ``pop {r4, r7}`` pair around each 16-row block.  The expected gain is small
  because this occurs only twice per plane, but it is a pure instruction-path
  cleanup and should be measured before making larger format changes.

``rp1_core1_sram_procrio_state32_isram_tailfast_batch10_unroll16_frame11_dwell28.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_batch10_unroll16_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_isram_tailfast_fastpad_batch10_unroll16_frame11_dwell24.s``
  The same ``STATE32`` tail-fast stream, but the pixel loop loads ten SRAM
  words at a time instead of eight: six 10-pixel batches plus one 4-pixel tail
  per 64-column row.  This reduces explicit refill guard stores from eight per
  row to seven per row and should reduce the repeating long CLK-low gap count
  without changing host packing.  It still keeps CLK low across every refill
  gap.  These variants cannot use the no-push trick because the 10-word load
  consumes ``r10`` as a pixel register.

``rp1_core1_sram_procrio_state32_tailrefill_stream1_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_stream1_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_stream1_fastpad_loop_frame11_dwell24.s``
  The same tail-refill, row-local DSRAM cache shape, but the scan loop performs
  one DSRAM load per pixel instead of loading 8 or 10 pixels in a burst.  This
  is not expected to be the fastest candidate.  It is a signal-consistency
  probe: if the long repeating CLK-low gaps disappear while aggregate FPS stays
  near target, the burst refill pattern is the current pacing problem.  If it
  becomes too slow, the remaining work is to keep burst loads but hide them in
  row-tail/OE-active time.

``rp1_core1_sram_procrio_state32_tailrefill_setclr_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_setclr_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_setclr_fastpad_loop_frame11_dwell24.s``
  The same row-local DSRAM cache and 8-pixel scan batches, but CLK-high uses
  ``PROC_RIO_SET`` and batch-boundary CLK-low uses ``PROC_RIO_CLR`` instead of
  two writes to ``PROC_RIO_XOR``.  This should not beat the XOR candidate on
  raw instruction count because the clear alias pointer has to be refreshed
  after row-cache copies.  It directly tests whether the inconsistent high/low
  long gaps are caused by toggle-state fragility rather than memory latency.

``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_fastpad_loop_frame11_dwell24.s``
  The same row-local DSRAM cache and XOR clocking, but the next 8-word local
  DSRAM load is moved before the batch-closing CLK rising edge.  In other
  words, the long refill latency is intentionally placed in the CLK-low setup
  time for pixel 8/16/24/etc. instead of after that pixel's rising edge.  This
  should make the long gaps consistently low.  It will not increase the raw
  number of clocks per row, but it can improve signal correctness if high-side
  stalls are what corrupt the panel timing.

``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_setclr_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_setclr_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch_setclr_fastpad_loop_frame11_dwell24.s``
  Combines the two signal-correctness probes above: the refill load is placed
  in the CLK-low setup window, and CLK-high/CLK-low use idempotent
  ``PROC_RIO_SET``/``PROC_RIO_CLR`` writes.  This is expected to be slightly
  slower than plain low-prefetch, but it is the cleanest diagnostic for whether
  the panel cares about the previous XOR-toggle state when refill stalls occur.

``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_fastpad_loop_frame11_dwell24.s``
  A 10-word version of low-prefetch.  It uses six 10-pixel groups plus a
  4-pixel tail per 64-column row.  The refill load is longer, but the row has
  fewer refill events than the 8-word low-prefetch loop.  If this reduces
  ``in_row_period_over_400ns`` without raising ``in_row_high_stall_fraction``,
  it is the better shape for the row-cache scan loop.

``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_setclr_fastpad_loop_frame11_dwell0.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_setclr_fastpad_loop_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_tailrefill_lowprefetch10_setclr_fastpad_loop_frame11_dwell24.s``
  Combines 10-word low-prefetch with idempotent ``PROC_RIO_SET``/
  ``PROC_RIO_CLR`` clock edges.  This is the cleanest current direct-RIO
  signal candidate: fewer refill events than 8-word low-prefetch, explicit
  low-side refill placement, and no dependence on XOR toggle parity.  The
  SET/CLR helper reloads the clear-alias pointer in a scratch low register at
  the clock-low point, because the 10-word pixel group uses ``r10`` as data.

``rp1_core1_sram_procrio_state32_dsramcache_loop_frame11_dwell28.s``
``rp1_core1_sram_procrio_state32_dsramcache_loop_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_dsramcache_fastpad_loop_frame11_dwell24.s``
  A cache-probe worker.  After the host seeds the normal ``0x2000c000``
  ``STATE32`` row-plane and pokes start, core1 copies the 8 KiB row-plane into
  local DSRAM at ``0x10002000`` and then drives the display loop from that
  local copy.  The executable is only 928 bytes, so it stays well below the
  DSRAM cache area.  This is not yet a real streaming transport because it
  copies once and displays static data, but it answers a key architecture
  question: whether the recurring refill gaps are dominated by shared-SRAM
  read latency.  If it materially improves CLK gap statistics, the stable
  design should use a one-row-plane local cache fed from the shared-SRAM ring.

``rp1_core1_sram_procrio_state32_sharedtext_dsramcache_nopush_unroll16_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_sharedtext_dsramcache_fastpad_nopush_unroll16_frame11_dwell24.s``
  A second cache-probe worker.  It runs the 16-row-unrolled ``STATE32`` text
  directly from shared SRAM instead of copying code into local ISRAM, then
  copies the pixel row-plane into local DSRAM.  This avoids the 8 KiB local
  ISRAM text-size ceiling while preserving the faster unrolled row loop.  If
  this beats the smaller local-ISRAM DSRAM-cache loop, the row-loop overhead was
  the limiting factor in that diagnostic.  If it loses badly, shared-SRAM
  instruction fetch is too expensive and the stable local-cache design needs a
  smaller local-ISRAM loop.

``rp1_core1_sram_procrio_state32_dsramcache_unroll8_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_dsramcache_fastpad_unroll8_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_dsramcache_fastpad_unroll8_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_dsramcache_fastpad_unroll8_frame11_dwell0.s``
  The current best diagnostic/product-shape cache candidate.  It copies the
  shared ``STATE32`` row-plane into local DSRAM, then runs an 8-row-unrolled
  stack-free loop from local ISRAM.  The hardened binary is 5,184 bytes for
  dwell20/dwell24 and 5,136 bytes for dwell0, so the copied local image stays
  below ``0x10002000`` and does not collide with the DSRAM row-plane cache.
  The worker disables interrupts and moves MSP to ``0x10002000`` before
  copying the cache, so any accidental stack use would grow below the cache
  instead of into pixel data.  This keeps both instruction fetch and pixel reads
  local without using stack after the cache copy.  If it clears the target with
  cleaner gap stats than shared-SRAM reads, this is the direction for the stable
  ring worker: copy one row-plane from the shared-SRAM ring into local DSRAM,
  scan it, then release the ring slot.  The fast-pad dwell20 and dwell0 wrappers
  are a clean margin sweep for this same architecture: ``dwell24`` is the
  practical display point, ``dwell20`` is the margin point, and ``dwell0`` is
  the architecture ceiling.

``rp1_core1_sram_procrio_state32_dsramcache_refillplane_fastpad_unroll8_frame11_dwell24.s``
``rp1_core1_sram_procrio_state32_dsramcache_refillplane_fastpad_unroll8_frame11_dwell20.s``
``rp1_core1_sram_procrio_state32_dsramcache_refillplane_fastpad_unroll8_frame11_dwell0.s``
  The closest current product-cost benchmark.  It uses the same local-ISRAM
  unroll8 and local-DSRAM scan loop, but recopies the 8 KiB shared-SRAM
  ``STATE32`` row-plane into local DSRAM before every PWM plane.  This includes
  the cache-refill cost that a ring-fed worker would pay while still using a
  single safe shared-SRAM source window.  The binaries are 5,192 bytes for
  dwell20/dwell24 and 5,144 bytes for dwell0.  If the static-cache candidate
  passes but these miss, the next product task is overlapping shared-SRAM
  refill with host publishing or reducing row-plane bytes.  If these pass, the
  architecture has enough margin for a real shared-SRAM ring.

``rp1_core1_sram_procrio_rgb6byte_frame11_dwell28.s``
  Shared SRAM contains one byte per shifted pixel, with bits 0..5 holding
  R1/G1/B1/R2/G2/B2.  Core1 expands each byte through a 64-entry local lookup
  table and generates all control signals directly through ``PROC_RIO``.  This
  is the memory-minimum current-wiring test and writes 2,048 bytes per
  row-plane, but it may be slower because every pixel pays the unpack/table
  lookup cost.

The expected ordering is:

* ``rgbmask`` should be closest to the measured RIO32 speed because it keeps the
  two-store pixel cadence and only adds an ``ORR`` per pixel.
* ``rgb6byte`` is a stress test for whether compacting SRAM further still leaves
  enough core1 execution headroom.
* If ``rgbmask`` clears 300 Hz/panel and ``rgb6byte`` does not, the product path
  should prefer 32-bit shared-column RGB masks for four panels.
* If ``rgb6byte`` also clears 300 Hz/panel, then the worker can afford a more
  compact packed-RGB stream.

After a manual power cycle, validate in this order:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-unroll16 5.0

For a throughput sweep after clean power cycles, use the same worker family and
change only dwell:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-unroll16 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-fastpad-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-nopush-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-fastpad-nopush-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-batch10-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-isram-tailfast-fastpad-batch10-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-fastpad-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-sharedtext-dsramcache-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-sharedtext-dsramcache-fastpad-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-fastpad-unroll8-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-fastpad-unroll8-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-fastpad-unroll8-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-fastpad-unroll8-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-fastpad-unroll8-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-fastpad-unroll8-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-rowrefill-fastpad-loop-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-rowrefill-fastpad-loop-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-rowrefill-fastpad-loop-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-fastpad-loop-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-fastpad-loop-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-fastpad-loop-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-regcount-fastpad-loop-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-regcount-fastpad-loop-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-regcount-fastpad-loop-dwell24 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-batch10-fastpad-loop-dwell0 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-batch10-fastpad-loop-dwell20 5.0
   ./rp1_hub75_run_candidate.sh state32-tailrefill-batch10-fastpad-loop-dwell24 5.0
   ./rp1_hub75_run_candidate.sh rgb6cache-refillplane-fastpad-unroll8-dwell0 5.0
   ./rp1_hub75_run_candidate.sh rgb6cache-refillplane-fastpad-unroll8-dwell20 5.0
   ./rp1_hub75_run_candidate.sh rgb6cache-refillplane-fastpad-unroll8-dwell24 5.0

Run only one payload per boot until the RP1 state is understood.  Prefer this
short path before broad sweeps.  On ``totem1`` from
``/tmp/rp1-hacking/launch_core1``:

.. code-block:: sh

   ./rp1_hub75_run_candidate.sh sram-copy-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh rgb6-expand-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh sram-row64-copy-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh sram-row64-copy10-dsram-bench 5.0
   ./rp1_hub75_run_candidate.sh sram-row64-safe8-dsram-bench 5.0

From the local kernel tree, use the Saleae wrapper for the GPIO-driving
product-cost checks:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
     state32-dsramcache-refillplane-fastpad-unroll8-dwell0 \
     /tmp/rp1_logic_state32_refill_dwell0 --wait-clean
   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
     state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0 \
     /tmp/rp1_logic_state32_refill_copy10_dwell0 --wait-clean
   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
     rgb6cache-refillplane-fastpad-unroll8-dwell0 \
     /tmp/rp1_logic_rgb6_refill_dwell0 --wait-clean

The first two commands isolate the refill/expand primitives without GPIO.  The
row-copy commands test whether refill can be spread across row tails.  The
last three are product-cost timing checks: they include one
shared-SRAM-to-local cache operation per PWM plane and then drive the wired pins
through ``PROC_RIO``.  If either product-cost ``dwell0`` candidate misses the
1200 Hz aggregate target, the next product task is not panel-quality tuning; it
is reducing row-plane refill cost or overlapping the refill with row scanning.

The intended
interpretation is: ``dwell0`` gives the direct core1/RIO ceiling, ``dwell20``
and ``dwell24`` show how much target margin remains with useful OE time, and
``dwell28`` is the current practical PWM11 point to compare against panel
appearance.  The fast-pad run should be compared against the non-fast-pad
``dwell24`` capture first; if the timing is unchanged but edges are cleaner,
the stable payload should use the fast-pad value.  The batch10 runs should then
be compared against batch8 using the ``CLK *_over`` counters in ``stats.txt``;
the success condition is fewer repeating long gaps without reducing inferred
aggregate FPS below 1200.  The DSRAM-cache run should be interpreted
differently: it is a diagnostic ceiling.  If DSRAM-cache timing is much cleaner
than shared-SRAM timing, optimize the product transport around local row-plane
cache refill.  If it is not materially better, the remaining limit is RIO store
cadence and control sequencing rather than shared-SRAM reads.

Compare the two DSRAM-cache shapes carefully:

* ``state32-dsramcache-fastpad-dwell24``: code in local ISRAM, data in local
  DSRAM, but compact row-loop.
* ``state32-sharedtext-dsramcache-fastpad-dwell24``: unrolled code in shared
  SRAM, data in local DSRAM.
* ``state32-dsramcache-fastpad-unroll8-dwell24``: 8-row-unrolled code in local
  ISRAM, data in local DSRAM.
* ``state32-dsramcache-refillplane-fastpad-unroll8-dwell24``: same local scan
  loop, but pays an 8 KiB shared-SRAM-to-DSRAM copy before every PWM plane.

The winner tells whether the product should prioritize smaller local-ISRAM code
or a larger unrolled shared-text worker with local data.

Then compare with the row-tail-explicit version after a clean power cycle if
the panel output or Logic capture suggests data-pin state during LAT/OE matters:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh state32-isram-unroll16 5.0

Compare with the smaller 8-row state32 worker after a clean power cycle if
stack margin or timing looks suspicious:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh state32-isram-unroll8 5.0

Then compare with the pure RGB-mask local worker after another clean power
cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgbmask-isram-unroll16 5.0

If local-memory stack margin or timing is suspicious, compare with the smaller
8-row-unrolled ISRAM worker after a clean power cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgbmask-isram-unroll8 5.0

Then compare with the smaller looped ISRAM worker after another clean power
cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgbmask-isram 5.0

Then power-cycle again before the unrolled shared-SRAM worker:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgbmask-unroll16 5.0

If that misses the target unexpectedly, run the smaller looped version after a
clean power cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgbmask 5.0

Then power-cycle again before the second payload:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rgb6byte 5.0

For the current known-safe RIO32 baseline, run this after another clean power
cycle:

.. code-block:: sh

   cd /tmp/rp1-hacking/launch_core1

   ./rp1_hub75_run_candidate.sh rio32-safe 5.0

Do not launch one payload over another on the same boot while the RP1 firmware
state is still being characterized.  A clean manual power cycle between
payloads gives a meaningful counter result and avoids confusing a launcher
failure with a worker timing failure.

The no-PIO launcher now validates the payload vector it reads back from shared
SRAM before releasing core1 from reset.  If it sees ``pc=0`` or ``sp=0`` after
loading a payload, it exits before touching the core1 boot registers.  That
state was observed after the low-SRAM source-pointer experiment on
2026-04-27; the correct recovery is a manual power cycle, not more payload
launches in the same boot session.

The same blocked state was still present on the 2026-04-28 00:25 UTC heartbeat:
``totem1`` was reachable and the no-PIO launcher/runner were present, but
``sram-copy-dsram-bench`` aborted with ``pc=0x00000000`` and ``sp=0x00000000``
before core1 was released.  No throughput or Logic captures from that boot
session should be treated as meaningful until the board is manually power
cycled.

The 2026-04-28 01:26 UTC heartbeat found the same state.  The temporary
launcher, runner and SRAM helpers were present, but SRAM words at ``0x8000``
and ``0x8004`` read as zero and ``sram-copy-dsram-bench`` again aborted at the
vector guard with ``pc=0x00000000`` and ``sp=0x00000000``.  This confirms the
blocked state is persistent across SSH sessions and requires physical power
cycling before the next core1 counter or Logic benchmark.

The 2026-04-28 02:27 UTC heartbeat added and synced a dry-run launcher mode:
``sudo ./rp1_core1_launch_mem -n payload.bin`` loads the payload, validates the
read-back vector, and exits before releasing core1.  On the same blocked boot,
the dry-run still read ``pc=0x00000000`` and ``sp=0x00000000`` for
``rp1_core1_sram_copy_to_dsram_bench.bin``.  Future automation should use this
dry-run as the first hardware cleanliness check after a manual power cycle,
then run the real benchmark only if the vector is valid.

The 2026-04-28 03:29 UTC heartbeat repeated that dry-run cleanliness check.
``totem1`` remained reachable and the launcher/runner/helpers were present, but
``sudo ./rp1_core1_launch_mem -n rp1_core1_sram_copy_to_dsram_bench.bin`` again
aborted with a zero payload vector.  The benchmark sequence remains blocked
until a manual power cycle restores RP1 shared-SRAM load/readback behavior.

``rp1_hub75_run_candidate.sh`` also checks the candidate status word before it
seeds SRAM data or starts the frame loop.  Most candidates use the legacy
``0x80f0`` status word.  Candidates that intentionally seed across that region
must publish a launcher-compatible status first and move the persistent status,
counter, control and scratch words outside the seeded data window.

.. list-table::
   :header-rows: 1

   * - candidate
     - status
   * - ``rgbmask-isram``
     - ``0x52364953``
   * - ``rgbmask-isram-unroll16``
     - ``0x52364955``
   * - ``rgbmask-isram-unroll8``
     - ``0x52364938``
   * - ``state32-isram-unroll8``
     - ``0x53334938``
   * - ``state32-isram-unroll16``
     - ``0x53334955``
   * - ``state32-isram-tailfast-unroll16``
     - ``0x53335446``
   * - ``state32-isram-tailfast-dwell24``
     - ``0x53335434``
   * - ``state32-isram-tailfast-dwell20``
     - ``0x53335432``
   * - ``state32-isram-tailfast-dwell0``
     - ``0x53335430``
   * - ``state32-isram-tailfast-fastpad``
     - ``0x53334638``
   * - ``state32-isram-tailfast-fastpad-dwell24``
     - ``0x53334634``
   * - ``state32-isram-tailfast-nopush``
     - ``0x53334e38``
   * - ``state32-isram-tailfast-nopush-dwell24``
     - ``0x53334e34``
   * - ``state32-isram-tailfast-fastpad-nopush-dwell24``
     - ``0x53334d34``
   * - ``state32-isram-tailfast-batch10``
     - ``0x53334238``
   * - ``state32-isram-tailfast-batch10-dwell24``
     - ``0x53334234``
   * - ``state32-isram-tailfast-fastpad-batch10-dwell24``
     - ``0x53334246``
   * - ``state32-dsramcache``
     - ``0x53334438``
   * - ``state32-dsramcache-dwell24``
     - ``0x53334434``
   * - ``state32-dsramcache-fastpad-dwell24``
     - ``0x53334446``
   * - ``state32-sharedtext-dsramcache-dwell24``
     - ``0x53334334``
   * - ``state32-sharedtext-dsramcache-fastpad-dwell24``
     - ``0x53334346``
   * - ``state32-dsramcache-unroll8-dwell24``
     - ``0x53333834``
   * - ``state32-dsramcache-fastpad-unroll8-dwell24``
     - ``0x53333846``
   * - ``state32-dsramcache-fastpad-unroll8-dwell20``
     - ``0x53333832``
   * - ``state32-dsramcache-fastpad-unroll8-dwell0``
     - ``0x53333830``
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell24``
     - ``0x53335234``
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell20``
     - ``0x53335232``
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - ``0x53335230``
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell24``
     - ``0x53335834``
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell20``
     - ``0x53335832``
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - ``0x53335830``
   * - ``state32-rowrefill-fastpad-loop-dwell24``
     - ``0x53375234``
   * - ``state32-rowrefill-fastpad-loop-dwell20``
     - ``0x53375232``
   * - ``state32-rowrefill-fastpad-loop-dwell0``
     - ``0x53375230``
   * - ``state32-tailrefill-fastpad-loop-dwell24``
     - ``0x53375434``
   * - ``state32-tailrefill-fastpad-loop-dwell20``
     - ``0x53375432``
   * - ``state32-tailrefill-fastpad-loop-dwell0``
     - ``0x53375430``
   * - ``state32-tailrefill-regcount-fastpad-loop-dwell24``
     - ``0x53375534``
   * - ``state32-tailrefill-regcount-fastpad-loop-dwell20``
     - ``0x53375532``
   * - ``state32-tailrefill-regcount-fastpad-loop-dwell0``
     - ``0x53375530``
   * - ``state32-tailrefill-batch10-fastpad-loop-dwell24``
     - ``0x53375634``
   * - ``state32-tailrefill-batch10-fastpad-loop-dwell20``
     - ``0x53375632``
   * - ``state32-tailrefill-batch10-fastpad-loop-dwell0``
     - ``0x53375630``
   * - ``rgbmask-unroll16``
     - ``0x52363136``
   * - ``rgbmask``
     - ``0x52364d53``
   * - ``rgb6byte``
     - ``0x52364259``
   * - ``rio32-safe``
     - ``0x52313638``
   * - ``sram-readbench-isram``
     - ``0x52424d52``
   * - ``sram-copy-dsram-bench``
     - ``0x52334643``
   * - ``rgb6-expand-dsram-bench``
     - ``0x52365844``
   * - ``sram-row64-copy-dsram-bench``
     - ``0x52375238``
   * - ``sram-row64-copy10-dsram-bench``
     - ``0x52375258``
   * - ``sram-row64-safe8-dsram-bench``
     - ``0x52375253``
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell24``
     - ``0x52365234``
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell20``
     - ``0x52365232``
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - ``0x52365230``

That classifies failures early: no expected status word means hook/copy/core1
entry failure; a valid status word with a zero frame counter means start-gate
or loop failure; an advancing counter with bad Logic capture means the remaining
problem is pin timing.

Logic capture for any running candidate can be collected from the host running
Logic 2 automation on port 10430:

.. code-block:: sh

   /tmp/saleae-venv/bin/python \
       tools/testing/selftests/drivers/rp1-pio/rp1_logic_capture.py \
       /tmp/rp1_logic_rgbmask_unroll16 --seconds 0.005

This exports ``digital.csv``, saves ``capture.sal`` unless ``--no-save`` is
provided, and writes the timing summary to ``stats.txt``.

The combined runner/capture wrapper is preferred once the temporary launch hook
is present after a clean power cycle:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
       state32-isram-tailfast-unroll16 /tmp/rp1_logic_state32_tailfast_unroll16

If the command is started before a manual power cycle, add ``--wait-clean``:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
       state32-isram-tailfast-dwell24 /tmp/rp1_logic_state32_dwell24 \
       --wait-clean

It starts ``rp1_hub75_run_candidate.sh`` over SSH on ``michael@totem1.local``,
waits briefly for the payload to begin, captures the seven wired Logic channels,
and stores the remote counter output as ``remote.txt`` next to the Saleae
capture/export files.  If ``/dev/pio0`` is absent, it exits before opening a
Logic capture so the current bad firmware state is not mistaken for a timing
result.  This is a prototype launch limitation only; the measured display path
does not use PIO.  The Logic stats now also print inferred per-panel FPS, four-panel
aggregate FPS, and counts of CLK gaps above 100 ns, 200 ns and 400 ns.

For a full clean-boot sweep, use ``rp1_hub75_measure_suite.py``.  It runs the
current ordered candidate list and passes ``--wait-clean`` before every
candidate, so each measurement can be separated by a manual power cycle:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
       /tmp/rp1_hub75_suite --no-save

For the current 1200 Hz question, the shorter clean-boot order is:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
       /tmp/rp1_hub75_quick --profile quick-1200 --no-save

That profile measures the safe8 row-copy microbench, tail-refill regcount,
tail-refill batch10, tail-refill stream1, tail-refill set/clear,
tail-refill low-prefetch, tail-refill low-prefetch set/clear, and
tail-refill low-prefetch10, and tail-refill low-prefetch10 set/clear.  Those
results separate shared-SRAM row-copy throughput, loop bookkeeping, burst
refill gap count, per-pixel load consistency, XOR-vs-set/clear clock
determinism, deliberate low-side placement of refill latency, the combined
signal-correctness case, 8-word versus 10-word low-side refill grouping, and
the cleanest current direct-RIO signal candidate.

When manual power cycles are the bottleneck, use the narrower signal profile:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
       /tmp/rp1_hub75_signal --profile signal-1200 --no-save

That measures row-copy throughput, the current tail-refill baseline,
4-word low-prefetch set/clear with a cached ``PROC_RIO_CLR`` pointer,
8-word low-prefetch set/clear with a cached ``PROC_RIO_CLR`` pointer,
low-prefetch10, and low-prefetch10 set/clear.  The 4-word variant is meant
to split refill stalls into smaller low-clock gaps; the 8-word ``r10`` variant
removes the per-batch ``PROC_RIO_CLR`` pointer reload; the 10-word variant
keeps the lowest loop overhead but cannot use ``r10`` as a permanent CLR
pointer because ``r10`` is pixel data in that scan path.

After the signal profile identifies a clean candidate, use the dwell profile to
find the highest brightness dwell that still clears the 1200 Hz aggregate
target:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
       /tmp/rp1_hub75_dwell --profile dwell-1200 --no-save

For the current reduced-PWM worker path, use:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
       /tmp/rp1_hub75_reduced --profile reduced-1200 --no-save

That profile measures the PWM6 ``STATE32`` copy10 candidate, the safer PWM5
``STATE32`` copy-with-LAT-clear candidate, and the compact PWM4 RGB6 expansion
candidate.

The full six-plane source-pointer benchmark is intentionally not in the reduced
profile because it overwrites low shared SRAM after launch.  To run it on a
fresh manual power-cycle boot:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
       state32-dsramcache-copy10plane-srcptr-clkout-regcount-frame6-dwell0 \
       /tmp/rp1_hub75_srcptr_pwm6 --no-save \
       --remote-env RP1_HUB75_ALLOW_LOW_SRAM_OVERWRITE=1

Run the safe source-pointer smoke test first if the goal is only to validate the
address-advance machinery:

.. code-block:: sh

   tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
       state32-dsramcache-copy10plane-srcptr-clkout-regcount-frame2-dwell0 \
       /tmp/rp1_hub75_srcptr_pwm2 --no-save

The suite prints a TSV summary at the end.  For the low-prefetch candidate, the
most important comparison columns are ``logic_agg_fps``,
``in_row_high_stalls_400ns``, ``in_row_low_stalls_400ns`` and
``in_row_high_stall_fraction``.  A useful low-prefetch result moves most
remaining long in-row stalls to the low phase without dropping aggregate FPS
below the 1200 Hz target.  The summary also reports
``lat_without_oe_high``; this must stay zero because HUB75 row transitions
should blank OE before LAT/address changes to avoid row ghosting.

The suite also runs ``rp1_hub75_recommend.py`` when available.  A candidate is
only promoted if it reaches the 1200 Hz aggregate target, keeps
``lat_without_oe_high`` at zero, keeps exactly 64 clocks between LAT pulses,
and has no in-row CLK rise periods above 400 ns.  This keeps the pass/fail
criterion tied to the display signal, not only the RP1-side frame counter.
For candidates that copy or expand data outside the row scan, the Saleae
``inferred_fps`` line is only a median LAT-period row-cadence estimate.  Use the
remote counter for full-frame FPS and the Saleae stats for signal integrity
(``clocks_between_lat``, in-row CLK stalls, and OE/LAT sequencing).

Run ``rp1_hub75_static_audit.py`` after changing the hand-written assembly.  It
guards the specific SET/CLR regression where the clock-low helper
unconditionally used ``r10`` as the ``PROC_RIO_CLR`` pointer even though
10-word scan groups use ``r10`` as pixel data.  The audit permits the guarded
``USE_CLK_CLR_R10`` path for 4-word and 8-word low-prefetch candidates where
``r10`` is free.  It also checks that the low-prefetch10 tail restores ``r11``
from the final 4-pixel tail word before row-tail LAT/OE writes, because the
prefetch load overwrites ``r11`` before the batch-closing clock edge.  The
default audit now treats the promoted 300 Hz candidates as pinned interfaces:
their runner case labels, binary names, status magic values, seed settings and
wrapper ``.equ`` feature flags must match the hardware-validated configuration.
Use ``--check-all-status-magic`` as a broad diagnostic when cleaning up old
experimental payloads; the current research tree still contains historical
duplicate magic values outside the promoted set.

The default suite compares normal per-plane refill, copy10 per-plane refill,
row64 refill, copy10 row64 refill, safe8 row64 refill, row-granular GPIO
refill, and RGB6 expand/refill at dwell0, dwell20 and dwell24.  It includes
both copy-before-row and copy-during-tail row refill.  The goal is to isolate
whether the miss
against 1200 Hz is in shared-SRAM refill, local RIO scan cadence, row
bookkeeping, row-tail scheduling, register-count loop overhead, in-row pixel
batch refill breaks, or compact RGB expansion cost.

Implementation direction
========================

Keep existing routes compatible and opt-in:

* default stream format: ``RP1H_STREAM_RIO32``
* measured worker streams: ``RP1H_STREAM_STATE32``,
  ``RP1H_STREAM_RGB6_PACKED`` and ``RP1H_STREAM_RGB6_BYTE``
* userspace gate remains ``RP1_HUB75=1`` or explicit ``--force``

After measuring the two compact candidates, the RP1-side worker should settle
on one of these stream contracts:

* ``RGBMASK32`` if the extra bit-unpack work costs too much timing margin,
* byte/bit-packed ``RGB6`` if the compact path still clears 300 Hz/panel,
* generated CLK/LAT/OE/address from row and plane counters in both cases.

Current direct-RIO result
=========================

The fastest signal-envelope candidate is
``rgb6-dsramcache-expandframe-clkout-nonop-regcount-dwell0``.  It consumes one
2 KiB RGB6 row-plane from shared SRAM, expands it into local DSRAM once per
display frame, and generates CLK as ordered ``RIO_OUT`` writes rather than
separate SET/CLR stores.  On ``totem1`` it measured about 1496 Hz per panel by
the RP1 counter.  Saleae confirmed real CLK on GPIO17, exactly 64 clocks between
LAT pulses, and no in-row CLK stalls above 400 ns.  This is a timing-envelope
proof, not a full grayscale-PWM payload, because it reuses one RGB6 row-plane
for all PWM passes.

The closer full-PWM stress candidates are:

* ``rgb6-dsramcache-expandplane-clkout-nonop-regcount-dwell0``: expands an RGB6
  row-plane before every PWM pass.  It measured about 478 Hz per panel with an
  equivalent 22,528 byte/frame payload.
* ``state32-dsramcache-copyplane-copylatclr-clkout-regcount-dwell0``: copies an
  already-expanded 8 KiB STATE32 row-plane before every PWM pass.  It measured
  about 605 Hz per panel, about 54.5 MB/s of shared-SRAM payload, and Saleae
  still showed 64 clocks between LAT pulses with no in-row CLK stalls.

After the 2026-04-27 low-SRAM source-pointer experiment blocked payload vector
readback, a manual power cycle restored normal launch behavior.  Because ``/tmp``
was cleared by the reboot, the temporary launch tree was rebuilt from the local
selftest sources.  ``sudo ./rp1_core1_launch_mem -n
rp1_core1_sram_copy_to_dsram_bench.bin`` then read a valid vector
(``sp=0x10003ffc``, ``pc=0x20008009``) without releasing core1.

The post-power-cycle counter-only SRAM benchmarks on 2026-04-27 measured:

.. list-table::
   :header-rows: 1

   * - candidate
     - source bytes/tick
     - rate
     - source MB/s
     - aggregate FPS
     - verdict
   * - ``sram-copy-dsram-bench``
     - 8,192
     - 12,791.177/s
     - 104.785
     - 4,651.337
     - PASS
   * - ``rgb6-expand-dsram-bench``
     - 2,048
     - 9,909.729/s
     - 20.295
     - 3,603.538
     - PASS

These numbers answer the SRAM bandwidth question directly: host publication and
RP1 local copy/expand bandwidth are not the current blocker for a 1,200 Hz
aggregate four-panel target.  The remaining risk is signal sequencing in the
GPIO worker: row-tail gaps, exact LAT/OE ordering, and avoiding stray or missing
clock groups.

The same clean-boot run measured three product-cost GPIO candidates with Saleae:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - clocks between LAT
     - in-row CLK >400 ns
     - long CLK gaps
     - LAT/OE issue
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.918
     - not detected
     - 1,241
     - low phase
     - no LAT/OE edges captured
  * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.903
     - 64/64/72
     - 0
     - low row-tail only, 1,120 over 400 ns
     - ``lat_without_oe_high=1``
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,048.453
     - 0/64/66
     - 139
     - low phase, 752 over 400 ns
     - ``lat_without_oe_high=1``

The ``copy10`` STATE32 candidate is the best current product-cost signal shape:
it clears the target with margin and has no in-row clock stalls above 400 ns.
It is still not final because one captured row group had 72 clocks between LAT
pulses and the capture still saw one LAT transition without OE high.  The next
worker tuning should focus on deterministic row-tail/start sequencing, not
more host or SRAM bandwidth.

A later, longer capture of the same ``copy10`` candidate reproduced the issue:
remote aggregate was 3,050.736 FPS, in-row clock stalls above 400 ns remained
zero, but ``clocks_between_lat_non_nominal`` was 11,121 out of 35,871
LAT-to-LAT intervals when checked against the expected 64 clocks.  The problem
is therefore systemic row-tail accounting/clock generation in that older
toggle-clock scan path, not a single startup sample.  The stats tool now prints
``clocks_between_lat_non_nominal=expected:N count:M total:T`` so this cannot be
hidden by the 64-clock median.

The full PWM11 ordered-clock variant
``state32-dsramcache-copy10plane-clkout-regcount-dwell0`` keeps the same
10-register shared-SRAM-to-DSRAM copy loop, but scans pixels with ordered
``RIO_OUT`` high/low clock writes instead of the older XOR-toggle clock path.
It measured:

* remote counter: 674.014 FPS per panel, 2,696.057 aggregate FPS
* source traffic: 90,112 bytes per frame, 57.923 MiB/s / 60.737 MB/s
* Saleae: exactly ``clocks_between_lat=64/64/64``
* ``clocks_between_lat_non_nominal=expected:64 count:0 total:31697``
* no in-row CLK rise periods, high phases or low phases above 400 ns
* long gaps only in the row-tail low phase: 991 over 400 ns
* ``lat_without_oe_high=1``, likely a capture-boundary artifact because the
  count stayed at exactly one while all steady-state row intervals were nominal

This is the new preferred full-PWM baseline.  It shows the row-count problem was
specific to the older toggle-clock scan path, not the STATE32 copy bandwidth.
At 674 FPS per panel with no intentional OE dwell, a 300 FPS per-panel target
has roughly 1.85 ms/frame of remaining dwell and housekeeping budget, about
5.25 us per row-plane over 32 row addresses and 11 PWM planes.

The same ordered-clock worker was then swept with larger intentional OE dwell
values to bracket brightness headroom against the 300 FPS per-panel / 1200 FPS
aggregate target.  The first four probes still used the original 8-bit
``movs`` dwell counter; later probes taught the common ``DWELL`` macro to use
``movw`` when ``DWELL_ITERS`` exceeds 255.

================= ================= ================= =======
DWELL_ITERS       FPS per panel     Aggregate FPS     Verdict
================= ================= ================= =======
0                 674.014           2696.057          PASS
64                548.981           2195.923          PASS
128               463.483           1853.933          PASS
192               400.486           1601.942          PASS
255               353.325           1413.302          PASS
320               314.997           1259.987          PASS
340               304.998           1219.993          PASS
344               302.999           1211.994          PASS
348               301.000           1204.000          PASS
352               298.993           1195.972          MISS
384               284.493           1137.974          MISS
================= ================= ================= =======

Saleae validation of the safer high-margin dwell point,
``state32-dsramcache-copy10plane-clkout-regcount-dwell320``, showed the same
clean row shape as dwell0:

* remote counter: 314.997 FPS per panel, 1,259.987 aggregate FPS
* source traffic: 90,112 bytes per frame, 27.070 MiB/s / 28.385 MB/s
* Saleae: exactly ``clocks_between_lat=64/64/64``
* ``clocks_between_lat_non_nominal=expected:64 count:0 total:14820``
* no in-row CLK rise periods, high phases or low phases above 400 ns
* long gaps only in the row-tail low phase: 14,820 over 400 ns
* ``lat_without_oe_high=1``, again a single startup/capture-boundary class
  event rather than a steady-state row-shape error

An 11-register copy experiment then reduced the per-plane copy overhead.  The
old ``USE_COPY10`` loop copies 8 KiB as 204 ten-word bursts plus an eight-word
tail while preserving the plane counter in ``lr``.  ``USE_COPY11`` stores the
plane counter in scratch SRAM, copies 8 KiB as 186 eleven-word bursts plus a
two-word tail using ``lr`` as a data register, then reloads the plane counter.
This keeps the same ordered ``RIO_OUT`` scan and the same 90,112-byte
per-frame source traffic, but lowers loop overhead enough to move the target
edge materially.

================= ================= ================= =======
COPY11 dwell      FPS per panel     Aggregate FPS     Verdict
================= ================= ================= =======
348               402.634           1610.536          PASS
352               399.300           1597.198          PASS
360               392.720           1570.882          PASS
480               314.314           1257.254          PASS
504               302.316           1209.262          PASS
508               300.387           1201.547          PASS
512               298.648           1194.593          MISS
520               294.649           1178.595          MISS
================= ================= ================= =======

Saleae validation of
``state32-dsramcache-copy11plane-clkout-regcount-dwell360`` confirmed that the
copy11 speedup was not a frame-counter artifact:

* remote counter: 392.720 FPS per panel, 1,570.882 aggregate FPS
* source traffic: 90,112 bytes per frame, 33.749 MiB/s / 35.389 MB/s
* Saleae: exactly ``clocks_between_lat=64/64/64``
* ``clocks_between_lat_non_nominal=expected:64 count:0 total:18471``
* no in-row CLK rise periods, high phases or low phases above 400 ns
* logic and remote aggregate FPS agreed within about 0.3%

The highest measured passing point is now
``state32-dsramcache-copy11plane-clkout-regcount-dwell508``:

* remote counter: 300.387 FPS per panel, 1,201.547 aggregate FPS over 5 s
* source traffic: 90,112 bytes per frame, 25.814 MiB/s / 27.068 MB/s
* Saleae: exactly ``clocks_between_lat=64/64/64``
* ``clocks_between_lat_non_nominal=expected:64 count:0 total:14133``
* no in-row CLK rise periods, high phases or low phases above 400 ns
* long gaps only in the row-tail low phase: 14,134 over 400 ns
* ``lat_without_oe_high=1``, a single startup/capture-boundary class event

This means the current no-PIO full-PWM11 direct-RIO path can cross the
four-panel 1200 Hz aggregate goal with clean row timing, but dwell508 has only
about 0.13% counter margin.  Copy11 dwell480 is the safer high-brightness
working baseline at about 1,257 aggregate FPS.  Dwell512 is close enough that a
small reduction in row-tail overhead or copy scheduling would probably recover
it.

A follow-up ``USE_BATCH10`` scan experiment tried to use the 10-register pixel
batch with the same copy11 path.  Counter-only measurements looked promising
(``dwell524`` reported about 300.995 FPS per panel), but Saleae rejected the
candidate: ``clocks_between_lat`` collapsed to ``0/18/64``,
``clocks_between_lat_non_nominal`` was 33,866 out of 37,410, and the capture
showed many in-row CLK stalls plus LAT/OE/address transitions inside rows.
Switching the ordered-clock scratch register from ``r5`` to ``lr`` did not fix
the signal shape.  Do not promote the batch10 scan path until its row-state
register use is audited; the valid promoted scan remains copy11 plus
``USE_LOW_PREFETCH4`` plus ``USE_ROW_REGCOUNT_R7``.

Control-line proof work
-----------------------

Throughput and row-count checks are not enough for HUB75 correctness.  The
control contract that has to hold for a full PWM11 runtime is:

* every LAT-to-LAT interval contains exactly 64 shifted CLK pulses;
* LAT only rises while OE is blanked high;
* the wired row address bus ``A/B/C/D`` advances in modulo-16 row order
  (``E`` is not wired to the Saleae);
* the row address observed during the 64 shifted clocks is stable;
* address changes happen while the output is blanked, not while OE is
  active-low;
* the proof is done on the no-PIO core1 ``PROC_RIO`` path, not via PIO.

``rp1_hub75_control_check.py`` now implements those checks against Saleae raw
``digital.csv`` exports.  Running it on the previously promoted
``state32-dsramcache-copy11plane-clkout-regcount-dwell508`` capture showed that
the high-level LAT cadence was clean, but it was not a strict control proof:

* ``rows_bad_clock_count=0``
* ``lat_not_while_oe_blank=0``
* ``bad_addr_sequence_mod16=0``
* debug on the first bad interval showed the first shifted clock could still
  observe the previous row address before the bus settled

The root cause is the fast ``PIX`` sequence used by the throughput candidates:
it writes ``data | CLK`` first and then writes ``data``.  That keeps row counts
and LAT cadence clean, but the data/address transition and the clock rising
edge are launched by the same ``RIO_OUT`` store.  For control proof, the row
address must be staged before the first shifted clock.

Two control-specific experiments were added:

* ``USE_DATA_SETUP_BEFORE_CLK`` writes every pixel word with CLK low before the
  clock-high write.  This proved too disruptive in the current unrolled worker:
  Saleae saw extra LAT/OE/address transitions even though the counter remained
  fast.  Do not promote this variant without further register-state auditing.
* ``USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK`` writes the first word of each row
  with CLK low before the existing fast scan loop.  This targets the wired
  control problem directly: ``A/B/C/D`` and OE are staged before the first row
  clock, without adding a third write to every pixel.

The row-address setup candidates currently build, dry-run validate, and pass
counter checks:

================= ================= ================= =======
Candidate         FPS per panel     Aggregate FPS     Verdict
================= ================= ================= =======
addrsetup dwell480 314.324          1257.295          PASS
addrsetup dwell508 300.324          1201.297          PASS
================= ================= ================= =======

The Saleae was not visible to either automation or the Logic MCP during this
part of the run (both reported no connected devices), so the addrsetup variants
are not yet promoted.  The next required step is a Saleae capture of
``state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell508`` and a
passing ``rp1_hub75_control_check.py`` result.  If dwell508 is too close to the
edge in repeated captures, use dwell480 as the control-safe baseline.

Those numbers mean 300 Hz per panel for four parallel panels is plausible on the
current no-PIO direct-RIO path.  A stricter 1200 Hz single-panel full-PWM target
is not yet met by the per-plane compact or expanded payloads; reaching that
requires avoiding per-plane expansion/copy on the critical path or reducing the
number of PWM passes.

Reduced PWM-depth probes show the current worker can cross the strict 1200 Hz
line if fewer bitplanes are acceptable:

* ``state32-dsramcache-copy10plane-clkout-regcount-frame6-dwell0`` measured
  about 1236 Hz per panel and about 60.7 MB/s of shared-SRAM payload.  This
  removes copy-time LAT clearing and relies on the ``RP1H_STREAM_STATE32``
  producer never setting LAT in pixel words.  Saleae showed 64 clocks between
  LAT pulses and no in-row CLK stalls.  The remaining ``lat_without_oe_high=1``
  event is startup-class and should be eliminated in the stable start sequence.
  A temporary safe-start experiment made the RP1 frame counter disagree with the
  captured row cadence, so it is not part of the promoted candidate.
  PWM7 probes with 8-row unrolling reached only about 1104 Hz, and the larger
  16-row macro expansion variant started but did not advance the frame counter.
  Reaching PWM7 at 1200 Hz therefore needs a different scan/copy algorithm, not
  just less row-loop bookkeeping.
* ``state32-dsramcache-copyplane-copylatclr-clkout-regcount-frame5-dwell0``
  measured about 1331 Hz per panel and about 54.5 MB/s of shared-SRAM payload.
  Saleae showed 64 clocks between LAT pulses, no in-row CLK stalls, and
  ``lat_without_oe_high=0``.
* ``rgb6-dsramcache-expandplane-clkout-nonop-regcount-frame4-dwell0`` measured
  about 1317 Hz per panel and about 10.8 MB/s of shared-SRAM payload.  Saleae
  showed 64 clocks between LAT pulses and no in-row CLK stalls; the remaining
  ``lat_without_oe_high=1`` is the same startup-class event seen on other RGB6
  candidates.

The stricter source-pointer benchmark is
``state32-dsramcache-copy10plane-srcptr-clkout-regcount-frame6-dwell0``.  It
uses the same PWM6 copy10/RIO timing loop, but consumes six consecutive 8 KiB
``STATE32`` planes from shared SRAM instead of recopying the same 8 KiB plane
for every PWM pass.  That is closer to the real driver ABI, where the host
publishes plane-sized blocks.  The 64 KiB prototype SRAM window is too small to
hold six planes plus the legacy payload/status/control words without overlap,
so this candidate seeds ``0x0000..0xbfff`` after the worker has copied itself
to local ISRAM and moves the live counter/control/scratch words to
``0xf004..0xf018``.  It is intentionally guarded by
``RP1_HUB75_ALLOW_LOW_SRAM_OVERWRITE=1`` because it can corrupt firmware or
launcher scratch on that boot; run it only after a manual power cycle, and
expect another manual power cycle before the next launch.  A smaller
``state32-dsramcache-copy10plane-srcptr-clkout-regcount-frame2-dwell0`` smoke
test uses ``0xb000..0xefff`` to validate the source-pointer machinery without
clobbering the launcher-critical low window, but it is not a useful refresh-rate
target.

Host packing result
===================

The temporary ``rp1-hub75`` module built against the ``totem1`` kernel headers
and the new stream ioctl paths were exercised through ``rp1_hub75_pack``.
Kernel-side RGB888 packing is not the current limiter:

* ``RP1H_STREAM_STATE32`` at PWM5 measured about 10.8k frame groups/s.
* ``RP1H_STREAM_STATE32`` at PWM6 measured about 9.0k frame groups/s.
* ``RP1H_STREAM_RGB6_BYTE`` at PWM4 for four panels measured about 4.1k frame
  groups/s.
* ``RP1H_STREAM_RGB6_BYTE`` at PWM11 for four panels measured about 1.3k frame
  groups/s.

A four-panel RGB6 byte full frame at PWM11 is 90,112 bytes and therefore does
not fit wholly in a 64 KiB shared-SRAM window; the stable streamer ABI needs
plane-sized blocks or a ring.  The driver now reports ``words_per_row_plane``
and ``bytes_per_row_plane`` so the worker can consume that plane-sized stride
directly instead of reverse-engineering it from geometry.

Open measurements
=================

2026-04-28 edge-quality and compact-RGB6 pivot
==============================================

The Saleae wiring was revalidated after the probe changes with a
``PROC_RIO`` pinwalk using unique pulse widths.  The control mapping is still:

====== ====== ==========
Signal GPIO   Saleae ch
====== ====== ==========
CLK    17     0
LAT    21     1
OE     18     2
A      22     3
B      26     4
C      27     5
D      20     6
====== ====== ==========

Channel 7 was not connected during this wiring pass.  The pinwalk is important
because later all-channel captures could otherwise be misread as control
ordering failures.

The RP1 pad register definition was checked against the RP1 peripheral
datasheet: pad bit 0 is ``SLEWFAST`` and bits 5:4 select 2/4/8/12 mA drive
strength.  Fast-slew drive-only variants did not materially improve the
``STATE32 copy11`` edge counts, and slow-slew/8 mA variants were either neutral
or worse.  The relevant tested variants all remained above the four-panel
1200 Hz aggregate goal:

============================================== ================= =================
Candidate                                      FPS per panel     Aggregate FPS
============================================== ================= =================
addrsetup dwell480, 12 mA fast                 313.986           1255.944
addrsetup dwell480, addr/RGB 8 mA fast         314.653           1258.611
addrsetup dwell480, all 8 mA fast              313.984           1255.937
addrsetup dwell480, addr/RGB 4 mA fast         313.985           1255.942
addrsetup dwell480, all 12 mA slow             313.986           1255.943
addrsetup dwell480, all 8 mA slow              313.986           1255.943
addrsetup dwell480, CLK fast 8 mA/control slow 313.985           1255.942
============================================== ================= =================

The threshold sweep is a stronger clue than the drive-strength sweep.  At a
1.2 V Saleae threshold, non-clock chatter increased; at 3.3 V it decreased
substantially but did not vanish.  A pure CLK-only ``PROC_RIO`` loop produced
zero transitions on LAT/OE/A/B/C/D, so the analyzer channels are not simply
cross-triggering from CLK alone.

The no-address/zero-RGB experiment exposed a more important correctness issue
with the ``STATE32 copy11`` path.  The shared SRAM rowplane at ``0xc000``
contained only ``0x00040000`` (OE set), but the scanner still reported address
transitions.  The reason is architectural, not just electrical: the current
``copy11`` benchmark copies eleven 8 KiB STATE32 planes, while the prototype
seed path only publishes one 8 KiB plane in the 64 KiB shared-SRAM window.
Later planes can therefore read stale/out-of-window SRAM.  Treat ``copy11`` as
a throughput/edge benchmark only, not as a correctness-proof PWM11 renderer.

The correctness path is now the compact RGB6 refill-plane worker.  It publishes
only one 2 KiB RGB6 frame in shared SRAM, expands locally on core1 into DSRAM,
then scans from the local STATE32 cache.  This matches the product direction:
minimize AP-to-RP1 traffic and generate as much display state locally as
possible.

Fresh compact-RGB6 counter results:

============================================== ================= ================= =======
Candidate                                      FPS per panel     Aggregate FPS     Verdict
============================================== ================= ================= =======
rgb6 expandframe dwell0                        1193.947          4775.786          PASS
rgb6 expandframe nonop dwell0                  1495.264          5981.057          PASS
rgb6 expandplane nonop PWM11 dwell0            479.312           1917.248          PASS
rgb6cache refillplane dwell24                  471.979           1887.915          PASS
rgb6cache refillplane dwell224                 315.319           1261.274          PASS
rgb6cache refillplane dwell240                 306.652           1226.609          PASS
rgb6cache refillplane dwell252                 300.989           1203.956          PASS
============================================== ================= ================= =======

The dwell252 Saleae capture is the current best 300 Hz-class result:

* remote counter: ``per_panel_fps=300.989``, ``aggregate_fps=1203.954``;
* ``lat_without_oe_high=0``;
* ``CLK high_ns=8.0/8.0/88.0`` at 125 MS/s;
* all long CLK stalls are low-phase dwell
  (``logic_stall_phase_400ns=high:0 low:14151``).

This is closer to the actual four-panel product target than the faster
``STATE32 copy11`` runs because it uses only 2 KiB/frame of shared-SRAM traffic
and does not depend on fitting a full 90 KiB PWM11 STATE32 frame in the
prototype SRAM window.

Follow-up edge-quality work refined that candidate further:

* Solid RGB6 seeding was added to ``rp1_hub75_seed_rgb6_bytes`` via
  ``RP1_HUB75_SEED_SOLID=black|red|green|blue|white|yellow|cyan|magenta``.
  With ``solid=black``, apparent address-line edges dropped sharply compared to
  the normal patterned frame.  This indicates much of the remaining A/B/C/D
  chatter is caused by simultaneous RGB switching and the test wiring, not by
  the row scheduler changing address during a shifted row.
* RGB-only pad reductions were tested with the control pins left at 12 mA fast.
  ``PAD_CTRL_RGB=0x52`` (4 mA, slow slew) reduced apparent control chatter while
  preserving the 300 Hz rate.  ``PAD_CTRL_RGB=0x42`` (2 mA, slow slew) reduced
  it further, but should be treated as experimental until RGB pins are probed at
  the panel input or the display is visually validated.
* The original LAT pulse was only one 125 MS/s sample wide.  Adding
  ``LAT_PULSE_NOPS=4`` widened LAT to about 24 ns.  This makes LAT visible and
  stable at 250 MS/s while keeping the target rate.

Current 300 Hz-class edge candidates:

=================================== ================= ================= ===========================
Candidate                           FPS per panel     Aggregate FPS     Notes
=================================== ================= ================= ===========================
dwell252                            300.989           1203.956          8 ns LAT, 12 mA RGB
dwell252 rgb4slow                   300.995           1203.979          lower RGB coupling
dwell252 rgb4slow lat4              300.496           1201.985          conservative best
dwell252 rgb2slow lat4              300.483           1201.930          lowest coupling, experimental
dwell252 rgb4slow addr2slow lat4    300.494           1201.977          safer reduced-control-drive
dwell252 rgb2slow addr2slow lat4    300.619           1202.476          lowest chatter, experimental
=================================== ================= ================= ===========================

The prior 250 MS/s baseline capture was
``rgb6cache-refillplane-fastpad-unroll8-dwell252-rgb4slow-lat4``:

* ``CLK high_ns=4.0/4.0/12.0``;
* ``CLK low_ns=4.0/4.0/147072.0``;
* ``logic_in_row_clk=rise_period_over_100ns:0 rise_period_over_200ns:0 rise_period_over_400ns:0``;
* ``lat_width_ns=24.0/24.0/28.0``;
* ``lat_to_next_clk_ns=3876.0/3880.0/147056.0``;
* ``logic_stall_phase_400ns=high:0 low:14140``;
* remote counter over 8 seconds:
  ``per_panel_fps=300.496``, ``aggregate_fps=1201.985``.

A two-channel CLK/LAT capture of the same candidate at 500 MS/s confirmed that
the clock edges are not an artifact of the 250 MS/s seven-channel limit:

* ``CLK high_ns=2.0/6.0/12.0``;
* ``CLK low_ns=4.0/6.0/147072.0``;
* ``CLK rise_period_ns=8.0/12.0/147076.0``;
* no CLK high pulse exceeded 100 ns;
* the long low pulses correspond to row dwell/blanking, as expected.

The corresponding ``rgb2slow-lat4`` capture lowered apparent patterned-frame
address chatter further at the same cadence:

================================ ============= =============
Signal                           rgb4slow-lat4 rgb2slow-lat4
================================ ============= =============
A edges at 250 MS/s              85,255        74,363
B edges at 250 MS/s              152,611       139,795
C edges at 250 MS/s              54,450        44,579
D edges at 250 MS/s              90,926        84,715
================================ ============= =============

Address-only pad reduction is a better software-side edge knob than isolated
OE/LAT stores.  Address lines change only at row boundaries, so slowing them
does not affect the shifted RGB/CLK critical path.  With CLK/LAT/OE kept at
12 mA fast and LAT kept at 24 ns, reducing address pads to 2 mA slow
substantially lowered apparent A/B/C/D transitions while retaining the target
rate:

====================================== ============= ============= ============= ============= ============
Candidate                              A/lat         B/lat         C/lat         D/lat         Aggregate FPS
====================================== ============= ============= ============= ============= ============
rgb4slow-lat4                          6.030         10.803        3.854         6.434         1201.949
rgb4slow-addr2slow-lat4                3.991         8.223         2.788         4.674         1201.977
rgb2slow-addr2slow-lat4                2.946         7.402         1.309         4.055         1202.476
====================================== ============= ============= ============= ============= ============

``rgb4slow-addr2slow-lat4`` is the current conservative edge candidate:
address pins are slowed because they have generous setup time, while RGB stays
at 4 mA slow rather than the more marginal 2 mA setting.  The all-2 mA
address/RGB version is the lowest-chatter software result so far, but remains
experimental until the RGB pins are probed at the panel input or visually
validated.  Both address-slow candidates preserve the same clock quality:
250 MS/s captures reported ``CLK high_ns=4.0/4.0/12.0``, no in-row clock gaps
over 100 ns, and 24 ns LAT pulses.

A follow-up widened-CLK experiment added one instruction of hold time after the
CLK-high ``PROC_RIO_XOR`` store (``USE_CLK_SET_NOP``).  The old dwell value
misses the target because the extra instruction is paid on every pixel clock,
but retuning the dwell lands back on the desired 300 Hz class:

=============================================================== ================= ================= ==============
Candidate                                                       FPS per panel     Aggregate FPS     Verdict
=============================================================== ================= ================= ==============
rgb4slow addr2slow lat4 clknop dwell252                         293.487           1173.947          MISS
rgb4slow addr2slow lat4 clknop dwell238                         299.988           1199.952          MISS
rgb4slow addr2slow lat4 clknop dwell237                         300.620           1202.480          PASS
rgb2slow addr2slow lat4 clknop dwell237                         300.620           1202.481          PASS
rgb4slow addr2slow lat4 clknop dwell220                         308.987           1235.948          PASS
=============================================================== ================= ================= ==============

The ``dwell237`` version is now the best near-300-Hz clock-edge candidate.  Its
250 MS/s seven-channel capture with conservative 4 mA slow RGB measured:

* ``CLK high_ns=8.0/12.0/12.0``;
* ``CLK low_ns=4.0/4.0/146872.0``;
* ``CLK in_row_rise_period_ns=12.0/16.0/72.0``;
* no in-row CLK high, low, or rise-period gaps over 100 ns;
* ``lat_width_ns=24.0/24.0/28.0``;
* ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* long stalls remain low-phase only;
* normalized apparent address activity improves to about A/LAT=3.88,
  B/LAT=5.38, C/LAT=1.59 and D/LAT=3.02 on the patterned RGB6 frame.

The matching experimental 2 mA slow RGB version preserved the same clock and
frame-rate result while reducing apparent address activity further:

* ``CLK high_ns=8.0/12.0/12.0``;
* no in-row CLK high, low, or rise-period gaps over 100 ns;
* ``lat_width_ns=24.0/24.0/28.0``;
* normalized apparent address activity A/LAT=2.59, B/LAT=4.67, C/LAT=1.17,
  D/LAT=2.12.

Use ``rgb4slow addr2slow lat4 clknop dwell237`` as the conservative
near-300-Hz edge candidate.  Use ``rgb2slow addr2slow lat4 clknop dwell237`` as
the current lowest-chatter software candidate pending RGB-pin probing or visual
validation on the panel.

CLK pad drive was then swept while keeping the same ``rgb2slow``/``addr2slow``
data path and the same ``dwell237`` timing.  This isolates signal-integrity
effects from scheduling effects:

=============================================================== ================= ================= ==========================
Candidate                                                       FPS per panel     Aggregate FPS     Logic verdict
=============================================================== ================= ================= ==========================
CLK 12 mA fast, RGB/address 2 mA slow                           300.620           1202.481          PASS
CLK 8 mA fast, RGB/address 2 mA slow                            300.488           1201.953          PASS
CLK 4 mA fast, RGB/address 2 mA slow                            300.624           1202.498          PASS
CLK/LAT/OE 4 mA fast, RGB/address 2 mA slow                     300.624           1202.494          PASS
CLK 4 mA fast, LAT/OE/RGB/address 2 mA                          300.623           1202.493          PASS
CLK 4 mA fast, LAT/OE/RGB/address 2 mA slow                     300.748           1202.991          PASS
CLK 8 mA slow, LAT/OE/RGB/address 2 mA slow                     300.622           1202.489          PASS
CLK 4 mA slow, LAT/OE/RGB/address 2 mA slow                     300.490           1201.960          MISS
CLK 2 mA fast, RGB/address 2 mA slow                            300.492           1201.968          MISS
=============================================================== ================= ================= ==========================

The 4 mA fast CLK variant is the lowest-drive clock candidate that still passed
the Saleae row-structure checks:

* ``CLK high_ns=8.0/12.0/12.0``;
* no in-row CLK high, low, or rise-period gaps over 100 ns;
* ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* ``lat_width_ns=24.0/24.0/28.0``;
* normalized apparent address activity A/LAT=2.59, B/LAT=4.35, C/LAT=1.19,
  D/LAT=1.93.

Reducing LAT/OE as well is safe in the current wiring.  The best measured
low-drive control candidate is
``rgb2slow addr2slow clk4fast latoe2slow lat4 clknop dwell237``:

* 8-second RP1 counter: 300.748 Hz per panel, 1202.991 Hz aggregate;
* ``CLK high_ns=8.0/12.0/12.0``;
* ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* no in-row CLK high, low, or rise-period gaps over 100 ns;
* ``lat_width_ns=24.0/24.0/28.0``;
* normalized apparent address activity per LAT edge A=2.508, B=4.222, C=1.177,
  D=1.818.

Slow-slew CLK is not preferred.  8 mA slow CLK technically passes row structure
but is not cleaner than 4 mA fast CLK (A=2.527, B=4.455, C=1.169, D=1.932).
4 mA slow CLK is rejected because the analyzer saw 96 non-nominal LAT intervals
(``clocks_between_lat=63/64/64``), so the safe conclusion is that CLK should
keep fast slew at this rate.

The 2 mA fast CLK variant is rejected even though the RP1-side frame counter
still passes.  The analyzer only saw ``clocks_between_lat=51/61/64`` with 8301
non-nominal intervals out of 10619, which means the clock edge no longer has
enough margin for the measured setup.  The measurement scripts now include the
``clocks_between_lat_non_nominal`` count in the timing verdict so this failure
mode cannot be hidden by the remote frame counter.

Two wider-clock code-shape experiments were also tried:

* ``USE_CLK_SET_NOP4`` with 2 mA fast CLK, intended to rescue the failed 2 mA
  CLK setting by holding CLK high longer.  ``dwell120`` and ``dwell80`` both
  launched and reported their status magic, but the frame counter remained
  zero.  The generated image grows to about 11 KiB, so this branch is not a
  valid product candidate without first reworking the local code/cache layout.
* explicit ``RIO_OUT`` clocking (write data, write data|CLK, write data) with
  the current 4 mA fast CLK and 2 mA slow LAT/OE/RGB/address pads.  The retuned
  ``dwell228`` version measured 301.247 Hz per panel over 8 seconds, but the
  logic capture saw only ``clocks_between_lat=55/56/56``.  It reduced apparent
  address activity (A=1.714, B=1.847, C=0.832, D=0.767), but it is rejected
  because the row clock count is wrong.  Adding one ``USE_CLK_OUT_NOP`` to that
  explicit-clock path also launched but did not increment the frame counter,
  again pointing at code-size/layout pressure.

The current best working edge candidate is therefore still the compact
``PROC_RIO_XOR`` clock path with one high-hold NOP and the pad mix
``CLK=4 mA fast, LAT/OE/RGB/address=2 mA slow``.

Follow-up work found a better code shape: replace the 8-row unrolled scan body
with the existing row-counted loop (``USE_ROW_REGCOUNT_R7``).  The original
unroll8 one-NOP payload is just under the local ISRAM limit at 8024 bytes, while
the unroll8 two-NOP payload grows to 9048 bytes and launches without ever
incrementing the frame counter.  The row-counted versions are much smaller:
about 2844 bytes for one-NOP and 2972 bytes for two-NOP.  That gives enough
headroom to hold CLK high longer without colliding with the local code/cache
layout.

The row-counted one-NOP version is not good enough on its own: it runs at the
same 300 Hz class rate, but the analyzer reported 441 non-nominal
``clocks_between_lat`` intervals.  The row-counted two-NOP version retuned to
``dwell215`` is the new best measured edge candidate:

=============================================================== ================= ================= ==========================
Candidate                                                       FPS per panel     Aggregate FPS     Logic verdict
=============================================================== ================= ================= ==========================
unroll8, one-NOP, dwell237                                      300.748           1202.991          PASS
unroll8, two-NOP, dwell223                                      0.000             0.000             MISS
rowloop, one-NOP, dwell237                                      300.489           1201.957          MISS
rowloop, two-NOP, dwell217                                      299.747           1198.986          MISS
rowloop, two-NOP, dwell215                                      300.746           1202.986          PASS
rowloop, two-NOP, dwell215, CLK 2 mA fast                       300.746           1202.985          MISS
rowloop, two-NOP, dwell215, CLK 8 mA fast                       300.746           1202.985          PASS
rowloop, two-NOP, dwell215, CLK 12 mA fast                      300.746           1202.985          PASS
rowloop, three-NOP, dwell193                                    300.996           1203.985          MISS
=============================================================== ================= ================= ==========================

``rowloop dwell215 clknop2`` measured:

* payload size 2972 bytes;
* ``CLK high_ns=12.0/16.0/16.0``;
* ``CLK in_row_rise_period_ns=16.0/20.0/76.0``;
* no in-row CLK high, low, or rise-period gaps over 100 ns;
* ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* ``lat_width_ns=24.0/24.0/28.0``;
* normalized apparent address activity per LAT edge A=0.799, B=1.202, C=0.454,
  D=0.529;
* structural control check still reports sampled address chatter on 765 rows,
  but reports zero bad clock counts, zero LAT while OE is unblanked, zero bad
  address sequence steps, and zero address/CLK edges while OE is active.

A 500 MS/s CLK/LAT-only capture of the same candidate confirmed the clock width
without the seven-channel sample-rate limit:

* ``CLK high_ns=14.0/16.0/16.0``;
* ``CLK low_ns=4.0/4.0/146516.0``;
* ``CLK in_row_rise_period_ns=18.0/20.0/76.0``;
* no in-row CLK periods over 100 ns;
* ``clocks_between_lat=64/64/64`` with zero non-nominal intervals;
* ``lat_width_ns=24.0/24.0/26.0``.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell215-rgb2slow-addr2slow-
clk12fast-latoe2slow-lat4-clknop2`` as the current best near-300-Hz direct-RIO
edge candidate.  It preserves the no-PIO SRAM/direct ``PROC_RIO`` runtime path,
keeps the target refresh rate, and gives the cleanest measured control edges so
far.

With the row-counted two-NOP shape, CLK pad drive was swept again:

* 2 mA fast CLK still fails despite the wider high pulse.  It passes the RP1
  frame counter, but the 250 MS/s logic capture reports
  ``clocks_between_lat=50/57/64`` with 12,044 non-nominal intervals and many
  in-row CLK periods over 100 ns.
* 4 mA fast CLK passes and was the previous best.
* 8 mA fast CLK also passes and is slightly cleaner than 4 mA fast in the
  current wiring: A=0.779, B=1.183, C=0.427, D=0.500 edge ratios per LAT edge,
  versus A=0.799, B=1.202, C=0.454, D=0.529 for 4 mA fast CLK.
* 12 mA fast CLK also passes and is the best measured CLK-drive point so far:
  A=0.767, B=1.199, C=0.401, D=0.497.  It improves A/C/D versus 8 mA while B is
  effectively tied, and it preserves exact row clock counts.

The 12 mA fast CLK version also passed a 500 MS/s CLK/LAT-only capture:

* ``CLK high_ns=14.0/14.0/16.0``;
* ``CLK low_ns=4.0/6.0/145534.0``;
* ``CLK in_row_rise_period_ns=18.0/20.0/76.0``;
* no in-row CLK periods over 100 ns;
* ``clocks_between_lat=64/64/64`` with zero non-nominal intervals;
* ``lat_width_ns=24.0/24.0/26.0``.

A three-NOP high-hold variant was then tested on the same row-counted shape.
It fits comfortably at 3100 bytes and the RP1-side 8-second counter passes at
300.996 Hz per panel, but the Saleae verdict fails:

* ``CLK high_ns=20.0/20.0/48.0``;
* ``CLK in_row_rise_period_ns=24.0/24.0/108.0``;
* 12 in-row rise periods exceed 100 ns;
* ``clocks_between_lat=63/64/64`` with 22 non-nominal intervals;
* apparent address activity improves again (A=0.651, B=1.014, C=0.224,
  D=0.483), but the row clock-count errors make it unsafe.

That sets the useful high-hold boundary: two NOPs is the current safe maximum
for CLK high hold at the 300 Hz target on this wiring; three NOPs starts to
create observable row-count errors.

The strict control checker still reports ``rows_with_addr_change_during_64_clks``
on roughly half the rows for patterned captures, but the same capture reports
zero bad clock counts, zero LAT while OE is unblanked, zero bad modulo-16 address
steps, zero address edges while OE is active, and zero CLK edges while OE is
active.  Treat that strict address-stability failure as an analyzer/chatter
diagnostic rather than evidence that the row scheduler is changing address
during active output.

External HUB75 driver practice lines up with this direction: existing DMA
drivers expose latch blanking around LAT/OE transitions, and practical HUB75
notes emphasize that RGB is the clocked bus while address, OE and LAT need
stable row/latch timing rather than per-clock movement.

An isolated-LAT experiment using ``RIO_SET``/``RIO_CLR`` for LAT instead of
full ``RIO_OUT`` bus writes was also tested:

======================================================= ================= =================
Candidate                                               FPS per panel     Aggregate FPS
======================================================= ================= =================
rgb4slow lat4 setclr dwell252                           299.484           1197.937
rgb4slow lat4 setclr dwell250                           300.484           1201.937
rgb4slow lat4 setclr dwell248                           301.484           1205.936
======================================================= ================= =================

The retuned ``dwell250``/``dwell248`` versions recover the 1200 Hz aggregate
target and keep in-row CLK gaps clean, but the captured LAT width becomes less
uniform (``4.0/40.0/40.0`` ns at 250 MS/s) and the apparent address-edge ratios
are not materially better than the simpler non-SETCLR ``rgb4slow-lat4`` path.
For now, keep SET/CLR LAT as an experiment rather than the recommended baseline.

An isolated-OE experiment using ``RIO_CLR``/``RIO_SET`` for OE was also tested.
Like isolated LAT, it adds more boundary stores and does not improve the
observed address-edge ratios enough to justify the complexity.  The retuned
``dwell248`` OE-SET/CLR candidate passes the target at about 1203.943 aggregate
fps, but ``rgb4slow-addr2slow-lat4`` is cleaner and simpler.

The next useful scope captures are:

* ``PROC_RIO`` external-row batch-clear with a full 11-plane frame
  marker,
* host-side double-buffer/ring seeding into the ``0x2000c000``-class SRAM
  window,
* measure whether PWM10 or PWM9 satisfies the brightness/quality target,
* test multiple physical output groups in parallel if wiring allows it.

2026-04-28 follow-up: setup-before-CLK edge refinement
------------------------------------------------------

The LAT/OE drive sweep on the row-counted, two-NOP, 12 mA fast CLK baseline
showed that LAT/OE strength is not the limiting edge-quality knob:

=============================================================== ================= ======================= ==========================
Candidate                                                       Aggregate FPS     Edge ratios A/B/C/D    Notes
=============================================================== ================= ======================= ==========================
LAT/OE 2 mA slow, address 2 mA slow                             1202.985          0.767/1.199/0.401/0.497 PASS
LAT/OE 4 mA slow, address 2 mA slow                             1201.936          0.771/1.200/0.398/0.499 PASS
LAT/OE 8 mA slow, address 2 mA slow                             1201.940          0.778/1.197/0.390/0.500 PASS, one LAT/OE sample warning
LAT/OE 12 mA slow, address 2 mA slow                            1201.943          0.781/1.200/0.394/0.505 PASS, one LAT/OE sample warning
=============================================================== ================= ======================= ==========================

The 12 mA LAT/OE version also passed a 500 MS/s CLK/LAT-only capture
(``CLK high_ns=14.0/14.0/16.0``,
``CLK in_row_rise_period_ns=18.0/20.0/76.0``,
``clocks_between_lat=64/64/64``), but it did not improve the control-line
shape over 4 mA LAT/OE.  Keep 4 mA slow LAT/OE as the better compromise because
it had no strict ``lat_not_while_oe_blank`` failures and did not worsen the
address-line edge ratios.

Address pad drive was then swept while holding 12 mA fast CLK and 4 mA slow
LAT/OE.  Stronger address drive made the analyzer-visible address chatter worse:

=============================================================== ================= ======================= =============================
Candidate                                                       Aggregate FPS     Edge ratios A/B/C/D    Strict addr-change rows
=============================================================== ================= ======================= =============================
address 2 mA slow                                               1201.936          0.771/1.200/0.398/0.499 about 737-741 in earlier captures
address 4 mA slow                                               1201.943          1.037/1.443/0.642/0.644 1133
address 8 mA slow                                               1201.946          1.279/1.654/0.823/0.732 1319
address 12 mA slow                                              1201.949          1.456/1.764/0.865/0.745 2085
=============================================================== ================= ======================= =============================

That makes 2 mA slow address pads the clear choice for this wiring.  The next
knob was timing rather than pad strength: add a small setup gap after writing
the full data word and before toggling CLK high.  This gives the bus a little
more time to settle before the sampling edge, at the cost of a slower in-row
CLK period.  Dwell was reduced to preserve the 300 Hz-class frame rate.

=============================================================== ================= ================= ======================= =============================
Candidate                                                       FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Strict addr-change rows
=============================================================== ================= ================= ======================= =============================
no pre-CLK setup, dwell215                                      300.484           1201.936          0.771/1.200/0.398/0.499 about 737-741
one pre-CLK NOP, dwell190                                       302.486           1209.946          0.709/1.024/0.320/0.494 444
two pre-CLK NOPs, dwell165                                      303.988           1215.951          0.723/0.976/0.302/0.509 447
one pre-CLK NOP, dwell195                                       299.988           1199.951          not captured            counter MISS
one pre-CLK NOP, dwell194                                       300.487           1201.948          0.713/1.025/0.315/0.493 330
=============================================================== ================= ================= ======================= =============================

The two-NOP setup candidate did not materially improve the strict address
diagnostic and slowed the in-row clock to a 32 ns median period.  The one-NOP
setup candidate at ``dwell194`` is the new best near-300-Hz edge candidate:

* 8-second counter: 300.495 Hz per panel, 1201.979 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=12.0/16.0/20.0``,
  ``CLK in_row_rise_period_ns=20.0/24.0/84.0``,
  zero in-row CLK periods over 100 ns,
  ``clocks_between_lat=64/64/64`` with zero non-nominal rows,
  ``lat_width_ns=24.0/24.0/28.0``,
  ``lat_without_oe_high=0``;
* strict control checker still fails only the diagnostic
  ``rows_with_addr_change_during_64_clks`` field, now reduced to 330 rows, while
  reporting zero bad clock counts, zero LAT while OE is unblanked, zero bad
  modulo-16 address steps, zero address edges while OE is active, and zero CLK
  edges while OE is active;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=14.0/16.0/18.0``,
  ``CLK low_ns=6.0/8.0/145224.0``,
  ``CLK in_row_rise_period_ns=22.0/24.0/82.0``,
  zero in-row periods over 100 ns, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell194-rgb2slow-addr2slow-
clk12fast-latoe4slow-lat4-preclk1-clknop2`` over the prior dwell215 baseline
when edge quality matters.  It trades the fastest 20 ns median in-row CLK period
for a 24 ns median period, but it stays on target at 300 Hz per panel and gives
the cleanest measured seven-channel control shape so far.

2026-04-28 follow-up: RGB-only SET/CLEAR row-shift experiment
-------------------------------------------------------------

The next software edge-quality experiment stopped rewriting the row address bits
on every shifted pixel.  The public RP1 peripherals documentation describes RIO
as four GPIO registers with atomic SET, CLEAR and XOR aliases, but no masked
full-register write.  The new opt-in path therefore uses this shape:

* full ``RIO_OUT`` once per row to stage address, LAT low, CLK low and OE high;
* per shifted pixel, ``RIO_CLR`` clears RGB plus CLK, ``RIO_SET`` applies only
  the RGB mask, then ``RIO_SET`` raises CLK;
* full ``RIO_OUT`` at row tail for LAT/OE control.

This keeps the runtime no-PIO and direct-``PROC_RIO``.  It also changes the
shared/local row cache from STATE32 words containing address/OE/RGB into
RGB-only words for the shift phase.

The first tuned candidate was
``rgb6cache-refillplane-fastpad-rowloop-dwell194-rgbonly-addr2slow-
clk12fast-latoe4slow-lat4-rgbsetclr-clknop2``:

* payload size 3244 bytes;
* 8-second counter: 300.495 Hz per panel, 1201.981 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=24.0/28.0/36.0``,
  ``CLK in_row_rise_period_ns=32.0/36.0/40.0``,
  zero in-row CLK rise periods over 100 ns,
  ``clocks_between_lat=64/64/64`` with zero non-nominal rows,
  ``lat_without_oe_high=0``;
* strict control checker on that capture reported
  ``rows_with_addr_change_during_64_clks=0``.  That is the first tested
  product-shaped path where the sampled row address stayed stable for every
  shifted row in the capture;
* the same checker still reported address-sequence errors at the exact LAT/row
  boundary.  A follow-up checker now also reports first-clock sampled address
  sequence.  The boundary errors appear to be analyzer-visible row-address edge
  noise, not active-row address movement, because active-row address changes
  were zero and address/CLK edges while OE active were also zero;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=24.0/26.0/34.0``,
  ``CLK low_ns=6.0/8.0/136302.0``,
  ``CLK in_row_rise_period_ns=32.0/34.0/38.0``,
  zero in-row periods over 100 ns, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Row-address guard variants with four and eight NOPs after the row-boundary
``RIO_OUT`` stage also passed the frame-rate target:

=============================================================== ================= ================= =========================
Candidate                                                       FPS per panel     Aggregate FPS     Control result
=============================================================== ================= ================= =========================
RGB-only SET/CLEAR, dwell194, no row guard                      300.488           1201.950          zero in-row addr changes
RGB-only SET/CLEAR, dwell190, four-NOP row guard                301.487           1205.950          first-clock seq errors down to 80
RGB-only SET/CLEAR, dwell186, eight-NOP row guard               302.988           1211.951          same as four-NOP guard
=============================================================== ================= ================= =========================

The row guards improved first-clock address-sequence diagnostics compared with
the no-guard RGB-only capture, but did not improve the overall control result
enough to promote them.  They also still showed sampled LAT/OE warnings in the
logic summary.  Keep the no-guard RGB-only SET/CLEAR candidate as a useful
correctness experiment because it proves address can be held stable during the
64 active clocks.  Keep the preclock full-``RIO_OUT`` dwell194 candidate as the
current balanced recommendation because it preserves a faster CLK period
(``24 ns`` median versus ``34-36 ns`` median) while meeting the 300 Hz target.

2026-04-28 follow-up: RGB-only SET/CLEAR without post-CLK NOPs
--------------------------------------------------------------

The RGB-only SET/CLEAR path was then retuned to remove the two post-CLK NOPs.
This keeps the desirable property that address bits are not rewritten during the
64 shifted clocks, but shortens the clock high time and row-shift period.

The tuned candidate is
``rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-
clk12fast-latoe4slow-lat4-rgbsetclr``:

* payload size 2988 bytes;
* 8-second counter: 300.745 Hz per panel, 1202.982 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=16.0/20.0/24.0``,
  ``CLK in_row_rise_period_ns=24.0/28.0/32.0``,
  zero in-row CLK rise periods over 100 ns,
  ``clocks_between_lat=64/64/64`` with zero non-nominal rows,
  ``lat_width_ns=24.0/24.0/28.0``;
* strict control checker passed for the first time:
  zero bad clock counts, zero LAT while OE is unblanked, zero bad LAT-sampled
  address sequence steps, zero bad first-clock address sequence steps, zero
  address edges while OE is active, zero CLK edges while OE is active, and
  ``rows_with_addr_change_during_64_clks=0``;
* address setup to first shifted clock improved materially:
  ``min_addr_to_first_clk_ns=60.0``;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=18.0/22.0/24.0``,
  ``CLK low_ns=6.0/8.0/136582.0``,
  ``CLK in_row_rise_period_ns=26.0/30.0/32.0``,
  zero in-row periods over 100 ns,
  ``lat_width_ns=24.0/26.0/26.0``, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Promote this candidate over the earlier RGB-only ``clknop2`` version.  It is
also a stronger correctness candidate than the full-``RIO_OUT`` preclock
candidate because the strict checker passes completely and address stays stable
through every active row shift.  The tradeoff is clock speed: it is still slower
than the full-``RIO_OUT`` preclock candidate (about 30 ns median in-row period at
500 MS/s versus 24 ns), but it is currently the cleanest measured 300 Hz-class
control waveform.

2026-04-28 follow-up: explicit CLK-low and LAT/OE pad sweep
-----------------------------------------------------------

An explicit per-pixel CLK-low form was tested next.  It changes the RGB-only
SET/CLEAR pixel sequence from "clear RGB+CLK, set RGB, set CLK, leave CLK high
until the next pixel" to "clear RGB, set RGB, set CLK, clear CLK".  This did
shorten the sampled CLK high pulse, but the edge quality was worse:

* ``dwell194`` without a high-hold NOP passed the frame counter at
  300.492 Hz per panel and 1201.969 Hz aggregate, but the 250 MS/s capture saw
  ``CLK high_ns=4.0/4.0/8.0`` and the strict checker failed
  address-sequence checks.  A 4 ns median high pulse is too narrow to treat as a
  product candidate.
* Adding one high-hold NOP and retuning to ``dwell173`` passed the frame counter
  at 300.491 Hz per panel and 1201.963 Hz aggregate, but the logic capture
  failed: ``clocks_between_lat=0/64/128`` with 603 non-nominal intervals and
  302 in-row CLK periods over 100 ns.

Reject the explicit-CLK-low branch for now.  The non-explicit RGB-only
SET/CLEAR branch has a wider but much more reliable CLK pulse and is the better
control-quality path.

The strict-PASS RGB-only candidate was then swept for LAT/OE pad strength while
holding CLK at 12 mA fast and address/RGB at 2 mA slow:

=============================================================== ================= ================= ======================= =================
Candidate                                                       FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Control check
=============================================================== ================= ================= ======================= =================
LAT/OE 2 mA slow                                                300.991           1203.965          0.718/3.826/0.348/1.555 PASS
LAT/OE 4 mA slow                                                300.988           1203.951          0.720/3.904/0.354/1.595 PASS
LAT/OE 8 mA slow                                                300.491           1201.963          0.724/3.972/0.366/1.630 PASS
=============================================================== ================= ================= ======================= =================

The 2 mA LAT/OE version is slightly cleaner on the wired address probes and
retains the strict control PASS:

* strict checker: zero bad clock counts, zero LAT while OE is unblanked, zero
  bad LAT-sampled address sequence steps, zero bad first-clock address sequence
  steps, zero address/CLK edges while OE is active, and
  ``rows_with_addr_change_during_64_clks=0``;
* ``min_addr_to_first_clk_ns=60.0``;
* 8-second counter: 300.873 Hz per panel, 1203.491 Hz aggregate;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=18.0/22.0/24.0``,
  ``CLK low_ns=6.0/8.0/136582.0``,
  ``CLK in_row_rise_period_ns=26.0/30.0/32.0``,
  zero in-row periods over 100 ns,
  ``lat_width_ns=24.0/26.0/26.0``, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-
clk12fast-latoe2slow-lat4-rgbsetclr`` as the current cleanest 300 Hz-class
control waveform.  It keeps the full no-PIO direct-SRAM/direct-``PROC_RIO``
runtime path, meets the four-panel 1200 Hz aggregate target, and is the first
configuration that passes the strict seven-channel control checker while keeping
the measured CLK waveform consistent.

2026-04-28 follow-up: CLK pad-drive sweep on strict-PASS RGB-only path
----------------------------------------------------------------------

The strict-PASS RGB-only SET/CLEAR path was then swept for CLK pad drive while
holding LAT/OE, address and RGB at 2 mA slow.  This is a different result from
the earlier full-``RIO_OUT`` path: in that older path, 2 mA fast CLK caused row
clock-count failures.  In the RGB-only SET/CLEAR path, lower CLK drive remains
valid because the address bus is no longer rewritten at pixel-clock rate.

=============================================================== ================= ================= ======================= =================
Candidate                                                       FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Control check
=============================================================== ================= ================= ======================= =================
CLK 12 mA fast                                                  300.991           1203.965          0.718/3.826/0.348/1.555 PASS
CLK 8 mA fast                                                   300.490           1201.960          0.722/3.795/0.344/1.546 PASS
CLK 4 mA fast                                                   300.990           1203.959          0.716/3.730/0.339/1.530 PASS
CLK 2 mA fast                                                   300.989           1203.956          0.715/3.454/0.325/1.483 PASS
=============================================================== ================= ================= ======================= =================

The 2 mA fast CLK setting is the cleanest measured point in this sweep:

* strict checker: zero bad clock counts, zero LAT while OE is unblanked, zero
  bad LAT-sampled address sequence steps, zero bad first-clock address sequence
  steps, zero address/CLK edges while OE is active, and
  ``rows_with_addr_change_during_64_clks=0``;
* ``min_addr_to_first_clk_ns=60.0``;
* 8-second counter: 300.872 Hz per panel, 1203.489 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=16.0/20.0/24.0``,
  ``CLK in_row_rise_period_ns=28.0/28.0/32.0``,
  ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=18.0/22.0/22.0``,
  ``CLK low_ns=8.0/8.0/135378.0``,
  ``CLK in_row_rise_period_ns=28.0/30.0/32.0``,
  zero in-row periods over 100 ns,
  ``lat_width_ns=24.0/26.0/26.0``, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-
clk2fast-latoe2slow-lat4-rgbsetclr`` as the current cleanest measured waveform.
It keeps the strict control PASS, preserves the 300 Hz-class frame rate, and
reduces coupled activity on the wired address probes versus the 12 mA fast CLK
baseline.

2026-04-28 follow-up: slow-slew CLK on strict-PASS RGB-only path
----------------------------------------------------------------

The CLK pad sweep was extended from fast slew to slow slew.  The older
full-``RIO_OUT`` architecture could not tolerate weak CLK drive, but the
RGB-only SET/CLEAR architecture keeps the address bus quiet enough that lower
drive and slow slew still produce valid row clocks.

=============================================================== ================= ================= ======================= =================
Candidate                                                       FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Control check
=============================================================== ================= ================= ======================= =================
CLK 2 mA fast                                                   300.989           1203.956          0.715/3.454/0.325/1.483 PASS
CLK 2 mA slow                                                   300.489           1201.958          0.714/3.421/0.324/1.475 PASS
=============================================================== ================= ================= ======================= =================

The 2 mA slow CLK setting is the cleanest measured point so far:

* strict checker: zero bad clock counts, zero LAT while OE is unblanked, zero
  bad LAT-sampled address sequence steps, zero bad first-clock address sequence
  steps, zero address/CLK edges while OE is active, and
  ``rows_with_addr_change_during_64_clks=0``;
* ``min_addr_to_first_clk_ns=60.0``;
* isolated 8-second counter: 300.872 Hz per panel, 1203.488 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=20.0/20.0/24.0``,
  ``CLK in_row_rise_period_ns=28.0/28.0/32.0``,
  ``clocks_between_lat=64/64/64`` with zero non-nominal rows;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=20.0/22.0/22.0``,
  ``CLK low_ns=8.0/8.0/136600.0``,
  ``CLK in_row_rise_period_ns=28.0/30.0/32.0``,
  zero in-row periods over 100 ns,
  ``lat_width_ns=24.0/26.0/26.0``, and
  ``clocks_between_lat=64/64/64`` with zero non-nominal intervals.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-
clk2slow-latoe2slow-lat4-rgbsetclr`` as the current best waveform.  It is not
faster than the previous 2 mA fast CLK candidate, but it slightly reduces
analyzer-visible address activity while retaining the strict control PASS and
the 1200 Hz aggregate target.

2026-04-28 follow-up: LAT pulse-width sweep
-------------------------------------------

The current best pad mix was then swept for narrower LAT pulses.  This tests
whether the four-NOP latch pulse is wider than necessary.  The result is useful
because the simple edge-ratio numbers improve when LAT is narrowed, but strict
control correctness regresses.

=============================================================== ================= ================= ======================= =================
Candidate                                                       FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Control check
=============================================================== ================= ================= ======================= =================
LAT 4 NOPs                                                      300.489           1201.958          0.714/3.421/0.324/1.475 PASS
LAT 2 NOPs                                                      300.989           1203.957          0.715/3.352/0.308/1.493 FAIL
LAT 1 NOP                                                       300.989           1203.956          0.708/2.794/0.185/1.407 FAIL
=============================================================== ================= ================= ======================= =================

The narrower pulses measured as expected:

* LAT 2 NOPs: ``lat_width_ns=12.0/16.0/16.0`` and
  ``clocks_between_lat=64/64/64``, but strict checker failed with 60
  LAT-sampled address sequence errors, 80 first-clock address sequence errors,
  47 address edges while OE was active, and 25 rows with address changes during
  the 64 shifted clocks.
* LAT 1 NOP: ``lat_width_ns=8.0/8.0/12.0`` and
  ``clocks_between_lat=64/64/64``, but strict checker failed with 428
  LAT-sampled address sequence errors, 602 first-clock address sequence errors,
  and 460 address edges while OE was active.

Reject the narrowed LAT pulses for product use.  They reduce analyzer-visible
address activity, but only by making the row-boundary latch/control sequence too
tight.  Keep ``LAT_PULSE_NOPS=4`` as the current safe setting.

2026-04-28 follow-up: narrowed LAT with explicit address setup guard
--------------------------------------------------------------------

The failed two-NOP LAT pulse was retested with an explicit row-address setup
guard before the first shifted clock.  The goal was to keep the narrower LAT
edge while restoring the strict row-boundary ordering that ``LAT_PULSE_NOPS=2``
lost.

========================================================================== ================= ================= ======================= =================
Candidate                                                                  FPS per panel     Aggregate FPS     Edge ratios A/B/C/D    Control check
========================================================================== ================= ================= ======================= =================
LAT 2 NOPs, 4 address-setup NOPs, dwell215                                 300.489           1201.958          0.709/2.779/0.184/1.394 FAIL
LAT 2 NOPs, 8 address-setup NOPs, dwell215                                 299.489           1197.956          0.712/3.415/0.322/1.456 PASS
LAT 2 NOPs, 8 address-setup NOPs, dwell214                                 299.988           1199.952          0.711/3.359/0.315/1.440 PASS
LAT 2 NOPs, 8 address-setup NOPs, dwell213                                 300.489           1201.957          0.713/3.408/0.323/1.456 PASS
========================================================================== ================= ================= ======================= =================

The four-NOP setup guard is not enough.  It keeps the clock train clean and
meets the frame-rate target, but strict control checking still fails:

* zero bad clock counts and zero LAT while OE is unblanked;
* zero rows with address changes during the 64 shifted clocks;
* 576 LAT-sampled address sequence errors, 802 first-clock address sequence
  errors, and 419 address edges while OE was active;
* ``min_addr_to_first_clk_ns=4.0``.

The eight-NOP setup guard restores strict control correctness.  At ``dwell215``
it is slightly too slow in the short measurement window, but it proves the
necessary timing shape:

* strict checker PASS;
* zero bad clock counts, zero LAT while OE is unblanked, zero address/CLK edges
  while OE is active, and zero rows with address changes during the 64 shifted
  clocks;
* ``min_addr_to_first_clk_ns=100.0``;
* ``lat_width_ns=12.0/16.0/16.0`` at 250 MS/s;
* ``clocks_between_lat=64/64/64`` with zero non-nominal rows.

``dwell214`` is the closest tested point to exactly 300 Hz and is also strict
PASS, with ``min_addr_to_first_clk_ns=100.0``.  Its isolated 8-second counter
reported 300.370 Hz per panel / 1201.479 Hz aggregate, but the 2-second
Saleae-wrapped run rounded to 299.988 Hz per panel / 1199.952 Hz aggregate.  It
is useful as a brightness-preserving option, but its target margin is thin.

Dropping the dwell from 215 to 213 recovers the 1200 Hz aggregate target while
retaining the same strict control behavior:

* strict checker PASS over 14127 rows;
* zero bad clock counts, zero LAT while OE is unblanked, zero address/CLK edges
  while OE is active, and zero rows with address changes during the 64 shifted
  clocks;
* ``min_lat_to_first_clk_ns=3408.0`` and ``min_addr_to_first_clk_ns=100.0``;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=20.0/20.0/24.0``,
  ``CLK in_row_rise_period_ns=28.0/28.0/32.0``,
  ``lat_width_ns=12.0/16.0/16.0``, and
  ``clocks_between_lat=64/64/64``;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=20.0/22.0/22.0``,
  ``CLK low_ns=8.0/8.0/135376.0``,
  ``CLK in_row_rise_period_ns=28.0/30.0/32.0``,
  ``lat_width_ns=14.0/14.0/16.0``, and
  ``clocks_between_lat=64/64/64``;
* counter measurements observed 300.489-300.988 Hz per panel in 2-second
  wrapped runs, 300.744 Hz in an isolated 4-second run, and 300.871 Hz per
  panel / 1203.485 Hz aggregate in an isolated 8-second run.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-
clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr`` as the best current narrowed-LAT
candidate because it keeps more target margin than ``dwell214``.  It is not a
fundamentally faster pixel path than the previous ``lat4`` waveform, but it
proves that shorter LAT is viable only when paired with an explicit address
setup guard.  The remaining throughput limit is still the row tail and dwell
budget, not in-row clock quality: the 64 active clocks remain continuous with
no in-row periods over 100 ns.

2026-04-28 follow-up: RGB-coupling and constant-colour CLK-only row path
------------------------------------------------------------------------

The promoted narrowed-LAT path was then checked for whether the remaining
analyzer-visible B/D address activity is real address motion or coupling from
per-pixel RGB writes.  The same candidate was seeded with solid colours using
``RP1_HUB75_SEED_SOLID``.  Solid red did not improve the address edge ratios,
but solid black collapsed the address activity to the ideal row-counter pattern:

* pattern fill, promoted ``dwell213`` path:
  edge ratios A/B/C/D around ``0.713/3.408/0.323/1.456``;
* solid red, same path:
  edge ratios A/B/C/D around ``0.717/3.649/0.332/1.523``;
* solid black, same path:
  edge ratios A/B/C/D ``0.500/0.250/0.125/0.062``.

This shows the extra B/D edges are not bad row sequencing.  They are coupled to
per-pixel RGB-side writes.  The strict control checker still passed for all of
the solid-fill captures, and solid black reported ``min_addr_to_first_clk_ns``
of 100 ns.

Two code paths were tested from that observation:

* ``USE_PRECLK_SETUP_NOP1`` on the RGB SET/CLEAR path reduced apparent address
  chatter, but it broke row structure.  The ``dwell185`` probe reported
  ``clocks_between_lat=0/64/128``, 812 non-nominal rows, 812 bad clock-count
  rows, and first-clock/address sequence failures.  Reject this path unless the
  row tail is redesigned around the added per-pixel setup gap.
* ``USE_CONST_RGB_CLKONLY`` was added as a constant-colour path for block-fill
  correctness experiments.  It sets RGB once in the row base state and then
  only toggles CLK for the 64 shifted pixels.  This is not the general image
  data path, but it is directly relevant to red/green/blue block update tests
  and proves the edge floor when per-pixel RGB writes are removed.

The tuned constant-red candidate is
``rgb6cache-refillplane-fastpad-rowloop-dwell235-constred-addr2slow-
clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l1``.  It uses
``CONST_RGB_CLK_HIGH_NOP2`` and ``CONST_RGB_CLK_LOW_NOP1`` and holds
``PIN_R1|PIN_R2`` high through the row.

Measured results:

* isolated 8-second counter: 300.496 Hz per panel / 1201.983 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=12.0/16.0/20.0``,
  ``CLK in_row_rise_period_ns=24.0/24.0/28.0``,
  ``lat_width_ns=12.0/16.0/16.0``,
  ``clocks_between_lat=64/64/64``, and
  edge ratios A/B/C/D ``0.500/0.250/0.125/0.062``;
* strict checker PASS over 14117 rows, with zero bad clock counts, zero LAT
  while OE is unblanked, zero address/CLK edges while OE is active, and zero
  rows with address changes during the 64 shifted clocks;
* ``min_lat_to_first_clk_ns=3712.0`` and ``min_addr_to_first_clk_ns=72.0``;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=14.0/16.0/18.0``,
  ``CLK low_ns=8.0/10.0/135708.0``,
  ``CLK in_row_rise_period_ns=24.0/24.0/26.0``,
  zero in-row rise periods over 100 ns, zero in-row high periods over 100 ns,
  and zero in-row low periods over 100 ns.

This constant-colour path is the cleanest wired-control waveform so far and
keeps the requested 300 Hz-class rate.  It should be treated as a special-case
block-fill/control-quality mode, not as a replacement for the SRAM RGB image
path.  The general image path still needs either per-pixel RGB writes or a
future compressed-run representation if it wants these constant-colour edges
while rendering arbitrary image data.

2026-04-28 follow-up: constant-colour CLK duty shaping
------------------------------------------------------

The constant-red CLK-only path was then swept for CLK high/low hold placement.
The goal was not to increase frame rate; it was to keep the 300 Hz-class target
while improving the relationship between CLK high time, CLK low time, and the
row-control edges.

=============================================================== ================= ================= ================= =======================
Candidate                                                       FPS per panel     Aggregate FPS     CLK high ns      CLK low ns
=============================================================== ================= ================= ================= =======================
``h2l1`` dwell235                                               300.496           1201.983          14/16/18         8/10/135708
``h1l2`` dwell235                                               300.487           1201.946          8/10/12          14/14/135712
``h2l2`` dwell214                                               300.371           1201.483          14/16/18         12/14/135398
=============================================================== ================= ================= ================= =======================

``h1l2`` keeps the same total per-pixel delay as ``h2l1`` and therefore keeps
the same rate, but it makes the high pulse too narrow.  It remains structurally
valid, with exact 64-clock rows and no in-row long periods, but it is not the
preferred drive shape.

``h2l2`` adds one more low-hold NOP and retunes dwell from 235 to 214.  It is
the best constant-colour clock-shape candidate so far:

* isolated 8-second counter: 300.371 Hz per panel / 1201.483 Hz aggregate;
* 250 MS/s seven-channel capture:
  ``CLK high_ns=12.0/16.0/20.0``,
  ``CLK low_ns=12.0/16.0/136524.0``,
  ``CLK in_row_rise_period_ns=28.0/28.0/32.0``,
  ``clocks_between_lat=64/64/64``,
  edge ratios A/B/C/D ``0.500/0.250/0.125/0.062``;
* strict checker PASS over 14117 rows, with zero bad clock counts, zero LAT
  while OE is unblanked, zero address/CLK edges while OE is active, and zero
  rows with address changes during the 64 shifted clocks;
* ``min_lat_to_first_clk_ns=3396.0`` and ``min_addr_to_first_clk_ns=72.0``;
* 500 MS/s CLK/LAT-only capture:
  ``CLK high_ns=14.0/16.0/18.0``,
  ``CLK low_ns=12.0/14.0/135398.0``,
  ``CLK in_row_rise_period_ns=28.0/30.0/32.0``,
  zero in-row high periods over 100 ns, and zero in-row low periods over
  100 ns.

Promote ``rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-
clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2`` as the preferred
constant-colour block-fill/control-quality waveform.  It is slightly slower
than ``h2l1`` but still above the 1200 Hz aggregate target, and it gives the
most balanced measured CLK high/low widths without sacrificing the ideal
address-edge ratios.

2026-04-28 follow-up: stability/debug harness
---------------------------------------------

Several scripts were added to make the waveform verdict repeatable instead of
relying on ad hoc one-off captures:

* ``rp1_hub75_stability_run.py`` runs a candidate N times, captures Saleae CSV
  for each run, runs the strict control checker, and then invokes the aggregate
  stability checker.  After each control-check pass it also runs
  ``rp1_hub75_artifact_lint.py`` so missing files, wrong channel metadata or
  malformed capture outputs fail before the repeat-root summary.
* ``rp1_hub75_artifact_lint.py`` validates measurement directory shape before
  deeper timing analysis.  It requires ``remote.txt``, ``stats.txt``,
  ``control.txt`` and ``digital.csv``, checks the optional ``channels.txt``
  against the expected wired Saleae channels, verifies status magic or loaded
  binary when requested, and confirms the stats/control files contain the
  metrics needed by the stability checker.  Use ``--json-output`` to leave a
  machine-readable lint artifact.
* ``rp1_hub75_stability_check.py`` parses ``remote.txt``, ``stats.txt`` and
  ``control.txt`` from one or more measurement directories.  It fails if frame
  rate falls below target, the strict control checker reports any row-ordering
  errors, in-row CLK periods/highs/lows exceed the configured thresholds,
  address setup drops below the configured margin, or repeat-to-repeat medians
  drift too much.  Use ``--json-output`` to emit the same verdict, parsed
  measurements and failure list as a machine-readable artifact for automation.
* ``rp1_hub75_tool_selftest.py`` is an offline regression test for the debug
  tooling.  It synthesizes Saleae-style CSVs for a good HUB75 scan, a scan with
  a missing clock, a scan with an address edge while OE is active, and a scan
  with a single long in-row CLK-low gap while preserving the correct 64 clocks
  per row.  It then verifies that ``rp1_hub75_control_check.py`` and
  ``rp1_hub75_stability_check.py`` pass/fail those fixtures correctly, including
  JSON-output failure reporting for the long-gap case.  It exercises
  ``rp1_hub75_artifact_lint.py`` on a clean fixture plus intentionally bad
  missing-file, wrong-channel and wrong-status fixtures.  It also exercises
  ``rp1_hub75_debug_bundle.py`` on clean and mixed good/bad measurement roots,
  and exercises the pure pass/fail math used by
  ``rp1_hub75_counter_monitor.py`` for good windows, bad status magic, runner
  failure, stalled counters, out-of-range FPS and excessive FPS span.  This
  catches checker regressions without touching RP1 hardware or the Saleae.
* ``rp1_hub75_debug_bundle.py`` emits a JSON bundle for one measurement
  directory or a repeat-run root.  The bundle records git state, candidate name,
  loaded binary, status magic, seed parameters, FPS, CLK timing triples, edge
  ratios and strict control-check counters.  Use it when comparing runs across
  power cycles or sharing a failing capture.
* ``rp1_hub75_counter_monitor.py`` is a fast no-Saleae stability probe.  It
  launches a candidate, runs a remote mmap-based sampler on the Pi, and checks
  the shared-SRAM frame counter over multiple time windows.  It catches core1
  stalls, wrong status magic, gross frame-rate drift and out-of-range rates
  without depending on logic-analyzer availability.
* ``rp1_hub75_static_audit.py`` is the offline source-level guardrail for the
  promoted no-PIO candidates.  It verifies that the measured ``dwell213``
  arbitrary-RGB path and ``dwell214`` constant-red ``h2l2`` path still point at
  the expected binaries, status magic words, seed layout and assembly feature
  flags.  It also keeps the known register-hazard checks in front of future
  low-prefetch edits.

For the promoted constant-colour waveform, the intended guardrail is:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_stability_run.py \
     rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2 \
     /tmp/rp1-stability-h2l2 \
     --repeat 3 \
     --run-seconds 2.0 \
     --capture-seconds 0.004 \
     --capture-delay 0.35 \
     --sample-rate 250000000 \
     --channels 0,1,2,3,4,5,6 \
     --no-save \
     --check-arg=--max-edge-ratio --check-arg=A:0.55 \
     --check-arg=--max-edge-ratio --check-arg=B:0.30 \
     --check-arg=--max-edge-ratio --check-arg=C:0.16 \
     --check-arg=--max-edge-ratio --check-arg=D:0.08

The edge-ratio limits enforce the expected row-address-only pattern with some
Saleae/capture tolerance:

* A should be approximately 0.500 edges per LAT edge;
* B should be approximately 0.250;
* C should be approximately 0.125;
* D should be approximately 0.062.

A two-repeat smoke run against ``h2l2`` passed:

* ``stability_check=PASS``;
* two measurements;
* per-panel FPS min/median/max ``300.488/300.488/300.489`` with span
  ``0.001`` Hz;
* CLK high median ``16.0`` ns in both captures;
* CLK low median ``16.0`` ns in both captures;
* in-row CLK period median ``28.0`` ns in both captures;
* strict control checker PASS in both captures.

The offline checker and source-audit selftests can be run with:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_tool_selftest.py \
     --keep /tmp/rp1-hub75-tool-selftest

It currently reports ``tool_selftest=PASS`` and leaves the generated ``good``,
``bad-clock``, ``bad-active-addr``, ``long-low-gap``, ``good-stability.json``,
``long-low-gap-stability.json``, ``good-lint.json``, ``artifact-lint-bad``,
``good-bundle.json`` and ``mixed-bundle.json`` artifacts under the keep
directory for inspection.

The static audit can also be run directly:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py

It currently reports ``rp1_hub75_static_audit=PASS asm_files=303
promoted_candidates=2``.

The tool selftest and static audit are both registered as kselftest programs in
the rp1-pio Makefile, so a local selftest run exercises the offline fixtures and
promoted-candidate source invariants without requiring RP1 hardware.  The
hardware/Saleae repeatability tests remain manual because they depend on
``totem1`` and the attached analyzer.

Use the same stability checker for the arbitrary-RGB path, but omit the ideal
address ratio limits or replace them with looser coupling limits.  That keeps
the generic image path from being rejected simply because per-pixel RGB
switching couples onto nearby address probes.  The arbitrary-RGB path also
reports non-zero ``CLK in_row_low_over`` counters even when strict row structure
passes, so that threshold is configurable separately from in-row rise-period and
high-width checks:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_stability_run.py \
     rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr \
     /tmp/rp1-stability-rgb \
     --repeat 3 \
     --run-seconds 2.0 \
     --capture-seconds 0.004 \
     --capture-delay 0.35 \
     --sample-rate 250000000 \
     --channels 0,1,2,3,4,5,6 \
     --no-save \
     --check-arg=--max-per-panel-fps --check-arg=302.5 \
     --check-arg=--max-in-row-period-ns --check-arg=90 \
     --check-arg=--max-in-row-low-over-100 --check-arg=20000

A two-repeat arbitrary-RGB smoke run passed with those relaxed low-width
thresholds:

* ``stability_check=PASS``;
* per-panel FPS min/median/max ``300.488/300.488/300.489`` with span
  ``0.001`` Hz;
* CLK high median ``20.0`` ns in both captures;
* CLK low median ``8.0`` ns in both captures;
* in-row CLK period median ``28.0`` ns in both captures;
* strict control checker PASS in both captures.

To produce a machine-readable debug artifact after a stability run:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_debug_bundle.py \
     /tmp/rp1-stability-h2l2 \
     --candidate rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2 \
     --note "post-power-cycle smoke" \
     --output /tmp/rp1-stability-h2l2/bundle.json

The bundle should show ``all_remote_pass=true``, ``all_control_pass=true`` and
``all_clock_counts_nominal=true`` in its summary for a stable run.

For a fast counter-only check before taking a Saleae trace:

::

   python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_counter_monitor.py \
     rgb6cache-refillplane-fastpad-rowloop-dwell214-constred-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-clkonly-h2l2 \
     --samples 5 \
     --interval 1.0 \
     --warmup 0.6 \
     --min-per-panel-fps 299.5 \
     --max-per-panel-fps 302.0 \
     --max-fps-span 1.25 \
     --expect-status-magic 0x52365368 \
     --output /tmp/rp1-h2l2-counter-monitor.json

The first implementation sampled the counter via one SSH call per window and
was rejected because SSH latency produced false jitter.  The current
implementation runs the sampling loop on ``totem1`` in one ``sudo python3``
process, mmaps the RP1 shared SRAM window, and timestamps with the remote
``time.monotonic()`` clock.  A five-sample smoke run against ``h2l2`` passed:

* ``counter_monitor=PASS``;
* per-panel FPS min/max ``299.974/300.978``;
* span ``1.004`` Hz;
* aggregate FPS min/max ``1199.897/1203.911``.

The short-window aggregate minimum can round just below 1200 Hz because the
counter advances in whole frames.  Use the Saleae-backed stability run for the
authoritative waveform/control verdict; use the counter monitor for quick
post-launch liveness and drift screening.

2026-04-28 heartbeat: clean-hook product-cost rerun
---------------------------------------------------

``totem1`` was reachable and ``/tmp/rp1-hacking/launch_core1/rp1_core1_launch_mem``
was present.  The remote launch directory initially lacked two memory-only
benchmark binaries:

* ``rp1_core1_sram_copy_to_dsram_bench.bin``;
* ``rp1_core1_rgb6_to_dsram_expand_bench.bin``.

The first rebuild used ``arm-none-eabi-as`` plus raw ``objcopy`` and produced
an invalid vector table with ``pc=0x00000000``.  The launcher refused to start
the payload, which is the right failure mode.  Rebuilding on ``totem1`` with an
explicit link step fixed the vector table to ``sp=0x10003ffc`` and
``pc=0x20008009``:

::

   arm-none-eabi-as -mcpu=cortex-m3 -mthumb payload.s -o payload.o
   arm-none-eabi-ld -Ttext=0x20008000 payload.o -o payload.elf
   arm-none-eabi-objcopy -O binary payload.elf payload.bin

Memory-only benchmarks after that rebuild:

.. list-table::
   :header-rows: 1

   * - candidate
     - source bytes/tick
     - rate
     - MB/s
     - aggregate FPS
     - verdict
   * - ``sram-copy-dsram-bench``
     - 8,192
     - 12,791.054/s
     - 104.784
     - 4,651.292
     - PASS
   * - ``rgb6-expand-dsram-bench``
     - 2,048
     - 9,909.668/s
     - 20.295
     - 3,603.516
     - PASS

That again confirms shared-SRAM copy/expand bandwidth is not the blocker for a
1200 Hz aggregate four-panel target.  The remaining blocker is deterministic
GPIO signal sequencing, especially row-tail/start transitions.

Saleae-wrapped product-cost checks from the same clean hook:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long CLK gaps
     - clocks between LAT
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.908
     - 993
     - low phase, 993 over 400 ns
     - no LAT edges captured
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,051.884
     - 0
     - low row-tail only, 1,121 over 400 ns
     - 64/64/72; 12,677 non-nominal groups
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,047.930
     - 0
     - low row-tail only, 751 over 400 ns
     - 63/64/68; 10,277 non-nominal groups
     - MISS

The first candidate remains a pure clock-only failure from the analyzer's point
of view: it is fast by counter but no LAT/OE/address rows were visible.  The
copy10 and RGB6 candidates are more informative: their in-row CLK is clean
(``in_row_rise_period_over=400ns:0`` and ``in_row_low_over=400ns:0``), so the
pixel shift loop itself is not the limiting factor.  They miss because row-tail
sequencing creates long low gaps and non-nominal LAT-to-LAT clock counts.  The
next tuning target is therefore deterministic row boundary generation, not
more shared-SRAM bandwidth.

One tooling note from this run: ``rp1_hub75_control_check.py`` is too slow on
the full 5.3M-row copy10 CSV produced by the current Saleae export settings.
It timed out after 180 seconds.  The stats parser already produced the key
in-row and row-tail counters, but the strict control checker needs either a
faster edge-stream parser or shorter/triggered captures before it can be used
comfortably on these high-edge-rate traces.

2026-04-28 heartbeat: serial rerun and launch-race note
-------------------------------------------------------

``totem1`` was reachable, the no-PIO launch hook was present, and all five
payloads requested by the heartbeat sequence existed in
``/tmp/rp1-hacking/launch_core1``.  Do not launch core1 payload benchmarks in
parallel: a parallel memory-bench attempt made ``sram-copy-dsram-bench`` observe
the concurrently launched RGB6 worker's status word
(``0x52365844`` instead of ``0x52334643``).  Serial rerun immediately restored
the expected result.

Serial memory-only counters:

.. list-table::
   :header-rows: 1

   * - candidate
     - source bytes/tick
     - rate
     - MB/s
     - aggregate FPS
     - verdict
   * - ``sram-copy-dsram-bench``
     - 8,192
     - 12,790.723/s
     - 104.782
     - 4,651.172
     - PASS
   * - ``rgb6-expand-dsram-bench``
     - 2,048
     - 9,909.290/s
     - 20.294
     - 3,603.378
     - PASS

Saleae-wrapped product-cost rerun used workspace-local artifacts under
``.rp1-runs/rp1-hb-20260428T200240Z-*`` because this sandbox could not create
new top-level ``/tmp`` result directories.  Asking Saleae for a shorter
``0.0005`` second capture still exported roughly ``0.10`` to ``0.13`` seconds
of samples, so the strict full-CSV control checker remains too slow for the
high-edge-rate copy10 trace.  The stats parser completed and provided the
important row-tail/in-row verdicts:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - low gaps >400 ns
     - clocks between LAT
     - Logic verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.214
     - 993
     - 993
     - no LAT edges captured
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,053.195
     - 0
     - 841, row-tail only
     - 13/64/72; 9,394 non-nominal groups
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,049.907
     - 0
     - 752, row-tail only
     - 63/64/68; 10,007 non-nominal groups
     - MISS

The copy10 and RGB6 product-cost candidates again show the useful split:
``logic_in_row_stall_phase_400ns`` is zero, so the pixel shifter is not stalling
inside rows.  The miss is row boundary determinism: row-tail low gaps, non-64
LAT-to-LAT clock groups, and ``lat_without_oe_high=1``.  This keeps the next
engineering target unchanged: fix deterministic row-tail/start sequencing
before spending more effort on shared-SRAM bandwidth or compact transport.

2026-04-28 heartbeat: control-check hardening attempt
-----------------------------------------------------

``totem1`` and the no-PIO hook were still reachable, and the five requested
payload binaries were present.  A serial memory-bench pass remained stable:

* ``sram-copy-dsram-bench``: 104.782 MB/s, aggregate 4,651.172 FPS, PASS.
* ``rgb6-expand-dsram-bench``: 20.294 MB/s, aggregate 3,603.378 FPS, PASS.

The strict control checker was refactored to reduce avoidable work on large
Saleae CSVs:

* it no longer keeps every transition row as a full sampled state list;
* it reconstructs signal state from the initial state plus per-channel edge
  lists;
* it replaces per-row sample scans with OE-low edge range checks;
* it avoids sampling every clock edge's address, checking first-clock address
  and address edges during the row-clock window instead.

The offline regression suite still passes after the refactor.  However, running
the checker on the existing 80-100 MB product-cost CSVs still did not complete
within 180 seconds.  The immediate practical conclusion is that high-edge-rate
product captures need either a much smaller/triggered capture window around row
boundaries or a more aggressive one-pass streaming checker that computes row
metrics while reading the CSV and never materializes all edge lists.  Until that
exists, ``rp1_logic_csv_stats.py`` remains the authoritative fast parser for
in-row CLK stalls, row-tail gaps, ``clocks_between_lat`` and
``lat_without_oe_high`` on full product-cost traces.

2026-04-28 heartbeat: streaming control checker
------------------------------------------------

The old strict control checker still could not finish on the 80-100 MB
product-cost CSVs, even after reducing sampled state storage.  A new streaming
checker, ``rp1_hub75_control_stream_check.py``, now computes the same
row-boundary control metrics in one CSV pass and does not materialize the full
capture.  It is cross-checked against the offline fixture suite and is now the
default control checker used by ``rp1_hub75_stability_run.py``.

Runtime on the saved high-edge product-cost captures:

.. list-table::
   :header-rows: 1

   * - candidate
     - CSV size
     - checker time
     - rows checked
     - rows bad clock count
     - rows missing OE edges
     - rows with addr change during clocks
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 99 MB
     - 4.32 s
     - 26,888
     - 9,388
     - 707
     - 13,619
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 82 MB
     - 3.66 s
     - 24,057
     - 9,995
     - 0
     - 21,993

Both are still strict FAILs.  The important improvement is diagnostic: future
hardware loops can now get a control verdict on full product-cost Saleae traces
quickly enough to be useful.  The results reinforce the current technical
target: the in-row clock shifter is clean, but row-boundary control generation
is still not deterministic enough.

Fresh harness validation with the streaming checker:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - low gaps >400 ns
     - rows bad clock
     - rows addr changes during clocks
     - artifact lint
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.840
     - 0
     - 840
     - 9,180 / 26,891
     - 13,607
     - PASS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.564
     - 0
     - 564
     - 7,116 / 18,063
     - 16,491
     - PASS

The copy10 run improved one symptom in this capture
(``lat_without_oe_high=0``), but the strict streaming control verdict still
fails on non-64 clock groups, missing OE-active periods in some copy10 rows,
zero address setup in sampled rows, and address changes during row-clock
windows.  RGB6 has no missing OE-edge rows in this capture, but still fails on
bad clock groups, first-clock address sequence errors, zero address setup, and
address changes during row-clock windows.  Both runs therefore keep the same
engineering direction: make the row-tail/start state machine deterministic
before optimizing data movement further.

2026-04-28 heartbeat: black-pixel isolation
-------------------------------------------

The next isolation run used ``RP1_HUB75_SEED_SOLID=black`` so the RGB pins stay
quiet and the analyzer sees mostly row-control activity.  This is not a
product-mode fix; it is a diagnostic to separate true row-control failures from
apparent A/B/C/D chatter caused by adjacent RGB switching or patterned pixel
content.

The ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0`` black run
kept its speed margin but still failed strict control:

* remote counter: 762.458 Hz/panel, 3,049.831 aggregate FPS, PASS;
* in-row CLK rise gaps over 100/200/400 ns: 0/0/0;
* in-row CLK low gaps over 100/200/400 ns: 0/0/0;
* row-tail CLK low gaps over 400 ns: 1,121;
* ``clocks_between_lat``: 64/64/72;
* streaming rows bad clock: 8,748 / 35,855;
* rows missing OE edges / no OE-active period: 7 / 7;
* rows with address change during 64 clocks: 1,120;
* ``min_addr_to_first_clk_ns=0.0``.

The important diagnostic change is the apparent address activity.  On the
normal patterned run, the same copy10 candidate reported 13,607 address-window
changes.  With black pixels that dropped to 1,120, and the normalized address
edge ratios collapsed to approximately A=0.531, B=0.281, C=0.156 and D=0.094
per LAT edge.  That is much closer to a real row counter than the patterned
capture, so RGB activity was contaminating a large part of the address
diagnostic.  It did not, however, remove the row-tail and setup failures.

The ``rgb6cache-refillplane-fastpad-unroll8-dwell0`` black run showed the same
pattern with fewer residual clock-group failures:

* remote counter: 512.471 Hz/panel, 2,049.884 aggregate FPS, PASS;
* in-row CLK rise gaps over 100/200/400 ns: 0/0/0;
* in-row CLK low gaps over 100/200/400 ns: 23/23/23;
* row-tail CLK low gaps over 400 ns: 752;
* ``clocks_between_lat``: 64/64/66;
* streaming rows bad clock: 497 / 24,054;
* rows missing OE edges / no OE-active period: 0 / 0;
* rows with address change during 64 clocks: 751;
* ``min_addr_to_first_clk_ns=0.0``.

Here the normal patterned run had 16,491 address-window changes and 7,116 bad
clock groups.  The black run reduced those to 751 and 497 respectively, and
the apparent address edge ratios fell to approximately A=0.528, B=0.309,
C=0.153 and D=0.113 per LAT edge.  That makes the RGB6 candidate the cleaner
starting point for the next row-boundary experiment, but it still is not a
passing control waveform because LAT/OE/address setup is not deterministic and
there are still 23 captured in-row low stalls.

Current conclusion: shared-SRAM bandwidth and local RGB6 expansion are not the
limiting factors.  The remaining blocker to a 1200 Hz aggregate product path is
deterministic row-boundary sequencing in the direct RIO worker: set the next
address early enough, blank OE consistently, issue exactly 64 row clocks, latch
only while blanked, and prevent the row-tail refill path from leaking timing
jitter into the next row start.

2026-04-29 heartbeat: fresh patterned baseline
----------------------------------------------

``totem1`` was reachable and the no-PIO launch hook was present.  The serial
memory-only checks stayed consistent:

* ``sram-copy-dsram-bench``: 104.784 MB/s, 4,651.280 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.550 aggregate FPS, PASS.

The first Saleae wrapper attempt used a relative ``.rp1-runs`` export path; the
Saleae automation process treated that as relative to its own read-only working
directory and failed before CSV export.  The rerun used absolute workspace paths
under ``/Users/lampe/code/linux/.rp1-runs/rp1-hb-20260429T002745Z-*`` and
captured normally.

Fresh patterned product-cost results:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.187
     - 993
     - 993
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,053.144
     - 0
     - 1,121, row-tail only
     - 11,783 / 35,876
     - 11,773 / 35,860
     - 18,126
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.554
     - 0
     - 751, row-tail only
     - 8,758 / 24,063
     - 8,755 / 24,047
     - 21,838
     - MISS

The plain ``state32`` refillplane path is still not a viable control waveform:
from the analyzer's point of view it is only a clock stream, with no LAT/OE or
address row structure visible in the capture.  The copy10 and RGB6 paths remain
the useful product-cost baselines.  Their pixel loops are clean in-row
(``in_row_stall_phase_over_400ns=high:0 low:0``), but strict control still
fails on row-tail low gaps, non-64 LAT-to-LAT clock groups, zero measured
address setup before some first clocks, and address transitions inside row
clock windows.

Compared with the immediately preceding solid-black isolation, the patterned
frame again increases apparent address-window failures sharply:

* copy10: 1,120 black -> 18,126 patterned;
* RGB6: 751 black -> 21,838 patterned.

That reinforces the diagnostic split.  Some A/B/C/D activity in patterned
captures is probe/coupling or RGB-content contamination, but the row-boundary
bug is still present even when RGB is quiet.  The next code change should not
be another bandwidth optimization; it should introduce an explicitly staged row
prologue/epilogue in the direct-RIO worker so the next row address is stable
well before the first clock, OE is blanked before LAT, and refill/copy work is
confined to a deterministic row-tail window.

2026-04-29 heartbeat: absolute artifact paths and repeat baseline
-----------------------------------------------------------------

``rp1_hub75_measure_candidate.py`` and ``rp1_hub75_stability_run.py`` now
normalize output directories with ``expanduser().resolve()`` before launching
Saleae automation.  This prevents the Logic export process from treating a
relative ``.rp1-runs`` path as relative to its own read-only working directory.

``totem1`` and the no-PIO launch hook were reachable.  Serial memory-only
checks remained stable:

* ``sram-copy-dsram-bench``: 104.783 MB/s, 4,651.248 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.531 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T013045Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.169
     - 745
     - 745
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,053.149
     - 0
     - 1,121, row-tail only
     - 11,757 / 35,891
     - 11,750 / 35,875
     - 18,118
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.544
     - 0
     - 751, row-tail only
     - 8,546 / 24,063
     - 8,542 / 24,047
     - 21,854
     - MISS

The repeat is close to the previous hour's numbers.  Copy10 and RGB6 still
clear the 1,200 Hz aggregate speed target by counter and still have zero
in-row clock stalls over 400 ns.  They do not yet close the product gap because
strict control remains unstable at row boundaries: row-tail low gaps, non-64
LAT groups, zero measured address setup before some first clocks, and address
transitions inside 64-clock windows.  This repeat makes the next engineering
step more specific: build a row-boundary candidate with explicit address
preload, OE blanking, LAT pulse, fixed 64-clock inner loop, and then copy/refill
work after the latch rather than interleaved with the next row start.

2026-04-29 heartbeat: third patterned baseline
----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks again
showed no bandwidth regression:

* ``sram-copy-dsram-bench``: 104.784 MB/s, 4,651.290 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.587 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T023315Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,706.996
     - 745
     - 745
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,050.533
     - 0
     - 1,120, row-tail only
     - 11,745 / 35,871
     - 11,739 / 35,855
     - 18,108
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.490
     - 0
     - 751, row-tail only
     - 8,650 / 24,063
     - 8,643 / 24,047
     - 21,833
     - MISS

This is effectively the same result as the prior two patterned passes.  The
counter rates are stable, the in-row pixel clock loop is clean for copy10 and
RGB6, and the observed long gaps remain row-tail low gaps.  The remaining
failures are still strict row-control failures: non-64 LAT groups, missing
OE-active periods on some copy10 rows, first-clock address/setup failures, and
address activity during nominal 64-clock row windows.  There is no evidence in
this repeat that shared-SRAM bandwidth or RGB6 expansion is the current limit.

2026-04-29 heartbeat: fourth patterned baseline
-----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks were
again flat:

* ``sram-copy-dsram-bench``: 104.785 MB/s, 4,651.342 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.511 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T033515Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.152
     - 745
     - 745
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.797
     - 0
     - 1,121, row-tail only
     - 11,862 / 35,888
     - 11,856 / 35,872
     - 18,111
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.532
     - 0
     - 752, row-tail only
     - 8,922 / 24,065
     - 8,918 / 24,049
     - 21,869
     - MISS

This fourth pass is still within the same band as the previous patterned
baselines.  The data path has enough speed margin for 1,200 Hz aggregate, and
copy10/RGB6 still have no in-row clock stalls over 400 ns.  The remaining miss
is repeatably row-boundary/control determinism rather than throughput:
row-tail low gaps, non-64 LAT groups, zero address setup in some rows, and
address-window transitions in patterned captures.

2026-04-29 heartbeat: fifth patterned baseline
----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks:

* ``sram-copy-dsram-bench``: 104.783 MB/s, 4,651.244 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.523 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T043715Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.157
     - 994
     - 994
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.811
     - 0
     - 1,120, row-tail only
     - 12,004 / 35,871
     - 11,995 / 35,855
     - 18,110
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.535
     - 0
     - 752, row-tail only
     - 9,057 / 24,090
     - 9,053 / 24,074
     - 21,899
     - MISS

This is another no-drift pass.  Copy10 and RGB6 remain above the 1,200 Hz
aggregate target by counter and still have zero in-row clock stalls over
400 ns.  The product gap remains deterministic row-boundary control:
row-tail low gaps, non-64 LAT groups, occasional LAT-without-OE-high events,
zero measured address setup in some rows, and address-window transitions in
patterned captures.

2026-04-29 grounding/timing isolation: copy10 patterned vs black
----------------------------------------------------------------

A focused copy10 run compared the same worker with normal patterned state32 data
and with ``RP1_HUB75_SEED_SOLID=black``.  This was intended to show whether the
apparent A/B/C/D instability could be caused by analyzer grounding/probe
coupling from adjacent RGB activity.

.. list-table::
   :header-rows: 1

   * - seed
     - aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - bad addr sequence
     - bad first-clock addr
     - rows missing OE
     - addr-window changes
   * - ``pattern``
     - 3,053.148
     - 0
     - 1,121
     - 17,081 / 40,007
     - 5,107
     - 4,037
     - 5,050
     - 22,600
   * - ``black``
     - 3,053.147
     - 0
     - 840
     - 6,125 / 26,911
     - 0
     - 0
     - 6
     - 840

The black run collapses apparent address-line activity to the expected row
counter shape: A/B/C/D edge ratios per LAT edge were approximately
``0.531/0.281/0.156/0.094``.  The patterned run reported
``10.047/7.677/4.965/6.075``.  That large difference is consistent with a real
measurement-quality problem, such as inadequate ground references on some logic
probes, RGB switching coupling into address probes, or both.

However, the black run still fails strict timing: 840 row-tail low gaps over
400 ns, 6,125 non-64 LAT groups, six rows missing OE-active periods, and
``min_addr_to_first_clk_ns=0.0``.  So improved analyzer grounding should reduce
false address/control noise, but it will not by itself prove the worker correct.
The next direct-RIO candidate still needs an explicit row prologue/epilogue with
address setup, OE blanking, LAT while blanked, fixed 64 clocks, and deterministic
row-tail refill timing.

2026-04-29 heartbeat: sixth patterned baseline
----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks:

* ``sram-copy-dsram-bench``: 104.784 MB/s, 4,651.275 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.547 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T063526Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,706.508
     - 994
     - 994
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,053.153
     - 0
     - 1,121, row-tail only
     - 16,091 / 38,955
     - 16,084 / 38,939
     - 21,635
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,049.880
     - 0
     - 752, row-tail only
     - 9,560 / 24,080
     - 9,548 / 24,064
     - 22,226
     - MISS

This pass is still speed-stable and still shows no in-row >400 ns clock stalls
for copy10 or RGB6.  The patterned copy10 trace again showed measurement-
sensitive row-control symptoms: ``clocks_between_lat`` included short 4-clock
groups, and the streaming checker reported thousands of bad address-sequence
and missing-OE rows.  That is consistent with the grounding/timing isolation
above: patterned RGB activity can inflate apparent row-control failures, but
the durable blocker remains row-boundary determinism because even quiet black
captures still show non-64 groups and row-tail gaps.

2026-04-29 heartbeat: seventh patterned baseline
-----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks:

* ``sram-copy-dsram-bench``: 104.784 MB/s, 4,651.292 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.555 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T082906Z-*``.  Saleae exported different capture
spans for the three candidates, so raw row counts are not directly comparable
to earlier runs; the per-row timing shape is still consistent.

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.177
     - 744
     - 744
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.834
     - 0
     - 1,401, row-tail only
     - 21,280 / 49,390
     - 21,275 / 49,374
     - 27,746
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.553
     - 0
     - 563, row-tail only
     - 7,465 / 18,047
     - 7,459 / 18,031
     - 16,699
     - MISS

This remains the same result after accounting for exported capture length:
shared-SRAM movement and local expansion are stable, copy10 and RGB6 have no
in-row >400 ns stalls, and the failures are row-boundary/control failures.  The
patterned copy10 trace again included short 4-clock LAT groups and inflated
address/OE diagnostics, matching the grounding-sensitive behavior seen in the
patterned-vs-black isolation.

2026-04-29 heartbeat: eighth patterned baseline
-----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks:

* ``sram-copy-dsram-bench``: 104.784 MB/s, 4,651.258 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.537 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T105400Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,706.482
     - 994
     - 994
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,049.809
     - 0
     - 840, row-tail only
     - 13,138 / 29,951
     - 13,127 / 29,935
     - 16,971
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.547
     - 0
     - 751, row-tail only
     - 10,413 / 24,063
     - 10,408 / 24,047
     - 22,300
     - MISS

This is another no-drift result.  The copy10 and RGB6 workers still clear the
1,200 Hz aggregate target by counter and still have no in-row clock stalls over
400 ns.  Patterned captures continue to show grounding-sensitive address/OE
diagnostics, but the persistent non-64 LAT groups and row-tail gaps keep the
engineering focus on explicit row prologue/epilogue scheduling.

2026-04-29 heartbeat: ninth patterned baseline
----------------------------------------------

``totem1`` and the no-PIO hook were present.  Serial memory-only checks:

* ``sram-copy-dsram-bench``: 104.786 MB/s, 4,651.378 aggregate FPS, PASS;
* ``rgb6-expand-dsram-bench``: 20.295 MB/s, 3,603.521 aggregate FPS, PASS.

The Saleae-backed patterned baseline was rerun under
``.rp1-runs/rp1-hb-20260429T122640Z-*``:

.. list-table::
   :header-rows: 1

   * - candidate
     - remote aggregate FPS
     - in-row CLK >400 ns
     - long low gaps >400 ns
     - non-64 LAT groups
     - stream rows bad clock
     - stream addr-window changes
     - verdict
   * - ``state32-dsramcache-refillplane-fastpad-unroll8-dwell0``
     - 2,703.165
     - 993
     - 993
     - no LAT edges
     - 0 rows checked
     - 0 rows checked
     - MISS
   * - ``state32-dsramcache-refillplane-copy10-fastpad-unroll8-dwell0``
     - 3,053.125
     - 0
     - 840, row-tail only
     - 13,571 / 30,247
     - 13,557 / 30,231
     - 17,264
     - MISS
   * - ``rgb6cache-refillplane-fastpad-unroll8-dwell0``
     - 2,046.542
     - 0
     - 563, row-tail only
     - 8,034 / 18,047
     - 8,025 / 18,031
     - 16,738
     - MISS

This is still a no-drift result.  Copy10 and RGB6 continue to exceed the
1,200 Hz aggregate target and keep the pixel-clock loop clean.  The misses
remain row-boundary/control failures: row-tail low gaps, non-64 LAT groups,
zero measured address setup in some rows, and patterned address/OE diagnostics
that are known to be sensitive to probe grounding and RGB switching.
