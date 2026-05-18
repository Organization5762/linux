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
- asymmetric pad policy that accelerates only `CLK`,
- then receiver-path or damping work if those stay flat.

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

## 2026-04-30 Current host status

This run did not produce fresh Saleae captures on the local host.

What was verified concretely:

- `rp1_logic_capture.py --preflight` still reports
  `saleae_automation=DOWN port=10430`,
- no local `Logic 2.app` or `Logic.app` is visible in the common
  `/Applications` or `~/Applications` paths,
- and the checked-in low-threshold frontier artifact still shows `B` as the
  dominant victim line.

What changed locally to support the next real capture pass:

- [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_result_summary.py](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_result_summary.py),
  [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_suite_summary.py](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_suite_summary.py),
  and
  [tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py)
  now report the dominant in-row address victim directly as
  `signal:count:share`.

Interpretation rule for the next live SI sweep:

- do not judge `frontier-asymmetric` or `b-victim-electrical` only by total
  chatter rows,
- also check whether the dominant victim stays on `B`, shifts to another line,
  or drops materially in share,
- because that is the fastest way to tell whether a pad tweak changed the real
  coupling shape rather than just moving aggregate noise around.

Suggested next measurement order after the hold-family check:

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
- if the asymmetric sweep is flat, the next likely win is no longer inside RP1
  pad policy.

## Receiver-path implications

The branch should now treat the receiver path more explicitly:

1. close `rowhold-frontier`, then `blankhold-frontier`,
2. run `frontier-asymmetric`,
3. if still marginal, re-test through a known-good `HCT/AHCT`-class translated
   path,
4. if ringing or overshoot is still visible there, try modest source-series
   damping near the driver before reopening software scheduling.

Why that ladder is credible:

- RP1 pads explicitly expose drive, Schmitt, and slew controls,
- Raspberry Pi's GPIO guidance explicitly warns that simultaneous switching
  depends on layout, decoupling, and load,
- TI's `SN74AHCT245` class remains relevant because it accepts TTL-level inputs
  while running from `4.5..5.5 V`,
- TI logic guidance also points toward source-side series damping as the normal
  fix for overshoot and ringing on fast digital edges.

## External ecosystem convergence

Public RP1/HUB75 work now reinforces the current branch direction rather than
arguing for a different architecture.

### 1. The transport-only split is the right split

Three separate public implementations converge on the same basic shape:

- Raspberry Pi's PIOLib route is useful for control-plane setup, but Raspberry
  Pi explicitly notes that firmware-mediated PIO operations add latency and
  that many calls take at least `10 us`. That is fine for provisioning and
  poor for per-row display service.
- Adafruit's Pi 5 PioMatter stack exposes a geometry object plus a framebuffer,
  then lets an RP1-side engine own the live scan loop.
- SmartMatrix describes the same fundamental panel reality: the controller
  continuously cycles row pairs and PWM state; the host-visible image is not
  the runtime scan loop.

What that means for this branch:

- do not reopen any direction that tries to make Linux or PIOLib own row-rate
  service,
- keep `rp1-hub75` as a packer/publication contract,
- keep the RP1-local worker as the owner of `CLK` / `LAT` / `OE` timing.

### 2. The ABI should stay topology-explicit, not bonnet-specific

The current local ABI is already heading in the right direction:

- explicit `panel_count`, `lane_count`, `chain_length`, and
  `addr_line_count`,
- explicit stream format selection,
- explicit row-plane sizing and publication stride metadata.

External projects suggest preserving that generality:

- Adafruit's Pi 5 PioMatter geometry carries address-line count, lane mapping,
  color-plane count, and temporal-plane count explicitly,
- hzeller's `rpi-rgb-led-matrix` needs explicit row-address-type,
  multiplexing, and sometimes panel-specific init sequences,
- SmartMatrix also separates "generic direct-address panels" from more complex
  panel families that break the simple assumptions.

Practical implication:

- avoid baking "single Adafruit bonnet, direct ABCDE panel, no panel init
  quirks" too deeply into the stable worker ABI,
- if more formats are added later, favor metadata that describes topology and
  panel behavior over adding another hard-coded worker family name.

In particular, if this grows beyond the current measured panel class, the next
likely ABI growth is not "more scheduler verbs"; it is metadata for
row-address/multiplex/panel-init variation.

### 3. Receiver-side validation should outrank more scheduler churn

The strongest public field guidance still matches the current bench story:

- hzeller's mature Raspberry Pi stack explicitly calls out insufficient `3.3 V`
  logic, `74HC245` input thresholds, long flat-cable sensitivity, and GPIO
  slowdown as real-world failure causes,
- Adafruit's commercial Pi bonnet path uses onboard `3.3 V` to `5 V` level
  shifters for "clean and glitch free" driving,
- TI's `SN74AHCT245` class remains attractive because it accepts TTL-level
  inputs while running at `5 V`,
- TI guidance on ringing still points first to source-side series damping near
  the driver, typically around the `22..50 ohm` class, while also warning about
  probe-ground artifacts.

That strengthens the next-step ladder already staged locally:

1. close `rowhold-frontier`,
2. close `blankhold-frontier`,
3. run `frontier-asymmetric`,
4. if still marginal, validate through a known-good `HCT/AHCT` path with the
   shortest practical ribbon/cable path,
5. if `CLK` or row-boundary ringing remains, try modest source-side series
   damping before reopening software timing work.

This is now a stronger claim than it was before the external pass:

- if the fast workers survive a translated path, the branch should treat the
  remaining direct-Pi failures as board/interconnect margin rather than a proof
  that another worker family is missing,
- if they do not survive even there, the next likely fix is still electrical or
  panel-specific, not generic Linux-side scheduling.

### 4. One concrete documentation/runtime idea worth keeping in view

Both PioMatter and the older Pi/MCU libraries expose user-facing controls for
color depth versus refresh cost. The local ABI already carries `pwm_bits`,
`dwell[]`, and plane geometry; that is enough to keep the Linux/RP1 contract
future-proof without turning `rp1-hub75` into a policy engine.

So the branch should continue to prefer:

- metadata that lets the RP1 worker choose how to realize the planes,
- small transport additions that help publication or topology,
- and measured receiver-path work,

over adding new packer-side policy for every new timing experiment.

## Direct-Pi promotion ladder

For the top-level goal, the branch needs a stricter promotion rule than
"faster capture looks interesting":

1. keep the conservative all-slow worker as the direct-Pi fallback,
2. only promote the `2574` or `2761` class if it stays clean at `1.8 V`
   full-bundle capture and survives the real receiver path,
3. treat `1.2 V` full-bundle chatter as a discriminator between fast variants,
   not as proof by itself that more software loop edits are warranted,
4. if `rowhold-frontier`, `blankhold-frontier`, and
   `frontier-asymmetric` are all flat, stop spending software budget and move
   to translated-path or source-damping validation.

In practice, the next decision sequence should be:

- close `rowhold-frontier`,
- close `blankhold-frontier`,
- run `frontier-asymmetric`,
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
- [PIOLib: A userspace library for PIO control](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)
- [Adafruit Pi 5 HUB75 geometry and Active3 mapping](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/initialization-config)
- [Adafruit Triple Matrix Bonnet overview](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75?view=all)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [SmartMatrix HUB75 panel overview](https://github-wiki-see.page/m/pixelmatix/SmartMatrix/wiki/HUB75-Panels)
- [TI SN74AHCT245 product page](https://www.ti.com/product/SN74AHCT245)
- [TI guidance on source-series damping for ringing/overshoot](https://e2e.ti.com/support/logic-group/logic/f/logic-forum/1436619/sn74lvc3g17-signal-ringing-after-long-trace)
