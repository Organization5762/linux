# Direct-RIO HUB75 Experiment Log

This file is the working experiment log for direct-RIO HUB75 tuning.
The root copy was missing from the workspace when this run finished, so this
version reconstructs the active baseline from the visible 2026-04-29 notes plus
the fresh 2026-04-30 logic-analyzer captures below.

Recommended entry shape:

```text
### YYYY-MM-DD: short experiment name

Hypothesis:

Candidate:

Command / capture:

Observed:

Conclusion:

Next:
```

## Current Baseline

The useful split is still:

- In-row pixel shift is generally healthy once the worker is inside the
  64-clock row loop.
- Row-boundary/control timing is still the fragile region.

What has held up across captures:

- ordered row loops can keep `clocks_between_lat=64/64/64`
- in-row CLK periods can stay continuous with no >100 ns stalls
- the RGB6 rowloop candidates remain fast enough for the four-panel 1200 Hz
  aggregate target

What still fails on the current bench:

- some candidates that previously looked strict-PASS in the archive now show
  analyzer-visible A/B/C/D edges during the 64-clock active row
- the worst current fast candidate also regresses row-count correctness
- the strict control checker is extremely sensitive to the minimum
  `addr_to_first_clk` margin; on this bench 4-8 ns is not believable enough for
  "direct in Pi" confidence

## Experiment Log

### 2026-04-29: Existing documentation changes the baseline

Hypothesis:

The older copy10/RGB6 row-count failures are not the current baseline; ordered
`RIO_OUT` clocking already fixed the historical non-64-clock row issue for the
STATE32 control-proof path.

Candidate / source:

`tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260429/rp1-hub75-research.rst`

Observed:

- `state32-dsramcache-copy10plane-clkout-regcount-dwell0`:
  `clocks_between_lat=64/64/64`, zero non-nominal rows.
- `state32-dsramcache-copy11plane-clkout-regcount-dwell480`:
  about 1257 aggregate FPS with exact row counts.
- `state32-dsramcache-copy11plane-clkout-regcount-dwell508`:
  about 1201 aggregate FPS with exact row counts but very little counter margin.

Conclusion:

Do not keep tuning from the old toggle-clock failure shape unless the goal is
to isolate that historical bug. The live question is now control-line proof and
signal integrity, not raw ordered-clock correctness.

Next:

Use ordered-clock STATE32 and RGB6 rowloop variants only as modern baselines.

### 2026-04-29: Source hotspots

Hypothesis:

The worker macros already identify the risky regions; future tuning should stay
focused on those boundaries.

Candidate / source:

`tools/testing/selftests/drivers/rp1-pio/rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s`

Observed:

- `PIX` emits the per-pixel RIO writes.
- `SHIFT_ROW_STATE32_LOW_PREFETCH4` can stage the first row word with CLK low.
- `ROW_TAIL_REFILL_*` loops remain the highest-risk region for variable
  boundary length and stale row-state reuse.
- `PULSE_LAT`, `OE_ENABLE`, and `OE_BLANK` derive control writes from the last
  shifted pixel word in some variants, which couples boundary control to
  scan-loop state.

Conclusion:

The right target is still disciplined row-boundary scheduling and cleaner
control-line staging.

Next:

Prefer wrappers that make address setup explicit and avoid ambiguous row-tail
behavior.

### 2026-04-29: Fresh baseline for STATE32 addrsetup dwell480

Hypothesis:

The older conservative STATE32 addr-setup candidate is still a trustworthy
control-proof baseline for current bench measurements.

Candidate:

`state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480`

Command / capture:

`rp1_hub75_measure_candidate.py state32-dsramcache-copy11plane-clkout-addrsetup-regcount-dwell480`

Observed:

- remote counter about `aggregate_fps=1257.944`
- exact `clocks_between_lat=64/64/64`
- in-row CLK stays clean
- `min_addr_to_first_clk_ns=8.0`
- control checker still reports large OE/address semantic failures

Conclusion:

STATE32 ordered-clock remains a useful timing baseline, but not a final
product-like signal-integrity answer.

Next:

Compare against RGB6 rowloop variants that may keep enough setup margin while
running faster.

### 2026-04-29: RGB6 preclk1 dwell10 was the speed front-runner on paper

Hypothesis:

The newer RGB6 `preclk1` rowloop candidate may raise aggregate frame rate while
keeping believable control timing.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1`

Observed in the earlier note:

- remote counter about `aggregate_fps=1691.931`
- exact `clocks_between_lat=64/64/64`
- in-row `CLK` around `32/36/36 ns`
- `min_addr_to_first_clk_ns=104.0`
- OE/LAT semantics looked much better than the conservative STATE32 baseline
- remaining concern was `rows_with_addr_change_during_64_clks=1020`

Conclusion:

This became the "speed first" comparison point, but it still needed fresh
Saleae validation on the current bench.

Next:

Re-run it live and compare against the older RGB-only strict-control branch.

### 2026-04-30: Narrowed-LAT RGB-only path keeps target rate but not strict control on this bench

Hypothesis:

The archive-promoted narrowed-LAT RGB-only rowloop should still be the best
balanced product-shaped path: exact 64-clock rows, about 1200 aggregate FPS,
and enough control margin to survive direct-in-Pi wiring.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr`

RGB6-byte source, per-plane refill, RGB-only row cache, addr2slow, clk2slow,
LAT/OE 2 mA slow, narrow LAT (2 NOP), explicit `addrnop8`.

Command / capture:

```text
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr \
  /var/folders/tn/kwqxs_lx66z0xq7y589tjb940000gn/T/hub75-20260429-rgb6-d213-pattern \
  --capture-python /tmp/saleae-venv/bin/python \
  --run-seconds 2 --capture-seconds 0.005 --capture-delay 0.5 \
  --wait-clean --wait-timeout 30
```

Observed:

- remote counter: `aggregate_fps=1201.958`, verdict `PASS`
- row counts stay exact: `clocks_between_lat=64/64/64`,
  `clock_count_non_nominal=0`
- in-row clock remains clean and fast:
  `CLK in_row_rise_period_ns=28.0/28.0/32.0`
- latch pulse is narrow but consistent: `lat_width_ns=12.0/16.0/16.0`
- probe-visible address activity is materially lower than the old `lat4`
  branch, but not gone:
  `edge_ratio_per_lat_edge=A:0.651 B:1.969 C:0.160 D:1.037`
- strict control still fails on this bench:
  `bad_addr_sequence_mod16=444`,
  `bad_first_clk_addr_sequence_mod16=60`,
  `addr_edges_while_oe_active=38`,
  `rows_with_addr_change_during_64_clks=3732`
- the key blocker is setup margin collapse:
  `min_addr_to_first_clk_ns=4.0`

Conclusion:

This is still the best live balance seen today for row-count correctness,
product-rate throughput, and raw CLK speed. But it is not yet safe to call
"likely direct in Pi" on the current bench because the measured address setup
margin fell to 4 ns and the strict checker no longer passes.

Next:

Determine how much of the remaining failure is real row-address motion versus
RGB-write coupling on the analyzer wiring.

### 2026-04-30: Solid-black isolation shows most residual chatter is RGB-coupled

Hypothesis:

If the remaining B/D activity is mostly probe coupling from per-pixel RGB
writes rather than true row-address motion, forcing RGB black should collapse
most of the "address" edges without changing the row loop itself.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr`
with `RP1_HUB75_SEED_SOLID=black`

Command / capture:

```text
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr \
  /var/folders/tn/kwqxs_lx66z0xq7y589tjb940000gn/T/hub75-20260429-rgb6-d213-black \
  --capture-python /tmp/saleae-venv/bin/python \
  --run-seconds 2 --capture-seconds 0.005 --capture-delay 0.5 \
  --wait-clean --wait-timeout 30 \
  --remote-env RP1_HUB75_SEED_SOLID=black
```

Observed:

- remote counter improved slightly: `aggregate_fps=1203.962`, verdict `PASS`
- in-row clock stayed the same:
  `CLK in_row_rise_period_ns=28.0/28.0/32.0`
- edge ratios collapsed toward the ideal row-counter shape:
  `A:0.500 B:0.281 C:0.156 D:0.068`
- active-row chatter dropped sharply but did not reach zero:
  `rows_with_addr_change_during_64_clks=442`
  versus `3732` on the patterned run
- `addr_edges_during_64_clks` fell from `58136` to `960`
- `min_addr_to_first_clk_ns` still bottomed out at `4.0`
- the remaining errors were concentrated on B/C, with a small D residue:
  `addr_edges_during_64_clks_by_signal=A:0,B:442,C:442,D:76`

Conclusion:

Most of the probe-visible active-row address chatter is coupled from RGB-side
writes, not true row-sequencing failure. But not all of it. The bench still
sees some residual mid-row address activity and the setup margin is still only
4 ns, so this is not yet enough to declare the path product-safe.

Next:

Focus the next code or wiring experiment on increasing true address setup
margin, not on squeezing more row clocks from this branch.

### 2026-04-30: Faster preclk1 push regresses row-count correctness on the current bench

Hypothesis:

The `dwell10 preclk1` candidate might be acceptable if its much higher frame
rate keeps the 64-clock row loop exact and the boundary margin remains credible.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1`

Command / capture:

```text
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  rgb6cache-refillplane-fastpad-rowloop-dwell10-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1 \
  /var/folders/tn/kwqxs_lx66z0xq7y589tjb940000gn/T/hub75-20260429-rgb6-d10-preclk1-serial \
  --capture-python /tmp/saleae-venv/bin/python \
  --run-seconds 2 --capture-seconds 0.005 --capture-delay 0.5 \
  --wait-clean --wait-timeout 30
```

Observed:

- remote counter: `aggregate_fps=1691.947`, verdict `PASS`
- logic timing regressed badly:
  `clocks_between_lat=1/64/127`,
  `clock_count_non_nominal=932`
- in-row shift is slower than the narrowed-LAT branch:
  `CLK in_row_rise_period_ns=32.0/36.0/392.0`
- boundary setup collapsed:
  `min_lat_to_first_clk_ns=8.0`,
  `min_addr_to_first_clk_ns=8.0`
- strict control fails across both row count and address sequence:
  `rows_bad_clock_count=932`,
  `bad_addr_sequence_mod16=932`,
  `bad_first_clk_addr_sequence_mod16=1356`,
  `rows_with_addr_change_during_64_clks=666`

Conclusion:

Reject this candidate for direct-in-Pi use on the current bench. The high frame
rate is not trustworthy if row counts are no longer exact and first-clock setup
collapses into single-digit nanoseconds.

Next:

Do not spend more time on the `dwell10 preclk1` branch until the safer
300 Hz-class path is clean again.

### 2026-04-30: Faster CLK drive on the older LAT4 branch is not the answer

Hypothesis:

If the problem were simply weak clock edges, the older RGB-only `lat4` branch
with stronger `clk12fast` drive should outperform the slowed-clock branch while
remaining disciplined.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-clk12fast-latoe2slow-lat4-rgbsetclr`

Command / capture:

`rp1_hub75_measure_candidate.py rgb6cache-refillplane-fastpad-rowloop-dwell215-rgbonly-addr2slow-clk12fast-latoe2slow-lat4-rgbsetclr`

Observed:

- remote counter: `aggregate_fps=1201.961`, verdict `PASS`
- exact row counts remained intact
- in-row clock stayed fast:
  `CLK in_row_rise_period_ns=28.0/28.0/36.0`
- but analyzer-visible address activity was worse than the narrowed-LAT path:
  `edge_ratio_per_lat_edge=A:0.669 B:2.969 C:0.170 D:1.225`
- strict control was much worse:
  `rows_with_addr_change_during_64_clks=5560`
- `min_addr_to_first_clk_ns` again collapsed to `4.0`

Conclusion:

Higher CLK drive is not the current limiter. It worsens probe-visible coupling
without recovering believable address setup margin.

Next:

Keep `clk12fast` off the shortlist for product-like validation on this bench.

### 2026-04-30: 500 MS/s CLK/LAT-only capture confirms the narrowed-LAT shift envelope is real

Hypothesis:

Even if the seven-wire address probes are coupling badly, a 500 MS/s two-channel
capture should still prove whether the narrowed-LAT RGB-only path has a real and
stable shift-clock envelope.

Candidate:

`rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr`
captured with channels `0,1` only at `500 MS/s`

Command / capture:

```text
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr \
  /var/folders/tn/kwqxs_lx66z0xq7y589tjb940000gn/T/hub75-20260429-rgb6-d213-clklat-500ms \
  --capture-python /tmp/saleae-venv/bin/python \
  --run-seconds 2 --capture-seconds 0.005 --capture-delay 0.5 \
  --wait-clean --wait-timeout 30 \
  --sample-rate 500000000 --channels 0,1
```

Post-process:

```text
python3 tools/testing/selftests/drivers/rp1-pio/rp1_logic_csv_stats.py \
  /var/folders/tn/kwqxs_lx66z0xq7y589tjb940000gn/T/hub75-20260429-rgb6-d213-clklat-500ms/digital.csv \
  --rows 32 --planes 11 --panels 4 --target-aggregate-fps 1200
```

Observed:

- remote counter stayed on target: `aggregate_fps=1201.962`
- 500 MS/s `CLK/LAT` capture shows the real in-row envelope:
  `CLK high_ns=20.0/22.0/22.0`
- in-row period improves relative to the 250 MS/s quantization:
  `CLK in_row_rise_period_ns=28.0/30.0/32.0`
  (about `33.333 MHz` median)
- `lat_width_ns=14.0/14.0/16.0`
- row count remains exact:
  `clocks_between_lat=64/64/64`,
  `clock_count_non_nominal=0`
- `lat_to_next_clk_ns=3410.0/3410.0/136532.0`

Conclusion:

The narrowed-LAT RGB-only branch has a real, stable, roughly 33 MHz shift-clock
envelope. The remaining problem is not in-row clock continuity; it is the
address/control confidence on the seven-wire bench capture.

Next:

The next useful experiment should target true address margin. Best options:

- try a code variant that keeps the narrowed-LAT branch but adds more explicit
  address guard than the current `addrnop8` path
- or rework the bench capture/gnd so the seven-wire address probes can
  distinguish residual true address motion from RGB coupling with confidence

### 2026-04-30: Queue widened-address RGB6 rowloop probes next

Hypothesis:

The current best live RGB6 branch is probably limited by too little
row-address staging time, not by in-row shift speed. Adding four more
row-boundary NOPs should be a cleaner next probe than chasing faster preclk
variants.

Candidate:

- `rgb6cache-refillplane-fastpad-rowloop-dwell213-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop12-rgbsetclr`
- `rgb6cache-refillplane-fastpad-rowloop-dwell209-rgbonly-addr2slow-clk2slow-latoe2slow-lat2-addrnop12-rgbsetclr`

Observed from source review:

- the RGB6 refillplane wrapper already routes row-boundary control through
  `ROW_REGCOUNT_RGB_SETCLR_LOOP`, which stages `r11` into `RIO_OUT` and then
  waits in `ROW_ADDR_STAGE_DELAY` before the 64-clock active loop begins
- the common worker composes address-stage delays additively, so defining both
  `USE_ROW_ADDR_STAGE_NOP4` and `USE_ROW_ADDR_STAGE_NOP8` yields an exact
  `addrnop12` wrapper with no worker surgery
- lowering dwell from `213` to `209` should roughly repay the extra four
  row-boundary NOPs if the goal is to preserve the current ~1200 aggregate FPS
  target while testing for more believable `min_addr_to_first_clk_ns`

Conclusion:

The immediate software move is to probe more setup margin on the same fast RGB6
rowloop shape, not to change the in-row data path again.

Next:

Run both `addrnop12` variants and compare:

- whether `min_addr_to_first_clk_ns` climbs materially above `4 ns`
- whether strict control errors improve on the solid-black isolation run
- whether the dwell-compensated `dwell209` version still holds the 1200 FPS
  aggregate target with exact 64-clock rows
