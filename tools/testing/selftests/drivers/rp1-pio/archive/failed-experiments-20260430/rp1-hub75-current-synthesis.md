# RP1 HUB75 Tuning Synthesis

This file is the branch-level synthesis note for the current `rp1-hub75`
direction.

Detailed bench chronology lives in:

- [tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md)

Primary local implementation context:

- [drivers/misc/rp1-hub75.c](/Users/lampe/code/linux/drivers/misc/rp1-hub75.c)
- [include/uapi/misc/rp1_hub75_if.h](/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h)
- [Documentation/misc-devices/rp1-hub75.rst](/Users/lampe/code/linux/Documentation/misc-devices/rp1-hub75.rst)
- [drivers/misc/rp1-pio.c](/Users/lampe/code/linux/drivers/misc/rp1-pio.c)

## Current branch read

- The Linux side should stay transport-only; RP1-local code should continue to
  own row timing and signal shape.
- The current software-side search is already narrow. The open question is no
  longer "which new row loop should exist", but "which electrical profile lets
  the existing fast loops survive a real receiver path".
- The two fast workers that still matter are the gray-clean `2574` class and
  the faster `2761` class. The remaining uncertainty is mostly receiver margin,
  connector behavior, and bundle-level coupling.

## What is already closed enough

- `addrprime` and `addrprime+rgbsetup1` are measured negatives on the current
  full-bundle low-threshold gate. They should stay demoted.
- If `rowhold-frontier` and `blankhold-frontier` are flat, more generic
  row-boundary churn is not justified.
- Host-driven timing is not the direction. RP1 transport publication plus an
  RP1-local scan worker remains the correct architecture.

## What the archive already rules out electrically

The remaining work should explicitly preserve these measured negatives:

- stronger `ADDR` drive is not the next likely win,
- lower- or altered-`CLK` drive on the `2761` frontier is not the next likely
  win,
- and more row-loop reshuffling is not the next likely win unless the narrow
  hold-family probes actually move the low-threshold result.

Why those are already closed enough:

- `clkfast-directctrl` improved row-boundary semantics, but its remaining
  `1.8 V` / `1.2 V` failures still presented as in-window address chatter
  rather than bad `LAT` / `OE` ordering.
- Full-bus `ADDR` strengthening (`4 mA slow`) improved some isolated victim
  captures, but made the full-channel low-threshold bus worse. That points away
  from "just drive address harder" and toward bundle coupling or receiver
  sensitivity.
- Lowering or retuning only `CLK` drive on the faster
  `rowpad1+addrsetup12` frontier did not recover the low-threshold chatter.
  The useful `CLK` window already appears narrow, and the current
  `PAD_CTRL_CLK=0x56` class remains the best measured compromise.

That means the remaining credible direct-Pi knobs are now:

- tiny boundary holds that leave the proven fast loop intact,
- targeted per-line victim mitigation on the dominant `B` address line,
- combined `CLK`-help plus `B`-specific mitigation on top of a conservative
  bundle,
- asymmetric pad policy that accelerates only `CLK`,
- then receiver-path or damping work if those stay flat.

## 2026-04-30 New hypothesis: `B`-victim-first electrical sweep

The strongest new direct-Pi hypothesis from the current checked-in artifacts is
now narrower than "try a different whole-bundle pad profile":

- `B` is carrying roughly half of the in-row address chatter across the known
  low-threshold failing captures,
- that makes `B` the first address line worth treating as a routed receiver
  victim rather than as part of a uniform `ADDR` bundle,
- so the next fastest falsifiable sweep is to weaken or slow only `B` on top
  of the current `2525` / `2574` / `2761` promotion ladder.

Why this is a better immediate probe than another bundle-wide change:

- stronger full-bundle `ADDR` drive is already a measured negative,
- the failures are not evenly distributed across `A/B/C/D`,
- and the tooling already supports per-line pad overrides without a new worker
  binary.

What changed locally:

- [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_run_candidate.sh](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_run_candidate.sh)
  already accepts `RP1_HUB75_PAD_DRIVE_A/B/C/D` and
  `RP1_HUB75_PAD_SLEW_A/B/C/D`,
- [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py)
  already exposes a `b-victim-electrical` pad profile that stages a `B`-only
  sweep on the current promotion candidates.

Suggested next measurement once Logic is available:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile b-victim-electrical \
  --sample-rate 250000000 \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Interpretation rule:

- if one `B`-only slower/weaker pad variant materially improves the low-threshold
  full-bundle captures while keeping the `1.8 V` clean pass and the current FPS
  class intact, prefer that targeted electrical mitigation over another worker
  variant,
- if the `B`-only sweep is flat, then the next likely direct-Pi win is no
  longer on a single address victim line.

## 2026-04-30 Additional electrical frontier staged

The most credible next direct-Pi speed-vs-integrity experiment is now an
asymmetric pad sweep:

- keep `RGB` / `ADDR` / `LAT` / `OE` at slower, weaker settings,
- selectively push only `CLK` stronger/faster,
- compare that directly against the existing binary-default pads on the `2574`
  and `2761` workers.

Why this is the right next knob:

- RP1 exposes per-pad drive (`2/4/8/12 mA`) and slew (`fast`/`slow`) controls,
  so this is a first-class hardware knob rather than a bench hack.
- The current failures already split by symptom:
  faster `CLK` edges help the high-threshold bad-clock captures,
  while full-bundle faster/stronger drive hurts low-threshold chatter.
- Raspberry Pi's own GPIO guidance warns about simultaneous-switching-output
  limits, which matches the current bundle-level failures well.

What changed locally:

- [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py)
  now exposes a `frontier-asymmetric` pad profile that keeps the non-clock
  bundle at slow-slew `2 mA` or `4 mA`, while selectively pushing only `CLK`
  to `4 mA` or `8 mA` fast slew.
- The same tool now also exposes `frontier-bclk-hybrid`, which keeps the
  bundle conservative, pushes only `CLK`, and then overrides `B` separately so
  the two leading electrical hypotheses can be tested together.

Suggested next measurement order after the hold-family check and the `B`-victim
check:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-asymmetric \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Interpretation rule:

- if one asymmetric profile materially improves the `2761` or `2574` worker at
  the low-threshold full bundle without breaking the `1.8 V` clean pass, prefer
  that electrical profile over inventing another worker family,
- if the asymmetric sweep is flat, run the new hybrid pass before declaring RP1
  pad policy exhausted:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-bclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

- if the hybrid sweep is flat too, the next likely win is no longer inside RP1
  pad policy.

## Receiver-path implications

The branch should now treat the receiver path more explicitly:

1. close `rowhold-frontier`, then `blankhold-frontier`,
2. run the targeted `B`-victim electrical sweep,
3. run `frontier-asymmetric` if the `B`-only sweep is flat,
4. run `frontier-bclk-hybrid` if the separate `B` and asymmetric sweeps are
   both flat,
5. if still marginal, re-test through a known-good `HCT/AHCT`-class translated
   path,
6. if ringing or overshoot is still visible there, try modest source-series
   damping near the driver before reopening software scheduling.

Why that ladder is credible:

- RP1 pads explicitly expose drive, Schmitt, and slew controls,
- Raspberry Pi's GPIO guidance explicitly warns that simultaneous switching
  depends on layout, decoupling, and load,
- TI's `SN74AHCT245` class remains relevant because it accepts TTL-level inputs
  while running from `4.5..5.5 V`,
- TI logic guidance also points toward source-side series damping as the normal
  fix for overshoot and ringing on fast digital edges.

## Direct-Pi promotion ladder

For the top-level goal, the branch needs a stricter promotion rule than
"faster capture looks interesting":

1. keep the conservative all-slow worker as the direct-Pi fallback,
2. only promote the `2574` or `2761` class if it stays clean at `1.8 V`
   full-bundle capture and survives the real receiver path,
3. treat `1.2 V` full-bundle chatter as a discriminator between fast variants,
   not as proof by itself that more software loop edits are warranted,
4. if `rowhold-frontier`, `blankhold-frontier`, the targeted `B`-victim sweep,
   `frontier-asymmetric`, and `frontier-bclk-hybrid` are all flat, stop
   spending software budget and move to translated-path or source-damping
   validation.

In practice, the next decision sequence should be:

- close `rowhold-frontier`,
- close `blankhold-frontier`,
- run the targeted `B`-victim sweep,
- run `frontier-asymmetric` only if that sweep is flat,
- run `frontier-bclk-hybrid` only if the separate sweeps stay flat,
- if a winner appears, validate it at the connector or panel,
- if no winner appears, treat the remaining limitation as electrical rather
  than scheduler-local.

## If more direct-Pi context is needed after that

If the current queue comes back flat and more context is still worth gathering,
the next useful context should separate "single victim line" from "whole-bus
bundle stress" rather than creating another worker family.

The most credible follow-up diagnostics are:

- one-address-line-at-a-time reduced-channel captures at higher sample rate on
  the `2761` frontier, to confirm whether one line dominates or whether the
  full bundle is the real aggressor,
- real receiver or translated-path captures using the same `phase-graycode`
  seed, so the branch can compare analyzer-only chatter against what the panel
  or level shifter actually cares about,
- source-side damping checks only after the asymmetric pad sweep is shown flat,
  because damping is the next physical SI lever once RP1 pad policy stops
  moving the result.

Sources:

- [RP1 Peripherals: GPIO pad controls](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Raspberry Pi GPIO drive-strength guidance and SSO caution](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
- [TI SN74AHCT245 product page](https://www.ti.com/product/SN74AHCT245)
- [TI guidance on source-series damping for ringing/overshoot](https://e2e.ti.com/support/logic-group/logic/f/logic-forum/1436619/sn74lvc3g17-signal-ringing-after-long-trace)
