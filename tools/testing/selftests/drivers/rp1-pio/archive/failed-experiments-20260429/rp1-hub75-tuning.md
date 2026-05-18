# HUB75 Direct-RIO Tuning Snapshot

This file is the active entrypoint for continued HUB75 tuning work.

The detailed chronological experiment log currently lives at:

- [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260429/rp1-hub75-tuning.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260429/rp1-hub75-tuning.md)

## Current Best Candidates

- Preferred direct-Pi candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- High-speed candidate needing receiver-side validation:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- Speed-frontier candidate needing heavy receiver-side validation:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- Raw comparison candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead2-allslow-lat2-clknop-regcount-dwell1`
- High-speed pre-expanded candidate, pending panel-side validation:
  `state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1`

Why these matter:

- They keep exact `64/64/64` clocks between LAT pulses.
- They pass the strict control checker on the normal gray captures.
- The `allslow` pad wrapper keeps the same measured aggregate rate while
  improving low-threshold signal-integrity margin.
- The preferred `splithead1` candidate proves the direct-Pi path no longer
  needs a fully slowed `copydelay6` plane refill. One paced first burst is
  enough to keep the copy-boundary stable on this bench.
- The `clkfast-directctrl` branch is the current best high-speed software path
  at about `2574` aggregate FPS. It keeps gray `1.2 V` and `1.8 V` full-channel
  strict-control passes, but still needs connector-side or panel-side
  validation because full-channel phase at `250 MS/s` remains probe-sensitive.
- The `rowpad1+addrsetup12` branch is the current best balanced fast frontier
  at about `2761.5` aggregate FPS. Reduced-channel `500 MS/s` captures keep
  exact rows on every isolated address bit, but full-channel low-threshold
  phase still looks like bundle-level loading / coupling stress.
- A split-head copydelay5 sweep now passes the same direct-Pi Logic gates as
  the old allslow candidate while improving aggregate FPS from about `2509` to
  about `2525`.
- `USE_COPY_RGB_ONLY` is not viable in the ordered-CLK branch as tested: it
  removes address transitions entirely, so this worker still depends on copied
  state words for row address ownership.
- The pre-expanded copyframe path is much faster at about `4209` aggregate FPS,
  but it fails the `1.2 V` gray Logic stress with heavy address chatter. Treat
  it as a panel-threshold validation candidate, not the current direct-Pi
  margin default.

## What Is Actually Limiting Speed Now

There are now two different limits, depending on which frontier matters.

- For the conservative direct-Pi path, the useful speed limit was the
  copy-boundary publication burst. That is largely solved: `copydelay5` plus a
  single paced first `copy11` burst is already clean.
- For the high-speed branches, the limiting factor is no longer obvious worker
  mis-ordering. The remaining failures split into:
  `phase 3.3 V` full-channel bad-clock rows at `250 MS/s`, which track CLK edge
  visibility and analyzer/probe loading; and `phase 1.8 V` full-channel address
  chatter, which looks increasingly like bundle-level SI stress rather than one
  deterministic row-boundary bug.
- The shared worker already has the relevant software knobs:
  copy-boundary pacing, explicit LAT/OE control, per-address pad control,
  address-setup padding, and row-loop entry alignment. Most of the remaining
  question is which of the fast branches still looks acceptable at the panel
  connector or the real receiver.

In other words: software has already found a clean `2525` class, a gray-clean
`2574` class, and a fast `2761` class. The next uncertainty is receiver-side
margin, not whether there is another obvious local instruction shuffle.

## Grounded Next Ideas

### 1. Prefer receiver-side validation over new micro-scheduling work

- `splithead1-allslow-lat2-clknop-dwell1` is already the conservative
  direct-Pi default.
- `splithead1-clkfast-directctrl-lat2-dwell1` is already the best gray-clean
  high-speed branch.
- `splithead1-clkfast-directctrl-rowpad1-addrsetup12-lat2-dwell1` is already
  the best balanced speed/SI frontier.
- The remaining differentiator between them is now mostly connector-side or
  panel-side behavior, not missing software plumbing.

### 2. If software work continues, focus only on bundle-level aggressor changes

- Do not spend more time on `firstburst1`, `firstburst1post2`, `first8`,
  `copyrgbonly`, `datasetup`, extra sparse `clknop`, or additional plain
  address-drive sweeps. Those branches are already negative.
- The only grounded remaining software angle is reducing simultaneous address /
  RGB aggressors around the row-boundary observation window while preserving the
  proven `splithead1` publication shape and the known fast row-loop alignment.
- If a new worker is built, it should be justified as a bundle-level SI test,
  not as a generic instruction-timing experiment.

### 3. Treat full-channel Saleae phase stress as a discriminator, not absolute truth

The harshest remaining failures are probe-sensitive SI stress cases, especially
`phase` at low threshold. The normal-pattern all-slow captures are already in a
good state for direct-Pi expectations.

If future panel-connector captures with the preferred candidate stay clean, the
next work should move to:

- cable / connector probing location,
- damping / grounding / return-path cleanup,
- real-panel validation instead of more instruction padding.

## Immediate Recommendation

If another bench pass is run next, do not revisit `preclk1`, `addrsetupnop4`,
`setctrl`, plain `copydelay5`, `datasetup`, `copyrgbonly`, or more simple CLK
pad sweeps on the already-measured branches.

Run this promotion order instead:

- conservative direct-Pi baseline:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- high-speed gray-clean branch:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- fast frontier branch:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`

Promotion rule:

- If connector-side or real-panel validation accepts the `2574` branch, it
  becomes the preferred fast candidate.
- If the receiver also accepts the `2761` branch, promote it as the speed
  frontier and treat the Saleae full-channel phase failures as bench-stress
  limits rather than automatic disqualifiers.
- If both fast branches show real receiver problems, stop chasing row-loop
  timing and return to physical SI work instead of more software padding.

### 2026-04-29: New hypothesis queued for the next bench pass

Hypothesis:

The remaining speed path is probably not another instruction-scheduling win.
The current no-`clknop` `splithead1` family already holds exact row clocks and
clean gray control, and the `clkfast` variant cut phase `3.3 V` bad-clock rows
from `5611` to `1306` without changing the worker schedule. That points to CLK
receiver margin being the dominant fast-path issue, not copy-boundary ordering.

Concrete next idea:

- Keep the proven `copydelay5 + splithead1` publication shape unchanged.
- Keep the faster no-`clknop` row loop.
- Sweep only `PAD_CTRL_CLK` across:
  `allslow` (`0x42`) -> `clk4fast` (`0x53`) -> `clkfast` (`0x56`) ->
  `clk8fast` (`0x63`) -> `clk12fast` (`0x73`).

Why this is worth trying:

- It isolates one variable: CLK edge drive / slew.
- It directly tests the current evidence that faster CLK drive helps the
  `phase 3.3 V` bad-clock problem more than extra software padding does.
- It preserves the exact publication/copy timing that already passed the gray
  strict-control gate.
- Earlier row-counted tuning already found `4 mA fast` to be the lowest-drive
  CLK point that still passed strict Saleae row-structure checks. The current
  no-`clknop` frontier should not skip that low-drive fast-slew checkpoint.

Early offline result:

- The candidate files and runner wiring already exist for `clk8fast`,
  `clkfast`, `clk4fast`, and `clk12fast`.
- A dedicated suite profile now exists:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py OUTDIR --profile clk-pad-signal ...`
- `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py --root tools/testing/selftests/drivers/rp1-pio`
  passes after adding that profile, so the next work is hardware measurement,
  not more suite plumbing.

Bench run shape:

- First gate: `phase`, `3.3 V`, full-channel `0..6`, `250 MS/s`.
- First promotion candidate:
  `clk4fast`. If it clears the phase full-channel gate, prefer it over the
  higher-drive variants because it is the least aggressive fast-edge option.
- Promotion rule:
  the first candidate that reaches strict PASS there becomes the fast-path
  favorite for follow-up gray `1.2 V` and phase `1.8 V` validation.
- If none pass, compare bad-clock rows monotonically against CLK pad strength.
  A monotonic trend would justify finer CLK-only pad sweeps before returning to
  instruction timing changes.

### 2026-04-29: Address-prime boundary hypothesis prepared offline

Hypothesis:

The remaining low-threshold full-bundle chatter may come from the first row
state write switching address and RGB together before the first CLK edge.
If the worker predrives only `OE+A/B/C/D`, then presents the full first pixel
word after the existing addr-setup window, the row boundary may look quieter on
the Logic without changing the in-row clock schedule.

Concrete next idea:

- Keep the current fast frontier unchanged:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- Compare it against a new address-prime variant:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-addrprime-lat2-regcount-dwell1`
- Measure first with phase `1.8 V`, reduced `CLK/LAT/OE/B`, `500 MS/s`, then
  phase `1.8 V` full `0..6`, `250 MS/s`.

Why this is worth trying:

- It directly targets the bundle-level failure mode suggested by the reduced
  one-address captures.
- It preserves the proven `splithead1 + copydelay5 + rowpad1 + addrsetup12`
  clock schedule and pad controls.
- It is cheaper than another broader timing or pad sweep and should isolate
  whether simultaneous address+RGB presentation is part of the remaining
  analyzer-visible chatter.

Early offline result:

- Shared worker support now exists via
  `USE_ROW_ADDR_PRIME_BEFORE_FIRST_CLK`.
- A dedicated suite profile now exists:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py OUTDIR --profile addr-prime-signal ...`
- Static expectations are wired into
  `rp1_hub75_static_audit.py`; the next step is bench measurement.

### 2026-04-29: Split-head count sweep reaches 1 paced burst

Hypothesis:

If two paced `copy11` bursts pass, then a single paced burst may be enough to
cover the sensitive plane-publication edge while shaving the last measured
software cost from the split-head prefix.

Tested candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`

Plain-English decode: clean ordered-CLK row boundary, all-slow pad control,
`copydelay5` for the bulk `copy11` refill, and one extra NOP only for the first
copy11 burst after each plane copy starts.

Logic-backed results:

| candidate | pattern / threshold | remote aggregate FPS | strict control | row clocks | addr chatter | min addr setup |
| --- | --- | ---: | --- | --- | ---: | ---: |
| splithead1 | gray / 1.8 V | 2525.559 | PASS | 64/64/64 | 0 | 44 ns |
| splithead1 | gray / 1.2 V | 2525.560 | PASS | 64/64/64 | 0 | 16 ns |
| splithead1 | phase / 3.3 V | 2525.559 | PASS | 64/64/64 | 0 | 48 ns |

Capture artifacts:

- `/tmp/hub75-allslow-copydelay5-splithead1-gray-18v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-gray-12v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-phase-33v-full-20260429`

## 2026-04-29 Background Research Synthesis, round 3

Date: `2026-04-29`

This section captures what public RP1/HUB75 material implies for the current
branch, so the next experiments stay grounded in platform realities rather than
reopening already-settled architecture questions.

### What Public Sources Confirm

#### 1. The permanent runtime must stay on RP1-side execution

The official RP1 peripherals documentation says the host-to-RP1 PCIe path adds
about `1 us` of latency for RIO access at the designed link speed, that reads
cost at least a request plus response, and that ASPM wake can add about `2 us`
(`L0s`) to `5 us` (`L1`) to the first access. The same section says posted
writes can be pipelined, but only if software treats the mapping as device
memory and avoids relying on timely readback.

Implication for this branch:

- The current architecture is the right one:
  Linux packs frames -> shared SRAM publication -> RP1 core1 worker ->
  `PROC_RIO`.
- Host-side direct GPIO timing should not come back into scope.
- Runtime health checks should stay off the hot path; any poll/read dependency
  during active scan works against the RP1 latency model.

Why this matters to current tuning:

- Your best candidates already behave like the RP1 datasheet wants:
  write-only, pre-expanded control ownership, and no dependency on host-side
  reactive timing.
- This makes `splithead1`, `seedoe`, and per-plane publication tuning look like
  the right layer to keep optimizing.

Source:

- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)

#### 2. RIO is still the right low-level GPIO primitive for the worker

The same RP1 documentation describes RIO as a registered GPIO interface with
`RIO_OUT`, `RIO_OE`, and atomic `SET`/`CLEAR`/`XOR` aliases. That matches the
branch's use of prepacked state words and tight `PROC_RIO` ownership.

Implication for this branch:

- The current `STATE32` model maps cleanly onto actual RP1 hardware behavior.
- There is no obvious public-source argument for switching the worker away from
  ordered RIO writes once the control waveform is already stable.
- The main remaining software question is not "which peripheral," but
  "what is the cheapest publication shape that preserves clean row boundaries."

Source:

- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)

#### 3. Shared-SRAM publication bandwidth is probably not the limiting factor

The RP1 documentation describes the DMA engine as having typical per-channel
read bandwidth around `500-600 Mbit/s` and write bandwidth around `2 Gbit/s`.
Separately, this branch's own `rp1-hub75` documentation already computes that
four parallel `RGB6_PACKED` panels at `300 Hz` would need about `19.3 MiB/s`.

Implication for this branch:

- The stable ABI idea of publishing plane-sized blocks or a row-plane ring is
  consistent with the public RP1 bandwidth budget.
- The current evidence that copy-boundary SI and receiver margin dominate is
  believable; there is no sign that the top-level host-to-RP1 transport budget
  is forcing the present failures.
- Treat publication determinism and electrical quietness as the main problem,
  not raw PCIe/DMAC throughput.

Source:

- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Local branch documentation for `rp1-hub75`](Documentation/misc-devices/rp1-hub75.rst)

#### 4. Other Pi 5 HUB75 work also pushes timing down into RP1-local engines

Adafruit's Pi 5 `PioMatter` work takes a different implementation route than
this branch, but the architectural lesson is the same: timing-sensitive HUB75
control moved into RP1-local execution rather than staying host-driven. Their
PIO program consumes a stream that interleaves delay commands with data-count
commands, and their demo code includes explicit temporal-dither scheduling.

Implication for this branch:

- The public competition is not winning by host-side cleverness; it is winning
  by making the RP1-local engine consume coarse published work units.
- There is a design opening to separate "what to display" from "how long to
  dwell" more cleanly, even if the current worker remains `PROC_RIO` rather
  than PIO.
- A future stable ABI could expose schedule metadata, plane descriptors, or a
  row-plane ring contract without changing the present fast path.

Source:

- [Adafruit Pi 5 PioMatter repo](https://github.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter)
- [Raw `protomatter.pio`](https://raw.githubusercontent.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter/main/src/protomatter.pio)

#### 5. Public HUB75 guidance still points at duty-cycle discipline and scope work

Adafruit's `Protomatter` README is not Pi 5-specific, but it is still useful as
general HUB75 signal guidance: maintainers explicitly call out that fixes
should be logic-analyzer or scope backed, that "better on one panel" is often
not general, and that a robust solution tends to keep CLK near `50%` duty
cycle and around `20 MHz` or below.

Implication for this branch:

- Your insistence on exact `64/64/64` clocks and Logic-backed gates is the
  correct optimization policy.
- The `clkfast` improvement on phase captures is compatible with this guidance,
  but only if the faster pad setting does not quietly distort the effective
  duty cycle or row-boundary hold windows.
- If the no-`clknop` frontier remains close, the next software tweak should
  bias toward high/low hold shaping on CLK rather than reopening the whole row
  schedule.

Source:

- [Adafruit Protomatter README](https://raw.githubusercontent.com/adafruit/Adafruit_Protomatter/master/README.md)

#### 6. Public Pi GPIO HUB75 stacks still do not solve Pi 5 directly

`hzeller/rpi-rgb-led-matrix` still documents that Pi 5 is not supported there
and explicitly points users to Adafruit's separate Pi 5 solution.

Implication for this branch:

- This branch is still addressing a real gap, not a duplicated solved problem.
- There is little value in chasing compatibility with the legacy broad-SoC GPIO
  assumptions from older Pi generations.
- It is reasonable to keep pushing on an RP1-native runtime, especially one
  that can evolve into a stable Linux-facing ABI.

Source:

- [rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)

### New Ideas That Follow From The Research

#### 1. Promote row-plane publication as the stable contract, not full-frame residency

The public RP1 bandwidth numbers and your existing `words_per_row_plane` ABI
fields point the same direction: a stable version should treat row-plane blocks
as the native publication unit.

Concrete idea:

- Keep `STATE32` as the direct-Pi margin path.
- Formalize a producer/consumer ring over row-plane blocks with explicit
  sequence numbers, ready bits, and maybe a generation counter per plane.
- Keep the worker strictly write-only while scanning; publish ownership changes
  at plane boundaries only.

Why this is stronger now:

- It aligns with the RP1 latency model.
- It fits the existing UAPI fields already being exported.
- It avoids forcing "whole frame must fit at once" design decisions into the
  long-term ABI.

#### 2. Split "schedule" from "payload" more explicitly

Adafruit's Pi 5 path uses a data-and-delay command stream, which is a useful
reminder that the worker should not need a separate binary for every dwell and
timing variant forever.

Concrete idea:

- Keep the current hand-tuned worker for now.
- Add a tiny immutable config/schedule block that tells the worker:
  dwell table, row-tail constants, LAT width, and whether the first burst after
  plane publication gets extra pacing.
- Leave the hot inner copy and row loop branch-free; only consume schedule data
  at plane or frame boundaries.

Why this may help:

- It reduces binary proliferation for near-identical candidates.
- It preserves the present tuned row loop while making controlled sweeps easier.
- It opens a path toward more reusable `RGB6`/`STATE32` worker families.

#### 3. Try a hybrid "control head + compact body" plane format

Your current mixed-width-copy hypothesis can be generalized one level higher
than instruction scheduling.

Concrete idea:

- Store a short per-row-plane control head as pre-expanded `STATE32` words that
  cover the sensitive row-boundary and first publication window.
- Store the steady-state body in a more compact payload, likely `RGB6_PACKED`
  or `RGB6_BYTE`, and expand only after the fragile boundary has passed.

Why this may be worth trying:

- It localizes the most SI-sensitive region to the format with the strongest
  control ownership.
- It lets the bulk of the plane use a denser format without trusting that dense
  format with row-address handoff.
- It is conceptually consistent with the public Pi 5 approaches that separate
  timing control from bulk pixel transport.

Risk:

- If local RGB6 expansion perturbs the same timing window as the current copy
  burst, this becomes complexity without benefit. That means it should be
  treated as a second-line experiment after the CLK pad sweep and simpler
  publication variants.

#### 4. Measure CLK duty cycle explicitly on the `clk4fast` -> `clk12fast` sweep

The public Protomatter guidance keeps pointing back to duty-cycle quality, not
just edge rate.

Concrete idea:

- For each current `splithead1` CLK-pad candidate, record not only pass/fail
  and bad-clock rows, but also measured high width, low width, and duty-cycle
  error at the panel connector.
- If one fast-slew setting improves phase failures but worsens duty-cycle skew,
  try one-sided hold tuning before changing the rest of the waveform.

Why this is stronger than a raw pass/fail sweep:

- It can distinguish "receiver likes more edge drive" from "receiver likes the
  edge placement change that happened to come with that drive setting."
- It gives a principled next step if `clk4fast` and `clkfast` trade wins across
  different thresholds.

#### 5. Keep runtime reads and incidental APB traffic out of scan experiments

The RP1 RIO documentation warns that reads are expensive and that other
peripheral activity sharing the APB path can affect RIO timing.

Concrete idea:

- During active-scan stress runs, avoid any instrumentation that polls RP1-side
  state on the critical path.
- Prefer latched counters, end-of-run status dumps, or out-of-band capture
  rather than mid-run register peeks.

Why this matters:

- It keeps measurements aligned with the intended write-stream model.
- It reduces the chance that tooling or diagnostics contaminate the exact
  timing being characterized.

### Updated Research-Backed Recommendation

The public-source picture reinforces the current branch direction:

- keep the permanent runtime RP1-local,
- keep the hot path write-only,
- treat row-plane publication and connector SI as the real remaining problems,
- and do not reopen "host-driven GPIO" or "legacy Pi matrix stack" ideas.

That makes the next highest-value sequence:

1. Finish the CLK-pad sweep on the current `splithead1` frontier, with explicit
   connector-side duty-cycle measurements.
2. If one fast-slew CLK setting wins, promote it and only then revisit the
   publication loop.
3. If no CLK setting wins cleanly, try the smallest publication-shape change:
   unrolled first-burst quieting or mixed-width first burst.
4. Only after that, consider a hybrid control-head plus compact-body format or
   a more parameterized stable worker ABI.

### 2026-04-29: Fresh CLK-pad rerun keeps the old promotion

This turn reran the dedicated CLK-only sweep with real Saleae captures instead
of adding more worker variants:

- Command:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-clk-pad-signal-20260429b --profile clk-pad-signal --threshold 3.3 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase`
- Output root:
  `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-clk-pad-signal-20260429b`

Fresh logic-backed results:

| candidate | remote aggregate FPS | full-channel phase `3.3 V` | row-count miss rows |
| --- | ---: | --- | ---: |
| `allslow + clknop` | `2525.544` | PASS | `0` |
| `allslow` no `clknop` | `175.996` | FAIL | `7562` |
| `clk4fast` | `2574.345` | FAIL | `2367` |
| `clkfast` | `2573.546` | FAIL | `2787` |
| `clk8fast` | `2573.545` | FAIL | `43` |
| `clk12fast` | `2574.345` | FAIL | `14` |

What changed from the earlier optimistic read:

- The fast-slew ranking still trends the same way:
  `clk12fast` is best, `clk8fast` is second, and `clk4fast`/`clkfast` are
  worse.
- But on the current bench state, none of the faster no-`clknop` variants
  actually clears the strict full seven-channel direct-Pi gate.
- The old promoted candidate remains the only one that still gives exact
  `64/64/64` row clocks with `control_check=PASS` under the harsh
  `phase` / `3.3 V` / full-channel capture.

Follow-up reduced-channel sanity checks were also run on the best fast candidate:

- `clk12fast`, `500 MS/s`, `CLK/LAT/OE` only:
  `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-phase-33v-500msps-clklatoe-20260429b`
- `clk12fast`, `500 MS/s`, `CLK/LAT/OE/B`:
  `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-phase-33v-500msps-b-20260429b`

Both reduced captures passed with exact `64/64/64` row clocks.

Interpretation:

- The `clk12fast` worker schedule itself is not obviously broken.
- The remaining miss is much more likely to be bundle-loading / probe-location /
  receiver-margin sensitive than another pure instruction-order problem.
- In practical terms: software alone did not produce a faster direct-Pi
  promotion on this rerun. The speed frontier is still about `2574` aggregate
  FPS, but it is not yet safe enough to replace the `2525` aggregate-FPS
  all-slow `clknop` candidate for direct-Pi expectations.

Immediate next recommendation:

- Treat `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
  as the current direct-Pi default.
- If more measurement time is available before any new worker edit, spend it on
  connector-sensitive captures:
  reduced `500 MS/s` `CLK/LAT/OE + {A,C,D}` for `clk12fast`, then panel-side or
  connector-side probing if those also pass.
- Do not spend the next pass on another copy-loop micro-variant unless one of
  those connector-oriented captures proves the fast no-`clknop` miss is purely
  a local Saleae loading artifact.

Conclusion:

One paced `copy11` burst is enough on the current bench. Do not treat
`splithead0` as a new hypothesis; it is the already-tested plain
`copydelay5-allslow` behavior. The next software speed idea should keep this
first-burst quieting but remove split-loop overhead or make the first burst
narrower.

Follow-up result:

- `firstburst1` unrolled the first paced burst and removed the one-iteration
  head-loop branch sequence. It was faster at `2526.337` aggregate FPS, but
  failed gray `1.8 V` full-channel Logic with `control_check=FAIL` and
  `28785` rows with address changes during the 64-clock window.
- `firstburst1post2` added two post-store NOPs after the unrolled first store.
  It was still faster at `2526.335` aggregate FPS, but still failed gray
  `1.8 V` full-channel Logic with `21574` rows with address changes during the
  64-clock window.
- That means the splithead1 branch sequence is part of the measured-good
  timing shape. Replacing it with simple NOP padding is not equivalent on the
  Logic analyzer.
- Keep `splithead1` as the preferred direct-Pi software candidate.

Additional follow-up results:

- `first8` tested the mixed-width copy hypothesis by copying an 8-word first
  burst, then `185` normal `copy11` bursts, then a 5-word tail. It was fast at
  `2526.343` aggregate FPS, but failed gray `1.8 V` full-channel Logic with
  `control_check=FAIL` and `21574` rows with address changes during the
  64-clock window. Narrowing the first store did not reproduce the good
  `splithead1` scheduling.
- `splithead1predec` moved the bulk-loop decrement before the store while
  preserving the splithead1 prefix. It passed gray `1.8 V` full-channel Logic,
  but was not faster (`2525.547` aggregate FPS), so it is not a promotion
  candidate.
- `splithead1 lat1` shortened the LAT pulse from `LAT_PULSE_NOPS=2` to
  `LAT_PULSE_NOPS=1`. It passed gray `1.8 V` full-channel Logic with
  `lat_width_ns=8/8/12`, but was not faster (`2525.542` aggregate FPS), so it
  is not a promotion candidate.
- Current conclusion: the remaining easy row-boundary and first-burst
  instruction shuffles do not improve the measured frontier. Keep
  `splithead1` as the preferred software candidate unless a new architecture,
  panel-side capture, or physical SI change gives a new constraint.

### 2026-04-29: Fast no-clknop candidate reopens the speed path

Hypothesis:

Earlier no-`clknop` attempts failed row clock counting, but the current
`splithead1` publication schedule may be clean enough to tolerate the faster
in-row clock loop. If the failure is mainly CLK edge capture/SI rather than
row-boundary scheduling, stronger drive on CLK alone may recover the waveform
without making address/RGB/control pads more aggressive.

Tested candidates:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-regcount-dwell1`
  - Same as the current preferred `splithead1` candidate, but without
    `USE_CLK_OUT_NOP`.
- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-lat2-regcount-dwell1`
  - Same no-`clknop` row loop.
  - Keeps `PAD_CTRL=0x42` for non-CLK pins.
  - Uses `PAD_CTRL_CLK=0x56`.

Logic-backed results:

| candidate | capture | sample / channels | remote aggregate FPS | result | notes |
| --- | --- | --- | ---: | --- | --- |
| no-clknop all-slow | gray 1.8 V | 250 MS/s, 0..6 | 2574.347 | PASS | strict control, 64/64/64, no chatter |
| no-clknop all-slow | gray 1.2 V | 250 MS/s, 0..6 | 2573.550 | PASS | strict control, 64/64/64, no chatter |
| no-clknop all-slow | phase 3.3 V | 250 MS/s, 0..6 | 2573.550 | FAIL | `5611` bad-clock rows, 60/64/64 |
| clkfast | phase 3.3 V | 250 MS/s, 0..6 | 2573.549 | FAIL | bad-clock rows reduced to `1306`, still 60/64/64 |
| clkfast | phase 3.3 V | 500 MS/s, CLK/LAT/OE | 2573.549 | PASS | exact 64/64/64 |
| clkfast | phase 3.3 V | 500 MS/s, CLK/LAT/OE/A | 2574.350 | PASS | exact 64/64/64 |
| clkfast | phase 3.3 V | 500 MS/s, CLK/LAT/OE/B | 2573.551 | PASS | exact 64/64/64; no short B intervals |
| clkfast | phase 3.3 V | 500 MS/s, CLK/LAT/OE/C | 2574.353 | PASS | exact 64/64/64; no short C intervals |
| clkfast | phase 3.3 V | 500 MS/s, CLK/LAT/OE/D | 2574.350 | PASS | exact 64/64/64 |
| clkfast | gray 1.2 V | 250 MS/s, 0..6 | 2574.351 | PASS | strict control, 64/64/64, no chatter; min addr setup 12 ns |
| clkfast | gray 1.8 V | 250 MS/s, 0..6 | 2573.546 | PASS | strict control, 64/64/64, no chatter |
| clkfast | phase 1.8 V | 250 MS/s, 0..6 | 2573.553 | FAIL | exact 64/64/64, but 3285 rows with address chatter |
| conservative splithead1 | phase 1.8 V | 250 MS/s, 0..6 | 2524.752 | FAIL | exact 64/64/64, but 2784 rows with address chatter |
| clkfast repeat | phase 3.3 V | 250 MS/s, 0..6 | 2573.554 | FAIL | `1710` bad-clock rows, no address chatter |
| clkfast datasetup | phase 3.3 V | 250 MS/s, 0..6 | 2397.556 | FAIL | explicit data/CLK-low write worsened bad-clock rows to `11099` |
| clk12fast | phase 3.3 V | 250 MS/s, 0..6 | 2573.902 | FAIL | improves to `23` bad-clock rows, no chatter |
| clk12fast repeat | phase 3.3 V | 250 MS/s, 0..6 | 2573.882 | FAIL | stable near-pass: `24` bad-clock rows |
| clk12fast | gray 1.8 V | 250 MS/s, 0..6 | 2573.882 | PASS | strict control, 64/64/64, no chatter; min addr setup `44 ns` |
| clk12fast | phase 1.8 V | 250 MS/s, 0..6 | 2573.887 | FAIL | `306` bad-clock rows and `3276` address-chatter rows |
| clk12fast | gray 1.2 V | 250 MS/s, 0..6 | 2573.887 | FAIL | low-threshold margin collapses: `13128` bad-clock rows |
| clk8fast | phase 3.3 V | 250 MS/s, 0..6 | 2571.905 | FAIL | improves to `56` bad-clock rows, no chatter |
| clk8fast | gray 1.8 V | 250 MS/s, 0..6 | 2573.888 | PASS | strict control, 64/64/64, no chatter; min addr setup `44 ns` |
| clk8fast | gray 1.2 V | 250 MS/s, 0..6 | 2573.887 | FAIL | low-threshold margin collapses: `10134` bad-clock rows |
| clk4fast | phase 3.3 V | 250 MS/s, 0..6 | 2573.888 | FAIL | slightly worse than `clkfast`: `1346` bad-clock rows |
| clk4slow | phase 3.3 V | 250 MS/s, 0..6 | 2573.533 | FAIL | slow slew extra drive does not help: `1766` bad-clock rows |
| clkfast reduced | phase 3.3 V | 250 MS/s, CLK/LAT/OE | 2573.537 | FAIL | reduced capture still misses `1776` rows, unlike 500 MS/s reduced PASS |
| clkfast clknop4 | phase 3.3 V | 250 MS/s, 0..6 | 2642.337 | FAIL | sparse high-side NOP is invalid: `10934` bad-clock rows |
| conservative dwell0 | gray 1.8 V | 250 MS/s, 0..6 | 2533.545 | FAIL | exact row clocks, but `12752` rows missing OE-active periods |
| clkfast directctrl | gray 1.8 V | 250 MS/s, 0..6 | 2574.346 | PASS | strict control, 64/64/64, no chatter |
| clkfast directctrl | gray 1.2 V | 250 MS/s, 0..6 | 2573.547 | PASS | strict control, 64/64/64, no chatter |
| clkfast directctrl | phase 3.3 V | 250 MS/s, 0..6 | 2574.349 | FAIL | `1294` bad-clock rows, no chatter |

Capture artifacts:

- `/tmp/hub75-allslow-copydelay5-splithead1-noclknop-gray-18v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-noclknop-gray-12v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-noclknop-phase-33v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-500msps-clklatoe-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-500msps-clklatoe-a-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-500msps-clklatoe-b-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-500msps-clklatoe-c-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-500msps-clklatoe-d-20260429`
- `/tmp/hub75-splithead1-clkfast-gray-12v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-gray-18v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-18v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-phase-18v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-full-repeat2-20260429`
- `/tmp/hub75-splithead1-clkfast-datasetup-phase-33v-full-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-phase-33v-full-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-phase-33v-full-repeat2-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-gray-18v-full-rerun2-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-phase-18v-full-rerun1-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk12fast-gray-12v-full-rerun1-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk8fast-phase-33v-full-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk8fast-gray-18v-full-rerun1-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk8fast-gray-12v-full-20260429`
- `/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-splithead1-clk4fast-phase-33v-full-20260429`
- `/tmp/hub75-splithead1-clk4slow-phase-33v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-phase-33v-250msps-clklatoe-20260429`
- `/tmp/hub75-splithead1-clkfast-clknop4-phase-33v-full-20260429`
- `/tmp/hub75-allslow-copydelay5-splithead1-dwell0-gray-18v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-directctrl-gray-18v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-directctrl-gray-12v-full-20260429`
- `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-full-20260429`

Conclusion:

The no-`clknop` row loop is the first measured path back above `2570` aggregate
FPS while retaining clean gray full-channel control captures. The phase-pattern
failure at 250 MS/s full-channel does not reproduce in reduced 500 MS/s
captures, even with A or D attached, so it may be analyzer-rate/probe loading
rather than worker scheduling.

Do not replace the conservative direct-Pi default yet. Treat
`splithead1-clkfast-lat2-regcount-dwell1` as the high-speed candidate that needs
panel-connector or receiver-side validation. If that validation is clean, it is
the best measured speed improvement over the current `2525.6` FPS preferred
candidate.

The wider CLK-drive sweep now brackets the remaining software pad tradeoff:

- `clk4fast` is not an improvement over the prior `clkfast` setting.
- `clk8fast` and especially `clk12fast` recover almost all of the `3.3 V`
  phase full-channel bad-clock rows while holding the same `~2574` aggregate
  FPS.
- That gain comes directly out of low-threshold margin. Both stronger-drive
  variants pass gray `1.8 V`, but both fail gray `1.2 V` badly; `clk12fast`
  also fails phase `1.8 V` with heavy address chatter.
- So the remaining knob is not finding a new direct-Pi default. It is trading
  full-channel high-threshold edge visibility against the low-threshold margin
  that the conservative direct-Pi recommendation still needs.

Additional phase-threshold note:

At `1.8 V`, both the high-speed `clkfast` candidate and the conservative
`splithead1` candidate keep exact `64/64/64` row clocks but fail the strict
checker due to short address chatter during the 64-clock window. This reinforces
that low-threshold patterned phase captures are an SI stress case, not only a
fast-clock scheduling failure. The high-speed variant is slightly worse on this
metric (`3285` chatter rows vs `2784`), so it still needs receiver-side
validation before promotion.

Additional 500 MS/s reduced-channel result:

The high-speed `clkfast` candidate now passes the phase `3.3 V` reduced-channel
address sweep for all four address bits: CLK/LAT/OE alone, then A, B, C, and D
one at a time. Each reduced capture shows exact `64/64/64` row clocks and no
short address intervals.

The repeat full-channel `250 MS/s` phase capture still fails with bad-clock
rows (`1710`) and no address chatter. This makes the current split more
specific:

- Worker row ordering looks stable.
- Address ownership looks stable.
- The full seven-channel Logic setup is missing some fast CLK edges under the
  phase pattern.
- The evidence is still not strong enough to promote `clkfast` as the
  direct-Pi default without receiver-side or real-panel validation.

Rejected follow-up:

`state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-datasetup-lat2-regcount-dwell1`
adds `USE_DATA_SETUP_BEFORE_CLK` to write the data/CLK-low word before raising
CLK while keeping no `USE_CLK_OUT_NOP`. It was intended to widen low-side setup
without paying the full high-side clknop cost.

The result was worse: phase `3.3 V`, full `250 MS/s` capture fell to `2397.556`
aggregate FPS and failed with `11099` bad-clock rows. Do not pursue this
low-side setup variant unless the row loop is otherwise restructured.

### 2026-04-29: CLK fast-slew pad sweep narrows the SI tradeoff

Hypothesis:

If the `clkfast` full-channel phase miss is mostly CLK edge-shape/load
sensitivity, stronger or faster CLK pad control should reduce bad clock counts
without changing worker scheduling.

Tested variants:

- `clk12fast`: `PAD_CTRL_CLK=0x73`, non-CLK pads `0x42`.
- `clk8fast`: `PAD_CTRL_CLK=0x63`, non-CLK pads `0x42`.
- `clk4fast`: `PAD_CTRL_CLK=0x53`, non-CLK pads `0x42`.

Results:

- `clk12fast` nearly fixes the phase `3.3 V` full-channel capture, reducing
  bad-clock rows from the `clkfast` repeat's `1710` to `24` and `27` on repeat.
- `clk8fast` also improves the same capture to `46` bad-clock rows.
- Both fast-slew variants fail the gray `1.2 V` full-channel margin gate badly.
  `clk12fast` reports `13249` bad-clock rows; `clk8fast` reports `61155`.
- `clk4fast` is not useful: the remote counter collapsed to `6.400` aggregate
  FPS and the phase `3.3 V` full capture still had `1458` bad-clock rows.
- `clk4slow` is also not useful: slow-slew extra drive reported `1766`
  bad-clock rows, worse than the existing `0x56` `clkfast` repeat.

Conclusion:

Fast-slew CLK drive confirms the full-channel phase failure is largely an edge
capture / loading problem, not a row-boundary scheduling problem. But fast slew
also creates unacceptable low-threshold noise in the full-channel setup, so
these variants are not direct-Pi defaults.

Slow-slew extra drive does not solve the problem. The improvement came from
fast slew, and the low-threshold failures came with that same fast-slew choice.

Additional analyzer-isolation result:

The `0x56` `clkfast` candidate fails phase `3.3 V` at `250 MS/s` even when
capturing only CLK/LAT/OE (`1776` bad-clock rows). The same candidate passed
the reduced `500 MS/s` CLK/LAT/OE capture. That means the full-channel phase
miss is primarily a 250 MS/s analyzer edge-resolution problem at the 50 MHz row
clock, not only seven-channel bus loading.

Rejected sparse timing variant:

`state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-clknop4-lat2-regcount-dwell1`
adds a high-side NOP on every fourth pixel. It failed phase `3.3 V`
full-channel capture with `10934` bad-clock rows. The remote counter reported
`2642.337` aggregate FPS, but the Logic result shows the row-loop shape is not
valid for strict HUB75 timing, so do not treat that speed as usable.

Rejected dwell removal:

`state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell0`
removes the one-iteration OE-active dwell from the conservative direct-Pi
candidate. It improved the remote aggregate counter to `2533.545`, but gray
`1.8 V` full-channel Logic failed strict control: clocks remained exact
`64/64/64`, but `12752` checked rows were missing expected OE edges/active
periods. The one-iteration dwell is therefore real OE visibility margin, not
free dead time.

Next software direction:

The remaining obvious one-instruction shortcuts are exhausted:

- Removing `USE_CLK_OUT_NOP` gives speed but needs receiver validation.
- Fast-slew CLK helps high-threshold capture but damages low-threshold margin.
- Slow-slew extra drive does not help.
- Sparse high-side padding invalidates row-clock counting.
- Removing dwell invalidates OE-active visibility.

The next credible software idea is no longer a local timing shave. It is an
explicit-control row-boundary variant that stops deriving LAT/OE writes from
the shifted pixel residue, then measures whether that allows the no-`clknop`
row loop to stay clean with slow pads. Expect this to cost some instructions;
only keep it if Logic shows cleaner control semantics at roughly the `clkfast`
speed tier. Otherwise, move to receiver-side or physical SI validation for the
existing `clkfast` candidate.

### 2026-04-29: Explicit-control boundary keeps clkfast speed and gray margin

Hypothesis:

The fast no-`clknop` row loop may be acceptable if LAT/OE boundary transitions
are no longer derived from the last shifted pixel word. Use RIO SET/CLR writes
for LAT/OE at the row boundary while keeping the same `copydelay5 splithead1`
publication shape and `PAD_CTRL_CLK=0x56`.

Tested candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`

Results:

- Gray `1.8 V` full-channel: PASS, `2574.346` aggregate FPS, exact `64/64/64`,
  no address chatter.
- Gray `1.2 V` full-channel: PASS, `2573.547` aggregate FPS, exact `64/64/64`,
  no address chatter.
- Phase `3.3 V` full-channel: FAIL, `2574.349` aggregate FPS, `1294`
  bad-clock rows, no address chatter.

Conclusion:

This is now the best high-speed software candidate for receiver-side
validation. It keeps the gray low-threshold margin of `clkfast`, avoids
pixel-residue LAT/OE control, and slightly improves the phase `3.3 V`
full-channel miss count versus the prior `clkfast` repeat (`1710`). It still
does not replace the conservative direct-Pi default because the 250 MS/s
phase-pattern analyzer gate remains a miss.

Keep `clk12fast` and `clk8fast` only as receiver-side validation probes. The
preferred direct-Pi software candidate remains the conservative all-slow
`splithead1` with `USE_CLK_OUT_NOP`. The best high-speed software candidate
remains the `0x56` `clkfast` variant because it passes gray low-threshold gates
while `0x63`/`0x73` do not.

### 2026-04-29: Split-head count sweep reaches 2 paced bursts

Hypothesis:

The previous `splithead16` result proved that the direct-Pi failure was not
fixed by slowing the whole `copy11` publication step. The next question was how
small the slowed prefix could be while keeping row-boundary timing clean.

Tested candidates:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead8-allslow-lat2-clknop-regcount-dwell1`
- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead4-allslow-lat2-clknop-regcount-dwell1`
- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead2-allslow-lat2-clknop-regcount-dwell1`

Plain-English decode: these keep the clean ordered-CLK row boundary, the
all-slow pad control, `copydelay5` for the bulk `copy11` plane refill, and add
one extra NOP only for the first `N` copy11 bursts after each plane copy starts.

Logic-backed results:

| candidate | pattern / threshold | remote aggregate FPS | strict control | row clocks | addr chatter | min addr setup |
| --- | --- | ---: | --- | --- | ---: | ---: |
| splithead8 | gray / 1.8 V | 2523.962 | PASS | 64/64/64 | 0 | 44 ns |
| splithead8 | gray / 1.2 V | 2523.961 | PASS | 64/64/64 | 0 | 16 ns |
| splithead8 | phase / 3.3 V | 2524.763 | PASS | 64/64/64 | 0 | 48 ns |
| splithead4 | gray / 1.8 V | 2524.762 | PASS | 64/64/64 | 0 | 44 ns |
| splithead4 | gray / 1.2 V | 2524.760 | PASS | 64/64/64 | 0 | 16 ns |
| splithead4 | phase / 3.3 V | 2524.760 | PASS | 64/64/64 | 0 | 48 ns |
| splithead2 | gray / 1.8 V | 2525.562 | PASS | 64/64/64 | 0 | 44 ns |
| splithead2 | gray / 1.2 V | 2525.561 | PASS | 64/64/64 | 0 | 16 ns |
| splithead2 | phase / 3.3 V | 2524.761 | PASS | 64/64/64 | 0 | 48 ns |

Conclusion:

Two paced `copy11` bursts are enough for the current bench evidence. The next
software experiment is `splithead1`; zero is equivalent to returning to the
known-failing plain `copydelay5-allslow` shape unless the copy loop is changed.

### 2026-04-29: New hypothesis - RGB-only cache on the clean ordered-CLK frontier

Hypothesis:

The clean `seedoe-copydelay6-lat2-clknop` frontier may still be paying for two
jobs at once: pacing the copy11 burst and preventing copied STATE32 control
bits from leaking back into the visible row. If the second job is real, then
masking copied cache words down to RGB-only should preserve the same boundary
protocol while either improving signal margin at delay6 or letting delay5 pass.

Candidates:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay6-copyrgbonly-lat2-clknop-regcount-dwell1`
- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-copyrgbonly-lat2-clknop-regcount-dwell1`

Plain-English decode: ordered `CLKOUT`, explicit addr setup with nop8,
seeded-OE source words, copy11 per-plane DSRAM refill, `LAT_PULSE_NOPS=2`,
`USE_CLK_OUT_NOP=1`, and `USE_COPY_RGB_ONLY` so the shifted cache no longer
carries OE or A/B/C/D bits.

Observed so far:

- The shared worker already supports `USE_COPY_RGB_ONLY` in the copy11 path by
  clearing OE and A/B/C/D bits from copied STATE32 words before they enter the
  row cache.
- Added two new wrappers on the existing clean ordered-CLK seed-OE branch:
  `copydelay5-copyrgbonly` and `copydelay6-copyrgbonly`.
- Added runner, suite, and static-audit coverage for both names so they can be
  rebuilt and measured on the hardware host without ad hoc tree edits.
- This run only completed offline validation; there is no Saleae evidence yet.

Conclusion:

This is the next focused software hypothesis worth bench time. If
`copyrgbonly + copydelay6` remains clean, it becomes the safer control-owned
variant of the current frontier. If `copyrgbonly + copydelay5` also passes,
that is an immediate speed win over the present `copydelay6` baseline.

Next:

Build the two new payloads on the hardware host and compare them directly
against plain `seedoe-copydelay6-lat2-clknop-regcount-dwell1` using the same
gray and black Saleae capture profile. Promote only if row clocks stay
`64/64/64`, `control_check=PASS`, and address chatter remains zero.

That is the most credible remaining path to more speed without giving back the
signal-integrity evidence needed for direct-in-Pi use.

## 2026-04-29 Background Research Synthesis

### 1. Stable ABI should center row-plane blocks, not whole-frame residency

Relevant sources:

- Local ABI/docs:
  `drivers/misc/rp1-hub75.c`,
  `include/uapi/misc/rp1_hub75_if.h`,
  `Documentation/misc-devices/rp1-hub75.rst`
- Kernel userspace ABI guidance:
  <https://docs.kernel.org/userspace-api/fwctl/fwctl.html>
- Public HUB75 stacks:
  <https://github.com/hzeller/rpi-rgb-led-matrix>
  <https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75?view=all>

Why it matters:

- The local UAPI already exposes `words_per_row_plane` and
  `bytes_per_row_plane`, and the local docs already note that a four-panel
  packed frame can exceed the 64 KiB RP1 shared-SRAM window.
- Mature public stacks treat geometry, addressing style, multiplexing, and
  panel quirks as runtime facts, not hidden implementation details.
- Kernel UAPI guidance continues to favor size-first extensible structs, which
  fits the current `rp1h_config` direction well.

Synthesis:

- Keep full-frame mmap as a convenient producer view, but make the stable
  worker-facing contract a row-plane ring or queue.
- Do not let the ABI imply "one whole frame must fit or move at once".
- Before freezing the UAPI, decide the minimum stable metadata for a row-plane
  block: addressing mode, panel personality/init requirement, producer/consumer
  ownership, and any timing policy that materially affects correctness.

### 2. Public drivers treat latch blanking as a real control policy, not a hack

Relevant source:

- <https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA>

Why it matters:

- That driver documents latch blanking as an explicit number of clock periods
  for which output stays disabled before and after LAT to hide row transitions.
- This matches the current local failure mode almost exactly: row counts are now
  mostly disciplined, but address/LAT/OE semantics still decide whether a
  candidate is actually promotable.

Synthesis:

- OE blank lead, LAT width/hold, address setup, and pre-clock count should be
  treated as first-class boundary policy.
- If the eventual ABI should stay compact, encode at least a named boundary
  policy enum rather than burying these choices only in worker binary variants.
- Promotion criteria should keep control-proof counters alongside FPS and
  `clocks_between_lat`.

Concrete logging improvement:

- Add one derived "blanking budget" summary to future measurements:
  OE blank lead, LAT pulse width, LAT hold, address-to-first-CLK, and
  intentional pre-clock count.

### 3. If scan-loop residue keeps contaminating the boundary, split control from pixels

Relevant source:

- <https://docs.rs/hub75-framebuffer/latest/hub75_framebuffer/latched/index.html>

Why it matters:

- That design explicitly separates address/timing words from pixel-entry words.
- The local worker notes already identify the opposite risk in current
  candidates: `PULSE_LAT`, `OE_ENABLE`, and `OE_BLANK` often derive control
  writes from the last shifted pixel word.

Synthesis:

- The current fast path is still a good benchmark, but it may not be the best
  stable-shape design if analyzable control timing matters more than a few
  percent of throughput.
- If the current `preclk1` / `addrsetupnop8` / `seedoe` family stops converging,
  try one explicit-control variant instead of only more padding:
  one row-prologue control word for OE blank + next address, and/or one row-tail
  control word for LAT/OE without reusing pixel residue.

### 4. Future active streaming should look like a DMA-fed ring, not a giant burst

Relevant source:

- <https://docs.kernel.org/driver-api/dmaengine/client.html>

Why it matters:

- DMAEngine explicitly supports slave SG and cyclic-style replenishment, and
  allows slave/cyclic callbacks to submit follow-on work.
- That matches the measured HUB75 cadence much better than a monolithic
  frame-completion model.
- The branch's current `rp1-pio` DMA logging work is useful groundwork if the
  design ever grows an active feeder.

Synthesis:

- No immediate code change is required, but avoid baking a whole-frame,
  one-shot transfer assumption into the design.
- If the branch later moves beyond mmap-only packing, row-plane ping-pong or a
  ring is the least surprising kernel-side shape.

## Research-Driven Next Questions

1. What is the minimum stable row-plane metadata set for a worker ABI that can
   survive panel/addressing variation without reopening the UAPI immediately?
2. Can one explicit-control-word worker variant eliminate the remaining
   address/LAT/OE ambiguity with acceptable FPS loss?
3. Should the eventual boundary contract expose raw timing knobs, or a smaller
   set of named boundary policies validated against known panels?

## 2026-04-29 Background Research Synthesis, round 2

### 5. Panel personality is ABI material, not just userspace policy

Relevant sources:

- <https://github.com/hzeller/rpi-rgb-led-matrix>
- <https://github.com/pixelmatix/SmartMatrix>
- <https://github.com/ironsheep/P2-HUB75-LED-Matrix-Driver>
- Local ABI/docs:
  `include/uapi/misc/rp1_hub75_if.h`,
  `Documentation/misc-devices/rp1-hub75.rst`

Why it matters:

- Mature public stacks do not model HUB75 as one generic panel shape.
- They expose row-address type, multiplexing family, panel chipset/init
  requirement, chaining/parallel layout, and sometimes panel-specific mapping
  as runtime configuration.
- The local UAPI currently captures geometry, stream format, and panel count,
  but not the rest of the panel personality that determines whether a worker
  can safely interpret row data the same way on another bench.

Synthesis:

- Before treating the current UAPI as stable, decide whether the worker-facing
  metadata needs a compact "panel personality" layer.
- The likely minimum is:
  row-address family, multiplexing family, optional panel-init/profile enum,
  and whether address bits are direct GPIO ownership or need helper logic.
- If those choices stay implicit in worker binary names, the next new panel
  family will force either private out-of-band conventions or a UAPI reopen.

Concrete design direction:

- Keep the current generic packer formats.
- Add either a small enum-based personality block to the config/header, or a
  separate extensible descriptor that the worker can reject if unsupported.
- Prefer named personalities over raw boolean flags first; the public drivers
  show that panel quirks cluster into recognizable families.

### 6. Explicit control words are the cleanest escape hatch from pixel-residue timing

Relevant sources:

- <https://docs.rs/hub75-framebuffer/latest/hub75_framebuffer/latched/index.html>
- <https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA>
- Local worker notes in this file around `seedoe`, `copyrgbonly`, and
  `splithead1`

Why it matters:

- The current frontier keeps rediscovering the same constraint: row clocks can
  be correct while promotion still depends on whether OE/LAT/address semantics
  survive the last shifted pixel word and the first copy-publication burst.
- The latched framebuffer design solves that class of problem by making
  address/timing words distinct from pixel-entry words while still keeping a
  DMA-friendly stream.
- The ESP32 DMA stacks treat blanking/latch timing as a deliberate row-tail
  policy, not an accidental consequence of the last pixel.

Synthesis:

- If another software-architecture experiment is warranted, it should be more
  structural than `preclk1`-style padding churn.
- The highest-value new worker shape is probably a hybrid stream:
  pure RGB payload for the row body, plus one short explicit control descriptor
  or control-word tail per row-plane.
- That would let the worker own OE blanking, LAT pulse/hold, next-row address,
  and pre-clock count without depending on copied STATE32 residue to carry
  control truth.

Concrete worker idea:

- Try one prototype where each row-plane publishes:
  RGB payload, then a compact row-tail control record containing next address,
  blanking policy ID, dwell, and any needed pre-clock count.
- Compare it against the current `state32 ... splithead1` frontier on two
  axes:
  FPS cost and whether low-threshold phase chatter disappears without
  copy-burst pacing tricks.

### 7. DMA callback-fed row-plane rings fit both kernel guidance and RP1 limits

Relevant sources:

- <https://docs.kernel.org/driver-api/dmaengine/client.html>
- <https://www.raspberrypi.com/documentation/computers/io-controllers.html>
- Local files:
  `Documentation/misc-devices/rp1-hub75.rst`,
  `drivers/misc/rp1-pio.c`

Why it matters:

- Kernel DMAEngine guidance explicitly permits slave/cyclic callbacks to submit
  follow-on work, which matches a streaming row-plane feeder better than a
  whole-frame "submit and wait" model.
- RP1 exposes an 8-channel DMA controller and only 64 KiB shared SRAM, so the
  architecture already wants bounded in-flight buffers rather than one giant
  residency requirement.
- The branch's new DMA timeout/logging work in `rp1-pio` is the right kind of
  observability if later work introduces a live feeder or bounce-buffered ring.

Synthesis:

- The stable design should keep thinking in terms of two or three row-plane
  slots with explicit producer/consumer ownership, not in terms of a single
  monolithic frame transfer.
- If active streaming is added, sequence numbers and per-slot completion state
  belong in the shared contract early.
- That keeps the mmap packer useful while still allowing a later kernel-side or
  userspace-side feeder to pipeline publication without reopening the data
  model.

Concrete ABI sketch:

- A row-plane slot header would likely need:
  sequence, plane index, row-pair index, payload bytes, format/personality ID,
  and ownership or valid bits.
- The existing `words_per_row_plane` / `bytes_per_row_plane` fields already
  point naturally at this slot size.

### 8. Validation should separate analyzer artefact, connector SI, and panel acceptance

Relevant sources:

- <https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA>
- <https://github.com/hzeller/rpi-rgb-led-matrix>
- Local `clkfast` and low-threshold phase results in this file

Why it matters:

- Public HUB75 stacks consistently warn that level shifting, cable quality,
  power delivery, and panel family all change what timing looks "good enough"
  in practice.
- The local `clkfast` evidence already splits cleanly:
  gray captures are strong, reduced-channel 500 MS/s phase captures are clean,
  but full seven-channel 250 MS/s phase captures miss fast CLK edges.
- That pattern is no longer strong evidence of row-ordering failure. It is at
  least consistent with a measurement/loading problem or a receiver-margin
  issue that only appears under the heaviest observation setup.

Synthesis:

- The next validation step for `clkfast` should not be more micro-padding in
  the worker first.
- It should be receiver-side validation:
  panel-connector captures, real-panel image acceptance, and if possible a
  reduced-probe or different-probe confirmation of CLK integrity.
- Treat direct-Pi promotion and high-speed promotion as separate gates. The
  former wants worst-case conservative proof; the latter wants evidence that
  the receiver actually accepts the faster boundary under realistic loading.

Concrete measurement upgrade:

- Track three validation classes explicitly in future notes:
  analyzer-only bench proof, connector-side electrical proof, and visual panel
  proof.
- Promote `clkfast` only if at least the latter two stay clean.

## Research-driven next moves

1. Define a draft panel-personality descriptor before adding more worker-only
   names that quietly encode addressing and panel-init assumptions.
2. If a new worker experiment is justified, spend it on one explicit
   control-tail prototype rather than another small copy-loop reshuffle.
3. If `clkfast` gets bench time again, make the first run a connector-side or
   real-panel validation pass, not another 250 MS/s full-channel logic replay.

## 2026-04-29 Experiment Log: explicit-control `clkfast` validation

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- status magic: `0x53374e62`
- shape: `splithead1 + copydelay5 + clkfast + directctrl`

What `directctrl` means:

- The in-row CLK loop is still the fast no-`clknop` form.
- LAT/OE at the row boundary are driven with explicit RIO SET/CLR writes.
- The worker no longer derives LAT/OE row-tail transitions from the last
  shifted pixel word.

Logic captures:

- Gray `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-gray-18v-full-20260429`
  passed with aggregate `2574.346`, exact `64/64/64` row clocks, and strict
  control check pass.
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-gray-12v-full-20260429`
  passed with aggregate `2573.547`, exact `64/64/64` row clocks, and strict
  control check pass.
- Phase `3.3 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-full-20260429`
  failed with `1294` bad-clock rows, but no address chatter.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-500msps-clklatoe-20260429`
  passed lint with exact `64/64/64` row clocks.
- Phase `3.3 V`, reduced CLK/LAT/OE plus A/B/C/D one at a time, `500 MS/s`:
  all four captures passed timing-only lint with exact `64/64/64` row clocks
  and no short address-edge intervals at `3.3 V`.
  - A:
    `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-500msps-a-20260429`
    min A-to-next-CLK setup about `48 ns`.
  - B:
    `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-500msps-b-20260429`
    min B-to-next-CLK setup about `48 ns`.
  - C:
    `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-500msps-c-20260429`.
  - D:
    `/tmp/hub75-splithead1-clkfast-directctrl-phase-33v-500msps-d-20260429`.
- Phase `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-phase-18v-full-20260429`
  failed only on address chatter. It still had exact `64/64/64` row clocks,
  no LAT/OE violations, no bad address sequence, and no missing OE-active
  periods. Control checker reported `3339` rows with address changes during
  the 64-clock window and `101128` address edges during clocks.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-phase-18v-500msps-b-20260429`
  kept exact row clocks but still showed low-threshold B chatter:
  about `84941` B edges and `42457` B edges at or below `32 ns`.

Interpretation:

- `directctrl` is a real software improvement for row-boundary semantics:
  gray low-threshold captures keep strict control at the faster `clkfast`
  speed tier.
- The phase `3.3 V` full-channel failure is still consistent with the Saleae
  `250 MS/s` setup missing fast CLK edges, because reduced `500 MS/s`
  CLK/control/address captures pass.
- The phase `1.8 V` failure is not fixed by explicit LAT/OE control and is not
  purely seven-channel loading, because isolated B at `500 MS/s` still shows
  many short low-threshold edges.
- The remaining low-threshold problem is therefore best treated as address-line
  signal integrity / threshold sensitivity, not a row-boundary ordering bug.

Promotion state:

- Keep `clkfast-directctrl` as the best high-speed software validation
  candidate.
- Do not replace the conservative direct-Pi default with it yet. The direct-Pi
  default still has the better all-slow low-threshold story.

## 2026-04-29 Experiment Log: address-pad sweep on `clkfast-directctrl`

Hypothesis:

Low-threshold phase chatter might improve if address pads are driven slightly
stronger while retaining slow slew.

Variant 1:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-addr4slow-lat2-regcount-dwell1`
- status magic: `0x53374e63`
- only change from `clkfast-directctrl`: address pads use `PAD_CTRL_ADDR=0x52`
  instead of inheriting `0x42`.

Logic captures:

- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addr4slow-phase-18v-500msps-b-20260429`
  improved isolated B edge count from about `84941` to `73119`, and B edges
  at or below `32 ns` from about `42457` to `39933`.
- Phase `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addr4slow-phase-18v-full-20260429`
  was worse overall: address-chatter rows rose from `3339` to `4191`, and
  address edges during clocks rose from `101128` to `134504`.

Conclusion:

- Reject full `addr4slow`. It improves one isolated line but makes the
  multi-line address bus worse under full-channel low-threshold observation.
- Stronger address drive appears to increase coupled chatter when all four
  address bits switch in the patterned phase run.

Variant 2:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-b4slow-lat2-regcount-dwell1`
- status magic: `0x53374e64`
- shared worker now supports optional `PAD_CTRL_ADDR_A/B/C/D` defines.
- only B address pad uses `PAD_CTRL_ADDR_B=0x52`; A/C/D remain at the default
  `0x42`.

Logic capture:

- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-b4slow-phase-18v-500msps-b-20260429`
  was worse than baseline: about `93312` B edges and `48895` B edges at or
  below `32 ns`.

Conclusion:

- Reject B-only `4 mA slow`.
- Per-address pad control is useful infrastructure for future isolated tests,
  but this specific B-strength change is not the fix.

Next grounded hypothesis:

- Do not keep increasing address drive. The current captures suggest stronger
  address pads make low-threshold ringing/coupling easier to see.
- The next address-SI software experiment, if any, should go the other
  direction: keep address pads weak/slow and reduce aggressor timing around
  address observation. The most plausible low-cost knob is a connector-side or
  probe-side validation pass first, then a targeted address hold/setup sweep
  only if the connector capture still sees real receiver-risk chatter.
- If another worker is built, prefer a measurement-only address setup/hold
  variant over a pad-strength variant: for example keep `clkfast-directctrl`
  but add one or two extra NOPs after setting A/B/C/D before the first CLK, and
  measure whether low-threshold address chatter during the 64-clock window
  changes at all. If it does not, the chatter is likely not caused by the
  row-boundary timing window.

## 2026-04-29 Experiment Log: address setup sweep on `clkfast-directctrl`

Hypothesis:

If low-threshold phase address chatter is partly caused by the address change
being too close to the first CLK, then extra address setup padding should
reduce chatter during the 64-clock window. This should be tested without
changing pad strength, because stronger address drive already made the full
bus worse.

Variant 1:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- status magic: `0x53374e65`
- only intended timing change from `clkfast-directctrl`: address setup padding
  increases from 8 NOPs to 12 NOPs by combining existing `NOP8 + NOP4`.

Logic captures:

- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup12-phase-18v-500msps-b-20260429`
  passed timing, exact `64/64/64`, aggregate `2561.551`.
  Isolated B chatter improved versus baseline: B edges dropped from about
  `84941` to `63222`, and B edges at or below `32 ns` dropped from about
  `42457` to `31601`.
- Phase `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup12-phase-18v-full-20260429`
  still failed control, but improved versus baseline:
  `3151` address-chatter rows versus `3339`, and `98982` address edges during
  clocks versus `101128`. Min addr-to-first-CLK improved from about `16 ns` to
  about `36 ns`.

Conclusion:

- `addrsetup12` is a real but small improvement for low-threshold phase
  chatter.
- It costs about `0.5%` remote aggregate FPS relative to `addrsetup8`
  `clkfast-directctrl`.
- It does not clear the direct-Pi low-threshold phase gate, so it is not a
  promotion candidate on its own.

Variant 2:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop15-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- status magic: `0x53374e66`
- uses the longest setup slot available from existing macros:
  `NOP8 + NOP4 + NOP2 + NOP1`.

Unexpected result:

- `addrsetup15` changes more than the intended setup window. The in-row clock
  shifts from about `50 MHz` to about `62.5 MHz`, and remote aggregate FPS
  rises to about `2748`.
- This appears to be an instruction-layout/alignment effect. Treat it as a
  speed-frontier discovery, not as simple evidence that three more setup NOPs
  made the row faster.

Logic captures:

- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup15-phase-18v-500msps-b-20260429`
  passed row timing at the faster in-row rate, but low-threshold B chatter was
  much worse: about `170256` B edges and `106855` B edges at or below `32 ns`.
- Gray `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup15-gray-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2747.946`, and min addr-to-first-CLK around `80 ns`.
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup15-gray-12v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2747.946`, and min addr-to-first-CLK around `48 ns`.
- Phase `3.3 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup15-phase-33v-full-20260429`
  failed clock-count checking with `24375` bad-clock rows, but showed no
  address chatter. This is expected to be a harsh analyzer limit at `62.5 MHz`
  with full seven-channel capture.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-addrsetup15-phase-33v-500msps-clklatoe-20260429`
  passed timing with exact `64/64/64` at the `62.5 MHz` in-row rate.

Conclusion:

- Keep `addrsetup15` as a speed-frontier candidate, not a direct-Pi default.
- It gives a large speed jump and passes normal gray low-threshold strict
  control, but patterned phase at low threshold gets worse.
- The current likely explanation is that `addrsetup15` exposed a faster code
  alignment while also reducing analog margin on the phase stress pattern.
- Do not promote it without connector-side or real-panel validation.

Next grounded hypotheses:

1. Find the source of the `addrsetup15` speed jump. Compare object layout or
   disassembly for `addrsetup8`, `addrsetup12`, and `addrsetup15`; if it is
   alignment, make the alignment intentional and then test a variant with the
   faster layout but fewer setup NOPs.
2. If hardware time is available, run connector-side captures for
   `addrsetup15` gray and phase. If the panel/connector receiver accepts the
   `62.5 MHz` row body, this may be a useful high-speed branch despite Saleae
   low-threshold phase chatter.
3. Keep `addrsetup12` as evidence that added setup does modestly reduce
   low-threshold address chatter, but do not spend more software effort on
   setup padding alone unless connector captures show the chatter is a real
   receiver risk.

## 2026-04-29 Experiment Log: row-loop alignment probe

Hypothesis:

The `addrsetup15` speed jump may be an instruction-layout effect rather than a
consequence of longer address setup. If so, shifting the row-loop entry outside
the repeated row body should recover the fast layout while keeping the original
8-NOP address setup.

Variant:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad7-lat2-regcount-dwell1`
- status magic: `0x53374e67`
- adds `USE_ROW_LOOP_ENTRY_PAD7`, which inserts seven 16-bit NOPs before
  `local_row_r7_loop`.
- The padding executes once before the 32-row loop, not once per row.
- The repeated row body keeps the original `addrsetupnop8` timing and the same
  `clkfast-directctrl` pad/control settings.

Disassembly notes:

- `addrsetup8`: `local_row_r7_loop` at `0x20008166`, first CLK-raising `orr`
  at `0x2000817e`.
- `addrsetup12`: same loop entry, first CLK-raising `orr` at `0x20008186`.
- `addrsetup15`: same loop entry, first CLK-raising `orr` at `0x2000818c`.
- `rowpad7`: shifts the loop body to test that fast layout without paying the
  extra setup NOPs in every row.

Logic captures:

- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad7-gray-12v-full-20260429`
  passed strict control, exact `64/64/64`, no address chatter, aggregate
  `2774.346`, and in-row median period about `16 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad7-phase-18v-500msps-b-20260429`
  passed row timing but showed severe low-threshold B chatter: about `175198`
  B edges and `110124` B edges at or below `32 ns`.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad7-phase-33v-500msps-clklatoe-20260429`
  passed with exact `64/64/64` clocks at the faster `62.5 MHz` in-row rate,
  aggregate `2774.345`.

Conclusion:

- The speed jump is confirmed as a row-loop layout/alignment effect. It can be
  obtained with the original 8-NOP address setup.
- `rowpad7` is the new speed-frontier software candidate: it is faster than
  `addrsetup15` and passes the gray `1.2 V` strict-control gate.
- It is not a direct-Pi default because patterned phase at low threshold gets
  much worse. The likely tradeoff is faster CLK/RGB activity causing more
  coupled low-threshold address chatter.

Next grounded hypotheses:

1. Test whether a slightly slower intentional alignment point can keep some of
   the rowpad speed while improving phase low-threshold chatter. Candidate
   class: row-loop entry pad sweep (`rowpad3`, `rowpad5`, `rowpad7`) with the
   same `addrsetupnop8` body.
2. If the panel connector or real panel accepts `rowpad7`, stop optimizing the
   analyzer low-threshold phase stress and treat rowpad7 as the high-speed
   branch. If the connector also shows address sensitivity, prefer `addrsetup12`
   or baseline `clkfast-directctrl`.
3. Do not combine `rowpad7` with stronger address pads first; stronger address
   drive already worsened the full address bus.

Follow-up rowpad5 result:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad5-lat2-regcount-dwell1`
- status magic: `0x53374e68`
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad5-gray-12v-full-20260429`
  passed strict control, exact `64/64/64`, aggregate `2774.304`, and in-row
  median period about `16 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad5-phase-18v-500msps-b-20260429`
  passed row timing but was the worst B-chatter result in this sweep:
  about `213632` B edges and `133875` B edges at or below `32 ns`.

Updated rowpad conclusion:

- `rowpad5` and `rowpad7` both enter the fast `62.5 MHz` row-body class and
  both pass gray `1.2 V` strict control.
- `rowpad5` does not provide a useful middle ground; it worsens the patterned
  low-threshold B stress compared with rowpad7.
- The next rowpad experiment should not assume smaller entry padding improves
  SI. If continuing the sweep, test only one more point (`rowpad3`) to find the
  transition back to the slower `50 MHz` class; otherwise move to connector or
  real-panel validation for `rowpad7`.

Follow-up rowpad3 result:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad3-lat2-regcount-dwell1`
- status magic: `0x53374e69`
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad3-gray-12v-full-20260429`
  failed strict control with only `1` address-chatter row out of `32621`.
- Gray `1.2 V` repeat, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad3-gray-12v-full-repeat-20260429`
  reproduced the same one-row address-chatter miss.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad3-phase-18v-500msps-b-20260429`
  passed row timing and had the best phase-B chatter result in the rowpad
  sweep so far: about `131223` B edges and `82437` B edges at or below
  `32 ns`.

Conclusion:

- `rowpad3` is a tempting SI midpoint, but it is not clean enough for promotion
  because the gray `1.2 V` miss repeated.
- It confirms the fast row-body class already starts at small entry shifts.

Follow-up rowpad1 result:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6a`
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-gray-12v-full-20260429`
  passed strict control, exact `64/64/64`, no address chatter, aggregate
  `2774.320`, and in-row median period about `16 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-phase-18v-500msps-b-20260429`
  passed row timing, aggregate `2775.121`, with about `174515` B edges and
  `109610` B edges at or below `32 ns`.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-phase-33v-500msps-clklatoe-20260429`
  passed with exact `64/64/64` row clocks at the `62.5 MHz` in-row rate.

Updated speed-frontier conclusion:

- `rowpad1` replaces `rowpad7` as the speed-frontier candidate. It is at least
  as fast, passes the gray `1.2 V` strict-control gate, and is slightly better
  than `rowpad7` on the isolated low-threshold phase-B chatter count.
- The whole rowpad family remains worse than baseline `clkfast-directctrl` on
  patterned low-threshold phase chatter. The fast `62.5 MHz` row-body class is
  the likely cause, not the number of entry NOPs.
- Next best work is connector-side or real-panel validation of `rowpad1`.
  If that receiver path accepts it, it is the current fastest software path.
  If not, fall back to `clkfast-directctrl` for high speed or the all-slow
  splithead1 candidate for conservative direct-Pi margin.

## 2026-04-29 Experiment Log: rowpad1 plus address setup

Hypothesis:

`addrsetup12` reduced isolated low-threshold B chatter in the slower
`clkfast-directctrl` layout. Combining it with `rowpad1` might keep the fast
`62.5 MHz` row body while recovering some address margin.

Variant 1:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`
- combines `USE_ROW_LOOP_ENTRY_PAD1` with `USE_ROW_ADDR_SETUP_NOP8` and
  `USE_ROW_ADDR_SETUP_NOP4`.

Logic captures:

- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-gray-12v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.529`, and min addr-to-first-CLK around `32 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-b-20260429`
  passed row timing, aggregate `2761.528`, with about `130030` B edges and
  `81613` B edges at or below `32 ns`.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-33v-500msps-clklatoe-20260429`
  passed with exact `64/64/64` row clocks at the `62.5 MHz` in-row rate.
- Phase `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-full-20260429`
  still failed address chatter: `11929` chatter rows and `506626` address
  edges during clocks. This is only a tiny improvement over plain `rowpad1`
  full-channel phase (`11982` chatter rows and `511106` address edges).

Comparison:

- Versus plain `rowpad1`, `addrsetup12` costs about `0.5%` aggregate FPS
  (`2761.5` vs `2775.1`) and substantially improves isolated B chatter
  (`130030` edges vs `174515`).
- In full-channel low-threshold phase, the improvement is marginal. The
  all-address probe load/coupling still dominates.

Conclusion:

- `rowpad1+addrsetup12` is now the best balanced speed/SI frontier candidate:
  it keeps the fast row class, passes gray `1.2 V`, and has better isolated B
  behavior than plain `rowpad1`.
- It is still not a direct-Pi default because full-channel low-threshold phase
  chatter remains severe.
- Prefer this candidate over plain `rowpad1` for connector-side or real-panel
  validation unless the last `0.5%` speed matters more than SI margin.

Variant 2:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop15-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6c`
- combines `USE_ROW_LOOP_ENTRY_PAD1` with the longest existing setup slot:
  `NOP8 + NOP4 + NOP2 + NOP1`.

Logic captures:

- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup15-gray-12v-full-20260429`
  passed strict control but fell back to the slower `50 MHz` in-row class,
  aggregate `2556.737`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup15-phase-18v-500msps-b-20260429`
  passed timing and reduced B chatter to about `84200` B edges and `42061` at
  or below `32 ns`, close to the slower baseline behavior.

Conclusion:

- Reject `rowpad1+addrsetup15` for speed work. It trades away the fast row
  class and is slower than the existing `clkfast-directctrl` baseline.
- Its cleaner B behavior supports the broader pattern: the low-threshold phase
  stress mainly punishes the `62.5 MHz` row-body class, and enough setup/pacing
  to fix it gives up the speed gain.

Next grounded move:

- Stop adding rowpad/setup combinations until connector-side or real-panel
  validation says the full-channel low-threshold phase chatter is a real
  receiver problem.
- If continuing in software anyway, the next meaningful angle is not more
  setup padding. It is reducing simultaneous address/RGB aggressors in the
  fast row body, or probing a true connector-side receiver view of
  `rowpad1+addrsetup12`.

## 2026-04-29 Experiment Log: CLK pad drive on rowpad1+addrsetup12

Hypothesis:

The `rowpad1+addrsetup12` frontier keeps exact row timing at the fast
`62.5 MHz` row-body rate, but full-channel low-threshold phase captures still
show severe apparent address chatter. If CLK edge shape is coupling into the
address bundle, changing only `PAD_CTRL_CLK` might improve signal integrity
without changing worker scheduling.

Baseline for this branch:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`
- `PAD_CTRL=0x42`, `PAD_CTRL_CLK=0x56`.

Variant 1:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clk4fast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6d`
- changes CLK from `0x56` to `0x53`.

Logic captures:

- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clk4fast-directctrl-rowpad1-addrsetup12-gray-12v-full-20260429`
  passed strict control with exact `64/64/64`, aggregate `2760.736`, and min
  addr-to-first-CLK around `32 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clk4fast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-b-20260429`
  passed timing but showed about `168868` B edges and `105307` B edges at or
  below `32 ns`.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clk4fast-directctrl-rowpad1-addrsetup12-phase-33v-500msps-clklatoe-20260429`
  passed with exact `64/64/64` row clocks.

Variant 2:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clk2slow-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6e`
- changes CLK from `0x56` to `0x42`.

Logic captures:

- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clk2slow-directctrl-rowpad1-addrsetup12-gray-12v-full-20260429`
  passed strict control with exact `64/64/64`, aggregate `2761.537`, and min
  addr-to-first-CLK around `36 ns`.
- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clk2slow-directctrl-rowpad1-addrsetup12-phase-18v-500msps-b-20260429`
  passed timing with exact `64/64/64`, but still showed about `142788` B
  edges and `89141` B edges at or below `32 ns`.
- Phase `3.3 V`, reduced CLK/LAT/OE, `500 MS/s`:
  `/tmp/hub75-splithead1-clk2slow-directctrl-rowpad1-addrsetup12-phase-33v-500msps-clklatoe-20260429`
  missed the timing gate with `152` non-nominal row-clock counts. This is the
  wrong tradeoff: the clock edge is now too weak/slow for the high-threshold
  analyzer view.

Comparison:

- Baseline `0x56` on the same rowpad/setup branch had about `130030` B edges
  and `81613` B edges at or below `32 ns` in the phase `1.8 V` reduced-B
  capture.
- `clk4fast` is worse than baseline on low-threshold B chatter while keeping
  timing.
- `clk2slow` is also worse than baseline on low-threshold B chatter and fails
  the high-threshold reduced CLK/LAT/OE timing gate.

Conclusion:

- Reject both CLK pad-drive variants for this branch.
- Keep `PAD_CTRL_CLK=0x56` as the best measured CLK setting for the fast
  rowpad1+addrsetup12 frontier.
- The low-threshold address chatter is not fixed by simply reducing CLK drive.
  The old fast-slew sweep already showed that stronger/faster CLK can help
  high-threshold clock visibility but harms the low-threshold margin. The
  useful window is narrow and `0x56` remains the best compromise measured so
  far.

## 2026-04-29 Experiment Log: reduced address-line sweep on rowpad1+addrsetup12

Hypothesis:

The full-channel phase `1.8 V` capture on `rowpad1+addrsetup12` may be
penalized by the Logic probe load/coupling of all address lines at once. A
one-address-line-at-a-time `500 MS/s` sweep can distinguish a single bad
address bit from a bus-wide measurement stress.

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Logic captures, all phase pattern, `1.8 V`, reduced CLK/LAT/OE plus one
address bit, `500 MS/s`:

- A:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-a-20260429`
  passed exact `64/64/64`, aggregate `2761.536`, with about `89890` A edges
  and `37162` A edges at or below `32 ns`.
- B:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-b-20260429`
  passed exact `64/64/64`, aggregate `2761.528`, with about `130030` B edges
  and `81613` B edges at or below `32 ns`.
- C:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-c-20260429`
  passed exact `64/64/64`, aggregate `2761.538`, with about `54334` C edges
  and `26974` C edges at or below `32 ns`.
- D:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-500msps-d-20260429`
  passed exact `64/64/64`, aggregate `2761.539`, with about `93706` D edges
  and `61471` D edges at or below `32 ns`.

Conclusion:

- No single reduced address capture shows row-boundary timing failure. Every
  one-address probe kept exact `64/64/64` rows at the fast row-body rate.
- B is still the noisiest isolated address line, then D, then A, then C.
- The severe full-channel phase `1.8 V` failure is most likely a bundle-level
  analyzer/probe-load/coupling stress rather than a deterministic worker bug
  on one address bit.
- This strengthens the case for real connector-side or panel-side validation
  before rejecting the fast frontier purely on the full seven-channel
  low-threshold Logic capture.

Next grounded move:

- Keep `rowpad1+addrsetup12` as the best balanced speed/SI frontier.
- If continuing without panel validation, avoid more CLK pad-drive sweeps.
  Better software experiments would either reduce simultaneous address bundle
  switching or deliberately slow the address bundle only at the one boundary
  where the row address changes.

Additional full-channel phase bracket:

- An attempted intermediate-threshold sweep is not available with the current
  Saleae digital setup. The exposed thresholds are only `1.2 V`, `1.8 V`, and
  `3.3 V`.
- Phase `3.3 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-33v-full-20260429`
  failed the control checker with `14357` bad-clock rows, but address behavior
  was clean: no address chatter, no bad address sequence, no address edges
  while OE was active, and min addr-to-first-CLK around `68 ns`.
- The same candidate already passes phase `3.3 V` reduced CLK/LAT/OE at
  `500 MS/s`, so the full-channel `3.3 V` failure is best interpreted as
  full-probe clock visibility pressure at the `62.5 MHz` row-body rate.

Updated interpretation:

- At `1.8 V`, full-channel phase stress primarily reports address-bundle
  chatter.
- At `3.3 V`, full-channel phase stress primarily reports missed CLK edges.
- Reduced-channel `500 MS/s` captures keep showing the worker itself is
  scheduling deterministic `64/64/64` rows. The remaining uncertainty is
  receiver/load behavior, not abstract row-boundary ordering.

## 2026-04-29 Experiment Log: RGB coupling and addrprime

Hypothesis:

The full-channel low-threshold address chatter on the fast
`rowpad1+addrsetup12` frontier may be driven by RGB switching coupling into the
address probes. If so, zeroing RGB should make the same worker pass, and a
worker variant that separates address setup from first RGB presentation may
reduce chatter.

RGB isolation capture:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`
- Phase `1.8 V`, full `0..6`, `250 MS/s`, seeded with
  `RP1_HUB75_SEED_ZERORGB=1`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-full-zerorgb-20260429`
  passed strict control with exact `64/64/64`, no address chatter, no
  non-nominal row clocks, aggregate `2761.539`, and min addr-to-first-CLK
  around `64 ns`.

Conclusion from RGB isolation:

- This is the strongest evidence so far that the normal full-channel
  low-threshold phase failure is RGB-to-address probe/load/coupling, not
  worker address sequencing.
- The worker can hold exact row timing and clean address behavior at the fast
  `62.5 MHz` row-body rate when RGB outputs are quiet.

Addrsetup13 side branch:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop13-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic after cleanup: `0x53374e70`
- Initial gray `1.2 V` full-channel capture used the pre-cleanup duplicate
  magic `0x53374e6f`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup13-gray-12v-full-20260429`
  passed strict control but was slow: aggregate `2034.355`, median row-body
  period `20 ns`, and one non-nominal Logic row count.

Conclusion:

- Reject `addrsetup13`. It did not preserve the fast class and was slower than
  both `addrsetup12` and `addrsetup15` in this layout.
- The wrapper/status registration was cleaned up so `addrprime` owns
  `0x53375061` and `addrsetup13` owns `0x53374e70`.

Addrprime variant:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-addrprime-lat2-regcount-dwell1`
- status magic: `0x53375061`
- Intent: predrive only `OE+A/B/C/D`, wait the existing addrsetup12 window,
  then present the full first pixel word.

Logic captures:

- Phase `1.8 V`, reduced CLK/LAT/OE/B, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrprime-phase-18v-500msps-b-20260429`
  passed exact row timing, aggregate `2551.145`, with about `89792` B edges
  and `44864` B edges at or below `32 ns`. This improves isolated B chatter
  versus the baseline fast frontier, but the row body drops to the `50 MHz`
  class.
- Phase `1.8 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrprime-phase-18v-full-20260429`
  kept exact `64/64/64` row clocks but still failed address chatter:
  `6269` rows with address changes during the 64-clock window and `227294`
  address edges during clocks. This is much better than the baseline
  `11929` chatter rows but still not clean.
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrprime-gray-12v-full-20260429`
  failed the normal promotion gate with `102` bad-clock rows, `5621` chatter
  rows, and min addr-to-first-CLK around `4 ns`.

Conclusion:

- Reject plain `addrprime` as a promotion candidate. It reduces the RGB-driven
  phase chatter but creates row-start/setup visibility failures on the normal
  gray low-threshold gate.
- The failure mode makes sense: the macro presents the full first pixel word
  immediately before the first clock after address-only priming, so the Logic
  can still see first-RGB presentation as address disturbance near row start.

Addrprime with one first-RGB setup NOP:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-addrprime-rgbsetup1-lat2-regcount-dwell1`
- status magic: `0x53375062`
- Adds `USE_ROW_ADDR_PRIME_DATA_SETUP_NOP1`, a single row-boundary NOP after
  the full first pixel word is presented.
- Gray `1.2 V`, full `0..6`, `250 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrprime-rgbsetup1-gray-12v-full-20260429`
  failed with `165` bad-clock rows and `1625` chatter rows. It stayed fast
  at aggregate `2744.740`, but min addr-to-first-CLK was still around `4 ns`.

Conclusion:

- Reject `addrprime-rgbsetup1`. It is an interesting partial improvement in
  chatter count, but it still fails the normal low-threshold gray gate.
- More row-start-only address priming is unlikely to beat the existing
  `rowpad1+addrsetup12` frontier unless the analyzer is updated to classify
  first-RGB setup separately from address setup.

Updated next hypothesis:

- The highest-value next direction is not more address setup padding. It is
  reducing RGB aggressiveness during the 64-pixel row body while keeping the
  current ordered CLK schedule.
- Since `PAD_CTRL_RGB=0x42` is already the slow/low-drive setting, the likely
  software levers are data phasing or a different RGB publication method. Any
  such attempt must be checked first against the gray `1.2 V` full-channel
  gate, because the addrprime experiments show that partial chatter reductions
  can still break row-start visibility.

## 2026-04-29 Experiment Log: RGB transition density

Hypothesis:

The fast `rowpad1+addrsetup12` frontier may only fail the full-channel
low-threshold phase capture when RGB transitions at high density. Static RGB
and lower-transition RGB patterns should pass if the worker timing is correct
and the failure is mostly coupling/probe-load from row-body RGB switching.

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Full-channel `1.8 V` captures:

- Solid white:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-solidwhite-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2760.853`, and min addr-to-first-CLK around `64 ns`.
- Solid red:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-solidred-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2760.847`, and min addr-to-first-CLK around `64 ns`.
- Walk pattern:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-walk-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.639`, and min addr-to-first-CLK around `64 ns`.

Conclusion:

- Static RGB drive is not the problem. The worker can drive nonzero RGB at the
  fast row rate while keeping clean address/control timing.
- The `walk` pattern also passes, so the issue is not merely "any RGB
  activity". The failing `phase` pattern is a worst-case transition-density
  stress for this wiring/analyzer setup.
- This makes the fast frontier more credible for real panel validation, but it
  does not make the `phase` failure disappear. Direct-Pi confidence still
  depends on whether real content and panel inputs tolerate the same transition
  bursts.

No-address phase isolation:

- Phase `1.8 V`, full `0..6`, `250 MS/s`, seeded with
  `RP1_HUB75_SEED_NOADDR=1`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-18v-full-noaddr-20260429`
  kept exact `64/64/64` row clocks but the Logic still saw address-channel
  pulses: `56514` B edges, `28` D edges, `4578` rows with address changes
  during the 64-clock window, and `28257` B short edges at or below `32 ns`.
- Phase `3.3 V`, full `0..6`, `250 MS/s`, also with address bits forced off:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-33v-full-noaddr-20260429`
  saw zero A/B/C/D edges, but still missed many CLK edges in the full-channel
  high-threshold setup (`28814` bad-clock rows).

Conclusion:

- The low-threshold B-line chatter can appear even when the worker never
  drives the address bits high. That is direct evidence of induced
  address-probe pulses from nearby switching, not real address writes.
- Those induced address pulses do not cross the `3.3 V` Logic threshold in the
  no-address test.
- The full-channel `3.3 V` failure remains a separate CLK visibility/load
  limitation at the `62.5 MHz` row-body rate.

Updated recommendation:

- Keep `rowpad1+addrsetup12` as the fast receiver-validation candidate. The
  new solid/walk/noaddr captures make it a stronger candidate than the raw
  phase full-channel failure alone implied.
- Do not spend more time trying to "fix" address sequencing in this worker
  without a panel-side failure. The evidence now says the phase low-threshold
  address chatter is measurement/coupling under worst-case RGB transitions.
- If another software candidate is attempted, it should be a content/RGB
  transition-shaping experiment, not another row-boundary scheduler tweak.

## 2026-04-29 Experiment Log: masked phase RGB lanes

Hypothesis:

If the full six-lane `phase` pattern is mostly an RGB transition-density
stress, then masked phase patterns should show a threshold: sparse masks pass,
while denser or physically unlucky masks induce low-threshold address-probe
pulses. This also gives a practical content-shaping boundary for real-panel
validation.

Tooling change:

- `rp1_hub75_seed_state32` now honors `RP1_HUB75_SEED_RGB6_MASK` for pattern
  runs. The mask is a 6-bit value applied before converting RGB6 to GPIO pins.
- The seed log now prints `rgb6_mask=0x..`, so mask captures are traceable in
  lint/debug bundles.

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Full-channel `1.8 V` masked phase captures:

- `0x01` single upper red:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask01-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.605`.
- `0x08` single lower red:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask08-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2760.796`.
- `0x09` upper+lower red pair:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask09-18v-full-20260429`
  kept exact row clocks but failed chatter: `908` chatter rows, `26442`
  address edges during clocks, mostly B (`20716`) and D (`5726`).
- `0x12` green pair:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask12-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.591`.
- `0x24` blue pair:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask24-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.590`.
- `0x07` upper RGB only:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask07-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2761.599`.
- `0x38` lower RGB only:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask38-18v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2760.796`.
- `0x3e` all except upper red:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask3e-18v-full-20260429`
  kept exact row clocks but failed chatter: `5557` chatter rows and `114280`
  address edges during clocks, mostly B (`68216`).

Conclusion:

- Single-lane and three-lane half-panel phase masks can pass cleanly at the
  fast row-body rate.
- The full six-lane failure is not just a generic "three or more RGB pins"
  problem: `0x07` and `0x38` both pass.
- Same-color red-pair phase (`0x09`) is enough to induce low-threshold B/D
  chatter, while green and blue pairs pass. That points to physical lane
  placement/probe coupling more than an abstract bit-count rule.
- Dense five-lane phase (`0x3e`) fails substantially but still less severely
  than full six-lane phase. The chatter scales with transition stress and
  physical lane combination.

Updated next move:

- The fast frontier should be tested on real panel content or a connector-side
  receiver view before being rejected. The Logic full-channel `phase` failure
  is now known to be a worst-case RGB transition/probe-coupling stress.
- A useful future tool would be a content-transition limiter or dither mode
  that avoids worst-case simultaneous upper/lower RGB toggles on physically
  sensitive lane combinations. That is a content policy experiment, not a row
  scheduler fix.

No-address masked follow-up:

- `0x09` with address bits forced low:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask09-noaddr-18v-full-20260429`
  showed exact row clocks and zero A/B/C/D edges at `1.8 V`.
- `0x3e` with address bits forced low:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask3e-noaddr-18v-full-20260429`
  also showed exact row clocks and zero A/B/C/D edges at `1.8 V`.

Interpretation:

- The masked `0x09` and `0x3e` chatter requires the address pins to be
  actively present as victims. RGB switching alone did not push quiet
  address-low pins over the `1.8 V` Logic threshold in these two captures.
- This is a stronger SI diagnosis than the earlier full `0x3f` no-address
  run. Full six-lane phase could induce B pulses even with address forced low,
  but the milder masked failures cannot.
- The likely practical risk is therefore simultaneous activity on the address
  bundle plus certain RGB lane combinations, not a deterministic worker bug.

Updated practical guidance:

- Keep treating full six-lane phase as a harsh stress pattern. It is useful
  for finding coupling, but it is no longer a fair standalone promotion gate
  for the fast worker.
- A real direct-Pi validation should include normal content, the `walk`
  pattern, and at least one deliberately harsh mask such as `0x09` or `0x3e`
  before deciding whether content shaping is needed.

Additional `1.2 V` masked threshold checks:

- `0x09` red pair at `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask09-12v-full-20260429`
  kept exact row clocks but became a very noisy address-coupling stress:
  `32356` chatter rows and `3803614` address edges during clocks. This is
  much harsher than the same mask at `1.8 V`.
- `0x07` upper RGB only at `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask07-12v-full-20260429`
  also kept exact row clocks but failed chatter: `42293` chatter rows and
  `1137251` address edges during clocks.
- Solid red at `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-solidred-12v-full-20260429`
  passed strict control with exact `64/64/64`, no address chatter, aggregate
  `2760.774`.

Interpretation:

- `1.2 V` dynamic RGB captures are extremely sensitive coupling diagnostics.
  Even masks that pass full-channel `1.8 V` can fail badly at `1.2 V` while
  row clocks remain exact.
- Static nonzero RGB still passes at `1.2 V`, so this is not a DC level or
  pad-drive problem. It is transition-induced probe/bundle noise.
- Keep the gray/static `1.2 V` captures as conservative control gates, but do
  not use dynamic masked `1.2 V` failures alone to reject the fast worker.

## 2026-04-29 Experiment Log: stronger address victim drive on rowpad1+addrsetup12

Hypothesis:

If the remaining low-threshold address chatter is partly because A/B/C/D are
weak victims under RGB transition coupling, then making only the address pads
stronger while keeping slow slew might reduce false address pulses without
changing the fast CLK path.

Variant:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-addr4slow-lat2-regcount-dwell1`
- status magic: `0x53375063`
- Pad controls: baseline non-CLK `PAD_CTRL=0x42`, CLK `PAD_CTRL_CLK=0x56`,
  address `PAD_CTRL_ADDR=0x52`.

Logic captures:

- Red-pair phase mask `0x09`, full channels, `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addr4slow-mask09-12v-full-20260429`
  kept exact `64/64/64` row clocks and remote aggregate `2761.567`, but
  failed chatter badly: `32463` rows with address changes during the 64-clock
  window and `4540662` address edges during clocks (`A:1697420`,
  `B:1118804`, `C:710868`, `D:1013570`). This is worse than the baseline
  `rowpad1+addrsetup12` red-pair `1.2 V` capture (`32356` chatter rows,
  `3803614` address edges).
- Gray pattern, full channels, `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addr4slow-gray-12v-full-20260429`
  passed strict control with exact `64/64/64`, no address changes during the
  64-clock window, remote aggregate `2761.566`, and minimum
  addr-to-first-CLK setup of `36 ns`.

Conclusion:

- Stronger address drive does not solve the sensitive dynamic coupling case.
  It preserves the clean gray control capture, but it makes the red-pair
  low-threshold stress worse by about `19%` in total address edges.
- Reject this branch. Do not pursue stronger A/B/C/D drive on the fast
  `rowpad1+addrsetup12` frontier unless a future receiver-side measurement
  shows a different failure mode.
- The best next software-side idea is still transition shaping or receiver
  validation, not more address-boundary timing or address-pad strengthening.

## 2026-04-29 Experiment Log: reduced-channel red-pair address victims

Question:

The full-channel `0x09` red-pair phase capture at `1.8 V` fails mostly on B
and D address chatter. Is that still visible when the Logic load is reduced to
CLK/LAT/OE plus one victim line at `500 MS/s`?

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Captures:

- B only, channels `0,1,2,4`, phase mask `0x09`, `1.8 V`, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask09-18v-500msps-b-20260429`
  passed timing with exact `64/64/64` row clocks, no in-row CLK stalls, remote
  aggregate `2760.762`. B still had `36976` edges in the reduced capture, with
  many short intervals (`12408` <= `16 ns`, `16308` <= `32 ns`).
- D only, channels `0,1,2,6`, phase mask `0x09`, `1.8 V`, `500 MS/s`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-mask09-18v-500msps-d-20260429`
  passed timing with exact `64/64/64` row clocks, no in-row CLK stalls, remote
  aggregate `2760.763`. D had fewer induced edges than B: `14244` total, with
  `5096` <= `16 ns` and `6943` <= `32 ns`.

Interpretation:

- The full-channel `0x09` failure is not a row-clock-count or row-boundary
  scheduling failure. The fast worker remains exact under the reduced-channel
  view.
- B and D can still show short induced pulses at `1.8 V`, with B much worse
  than D. This supports the physical coupling/probe-victim explanation and
  identifies B as the priority receiver-side risk line for red-pair content.
- The useful next validation is not another global pad/timing change. Test the
  same fast candidate at the connector or real panel, and if B produces a real
  receiver failure, try content transition shaping that avoids simultaneous
  upper/lower red toggles on the most sensitive patterns.

## 2026-04-29 Experiment Log: red-pair transition shaping

Hypothesis:

The red-pair `0x09` phase failures may be caused less by "red is present" and
more by simultaneous upper/lower red transitions. A content policy that staggers
the lower-half phase relative to the upper half should reduce B/D victim pulses
without touching the fast worker.

Tooling change:

- `rp1_hub75_seed_state32` now accepts
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-stagger`.
- The pattern keeps the same six RGB pins available, but maps the lower-half
  RGB bits onto different phase bits. For the red-pair mask `0x09`, upper red
  still uses phase bit 0 while lower red uses phase bit 1, avoiding the worst
  simultaneous upper/lower red toggles in the original `phase` pattern.

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Logic captures:

- Red-pair mask `0x09`, `phase-stagger`, full channels, `1.8 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-stagger-mask09-18v-full-20260429`
  passed strict control with exact `64/64/64`, no in-row CLK stalls, zero
  address chatter, remote aggregate `2761.562`, and minimum
  addr-to-first-CLK setup of `64 ns`.
- Red-pair mask `0x09`, `phase-stagger`, full channels, `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-stagger-mask09-12v-full-20260429`
  still failed low-threshold chatter, but improved dramatically versus the
  original red-pair `phase` stress: `5355` chatter rows and `134684` address
  edges during clocks versus `32356` chatter rows and `3803614` address edges
  for the original `0x09` `1.2 V` capture.
- Full RGB mask `0x3f`, `phase-stagger`, full channels, `1.8 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-stagger-18v-full-20260429`
  kept exact row clocks but failed chatter worse than the original full
  `phase` stress: `59678` chatter rows and `2514086` address edges during
  clocks. This is not a universal replacement for `phase`.

Conclusion:

- Content transition shaping can materially improve a specific problematic
  lane combination without reducing worker speed. This is the strongest
  software-side evidence so far that the red-pair B/D issue is simultaneous
  aggressor coupling, not row-boundary ordering.
- The shaping policy must be lane-aware. Naively rotating all lower-half RGB
  phase bits helps `0x09` but makes full six-lane RGB stress worse.
- Next content-shaping work, if pursued, should target only the known bad
  upper/lower red simultaneity or should use a transition-budgeted pattern
  generator. Do not promote `phase-stagger` as a general display policy.

## 2026-04-29 Experiment Log: red-only transition shaping

Hypothesis:

The broad `phase-stagger` pattern proved that red-pair simultaneity matters,
but it also rotated green and blue and made full RGB worse. A narrower policy
that changes only lower red should keep the `0x09` improvement while avoiding
the full-RGB regression.

Tooling change:

- `rp1_hub75_seed_state32` now accepts
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-redstagger`.
- Compared with original `phase`, only lower red changes: upper red stays on
  phase bit 0, lower red moves to phase bit 1. Lower green and lower blue keep
  the original row-offset phase mapping.

Candidate:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- status magic: `0x53374e6b`

Logic captures:

- Full RGB mask `0x3f`, `phase-redstagger`, full channels, `1.8 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-redstagger-18v-full-20260429`
  kept exact `64/64/64` row clocks and remote aggregate `2761.557`, but still
  failed chatter: `10774` chatter rows and `365388` address edges during
  clocks. This is a modest improvement over original full `phase` at `1.8 V`
  (`11929` chatter rows, `506626` address edges), and far better than broad
  `phase-stagger` (`59678` chatter rows, `2514086` address edges).
- Red-pair mask `0x09`, `phase-redstagger`, full channels, `1.8 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-redstagger-mask09-18v-full-20260429`
  passed strict control with exact `64/64/64`, zero address chatter, remote
  aggregate `2760.759`, and minimum addr-to-first-CLK setup of `64 ns`.
- Red-pair mask `0x09`, `phase-redstagger`, full channels, `1.2 V`:
  `/tmp/hub75-splithead1-clkfast-directctrl-rowpad1-addrsetup12-phase-redstagger-mask09-12v-full-20260429`
  still failed the very low-threshold dynamic stress, but held exact row
  clocks and reduced chatter to `5361` rows and `135070` address edges during
  clocks. This is essentially the same improvement as broad `phase-stagger`
  and far lower than original red-pair `phase` (`32356` rows, `3803614`
  address edges).

Conclusion:

- Red-only transition shaping is the better content experiment. It fixes the
  red-pair `1.8 V` full-channel failure without broadly rearranging all RGB
  lanes.
- It is not enough to make full six-lane phase pass, but it improves full RGB
  chatter versus the original stress and avoids the broad-stagger regression.
- If a real panel or connector receiver shows red-pair sensitivity, the first
  content-side mitigation to try is a red-only upper/lower transition limiter,
  not global lower-half phase rotation.

## 2026-04-29 Offline hypothesis: Gray-coded phase ordering

Hypothesis:

The next useful content-side probe should reduce overall per-pixel RGB edge
density, not just red-pair simultaneity. A Gray-coded walk through the 3-bit
phase space should keep a six-lane dynamic stress pattern while minimizing
simultaneous bit flips from one pixel to the next.

Tooling change:

- `rp1_hub75_seed_state32` now accepts
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- This keeps the existing upper/lower mapping, but replaces the raw binary
  phase value with Gray code independently for the upper and lower halves.

Early offline check:

- Local transition counting on the seed formulas gave:
  `phase`: average `3.48` RGB bit flips per pixel step, same-color upper/lower
  pair flip events `R 2016`, `G 496`, `B 120`.
- `phase-redstagger`: average `2.97` bit flips per step, pair events
  `R 992`, `G 496`, `B 120`.
- `phase-graycode`: average `2.00` bit flips per step, pair events
  `R 512`, `G 128`, `B 120`.

Why this is worth a bench pass:

- It is a larger reduction in aggregate transition density than the existing
  red-only stagger idea, while keeping a fully dynamic six-lane pattern.
- It does not touch the worker, copy schedule, or pad controls, so any change
  on Logic should be attributable to content-side transition ordering.

Next measurement:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- Pattern:
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`
- Gate:
  full channels `0..6`, `250 MS/s`, first at `1.8 V`, then at `1.2 V`.

Decision rule:

- If `phase-graycode` beats `phase-redstagger` on full-channel chatter without
  disturbing row clocks or aggregate rate, promote it as the next
  content-shaping discriminator.
- If it does not materially improve on `phase-redstagger`, stop iterating on
  synthetic phase policies and return to connector-side or panel-side
  validation.
