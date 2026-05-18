# HUB75 Direct-RIO Tuning Snapshot

Archived stale root snapshot. The active entrypoint for continued HUB75 tuning
work is `../../HUB75_TUNING.md`.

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
- Best content-shaped fast-frontier discriminator:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
  with `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`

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
- The same `rowpad1+addrsetup12` worker is materially cleaner under the
  `phase-graycode` content seed: fresh `2026-04-29` seven-channel captures kept
  exact `64/64/64` row clocks at about `2761` aggregate FPS and reduced
  full-channel chatter from `phase-redstagger`'s `10521` rows / `359146`
  in-row address edges to `0` at `1.8 V`, and from `56346` rows / `3334501`
  edges to `4920` rows / `176264` edges at `1.2 V`.
- A fresh `2026-04-30` follow-up closed the queued
  `phase-graycode-redguard` question on that same `2761.5` worker: it also
  stayed exact at `1.8 V`, and at `1.2 V` it landed at `4806` chatter rows /
  `194328` in-row address edges. That is not a meaningful enough improvement
  over plain `phase-graycode` to justify promoting another synthetic content
  policy.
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

## 2026-04-30 Bench Pass: Content-Shaping Comparator Closed

Worker under test:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`

Fresh full-channel Saleae captures at `250 MS/s`, channels `0..6`:

| seed pattern | threshold | remote aggregate FPS | control result | key outcome |
| --- | --- | ---: | --- | --- |
| `phase-redstagger` | `1.8 V` | `2761.514` | FAIL | `10544` chatter rows, `359022` in-row address edges |
| `phase-graycode` | `1.8 V` | `2761.514` | PASS | exact `64/64/64`, `0` chatter rows |
| `phase-graycode-redguard` | `1.8 V` | `2761.515` | PASS | exact `64/64/64`, `0` chatter rows |
| `phase-graycode-redguard` | `1.2 V` | `2761.514` | FAIL | `4806` chatter rows, `194328` in-row address edges |

Interpretation:

- `phase-graycode-redguard` preserves the fast worker and keeps the same clean
  `1.8 V` full-channel result as `phase-graycode`.
- It does not materially outperform `phase-graycode` where the margin matters.
  The earlier `phase-graycode` `1.2 V` run already reached `4920` chatter rows /
  `176264` in-row address edges; the new redguard run slightly reduced chatter
  rows but increased total in-row address edges.
- That makes this a closure result, not a promotion result. The content-policy
  sweep should stop at `phase-graycode` unless a real receiver later points
  specifically at upper/lower red simultaneity.

## 2026-04-29 Bench Rerun: `clk12fast` Reduced-Channel Sweep Completed

This turn spent the bench time on fresh Saleae captures instead of new worker
variants.

Worker under test:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clk12fast-lat2-regcount-dwell1`

Pattern / threshold:

- `phase`, `3.3 V`

Fresh reduced-channel captures at `500 MS/s`:

| channels | result | remote aggregate FPS | key logic result |
| --- | --- | ---: | --- |
| `CLK/LAT/OE` | PASS | `2573.609` | exact `64/64/64`; no in-row CLK stalls |
| `CLK/LAT/OE/A` | PASS | `2574.423` | exact `64/64/64`; `A_to_next_clk_setup_ns=48/899/1756` |
| `CLK/LAT/OE/B` | PASS | `2573.607` | exact `64/64/64`; `B_to_next_clk_setup_ns=48/1756/3630` |
| `CLK/LAT/OE/C` | PASS | `2573.620` | exact `64/64/64`; no non-nominal rows |
| `CLK/LAT/OE/D` | PASS | `2573.621` | exact `64/64/64`; no non-nominal rows |

Matched full-channel rerun at `250 MS/s`:

| channels | result | remote aggregate FPS | key logic result |
| --- | --- | ---: | --- |
| `0..6` | FAIL | `2573.616` | only `68` bad-clock rows; zero address chatter; exact in-row CLK timing |

Important measurement constraint:

- The Saleae on this setup rejects `500 MS/s` when all seven digital channels
  are enabled, so full-bundle captures are currently limited to `250 MS/s`.

Interpretation:

- The `clk12fast` worker is now clean on every reduced `500 MS/s` address
  slice, including the previously unmeasured `A`, `C`, and `D` cases.
- The matched full seven-channel rerun still misses, but only via
  `bad_clock_count=68`; it shows `addr_chatter=0`,
  `rows_with_addr_change_during_64_clks=0`, and no in-row CLK stalls over
  `400 ns`.
- That makes the remaining miss look even less like row scheduling and even
  more like a combined analyzer-resolution / full-bundle SI observation limit.

New promotion guidance:

- Keep the conservative `splithead1 allslow + clknop` candidate as the direct-Pi
  default.
- Keep `clk12fast` as the leading fast validation branch when the goal is raw
  speed, because the reduced-channel rerun now clears every isolated address
  aggressor check at `~2574` aggregate FPS.
- Do not spend the next software pass on more copy-loop or row-loop
  micro-scheduling unless a real receiver or connector-side measurement shows a
  deterministic logic error that the current reduced-channel captures missed.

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

### 1a. Re-rank the speed frontier around the pre-expanded `copyframe` path

Saved Saleae captures now make the fast-path priorities more specific:

- the RGB6 `dwell213` refill branch still reaches about `1202` aggregate FPS,
  but both its patterned and forced-black captures keep the same collapsed
  `min_addr_to_first_clk_ns=4.0`, so it is still not a credible direct-Pi
  promotion path on this bench,
- forcing RGB black on that RGB6 worker drops in-row chatter from about
  `3732` rows / `58136` edges to `442` rows / `960` edges, which is useful
  evidence that most of that branch's remaining activity is content-coupled
  victim behavior rather than deterministic row-address motion,
- the pre-expanded
  `state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1`
  path is materially different: it is much faster at about `4209` aggregate
  FPS, keeps believable setup (`min_addr_to_first_clk_ns=104.0`), and already
  passes strict control on solid-black and `3.3 V` captures.

Interpretation:

- if live Logic capture becomes available again, the highest-value remaining
  speed question is not another small row-tail shuffle on the `2761` worker.
  It is whether that pre-expanded copyframe path stays acceptably quiet on
  `phase-graycode`, or whether its remaining gap is fundamentally
  content-shaped and therefore belongs to receiver-side / connector-side SI
  work instead of more software retiming.

### 2. If software work continues, focus only on bundle-level aggressor changes

- Do not spend more time on `firstburst1`, `firstburst1post2`, `first8`,
  `copyrgbonly`, `datasetup`, extra sparse `clknop`, or additional plain
  address-drive sweeps. Those branches are already negative.
- Do not keep iterating synthetic `phase-*` remaps past `phase-graycode`
  unless panel-side evidence clearly implicates content-specific red-pair
  stress.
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

### 3a. Live Logic is still blocked on this host as of 2026-04-30

Fresh preflight on `2026-04-30`:

- `saleae_automation=DOWN port=10430`
- `logic_app_candidates=none`
- `detail=No Logic 2 app found in common local install paths`

That means the staged `blankwindow-frontier`, `ctrlrgb-frontier`, and
content-sensitive `copyframe` sweeps are all still waiting on the same local
capture blocker. Until that changes, saved capture analysis is the only honest
direct signal-integrity evidence.

When Logic is available again, prefer this command before reopening the
blank-window software frontier:

- `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py OUTDIR state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1 --seed-profile state32-graycode-vs-black --thresholds 3.3,1.8 --channel-set full=0,1,2,3,4,5,6`

Promotion rule for that sweep:

- if black stays clean and `phase-graycode` is also acceptable, promote the
  pre-expanded copyframe branch as the main speed-frontier validation path,
- if only black stays clean, stop spending software time on copyframe timing
  and treat the remaining miss as content-shaped receiver / wiring SI.

## 2026-04-30 New active hypothesis: Blank-window frontier on `phase-graycode`

Hypothesis:

- The next worthwhile software probe is not more row-loop churn. It is a tiny
  OE blank-window shift on top of the proven fast worker
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
  while keeping `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- `blanklead1` / `blanklead2` are the best first shots because they widen the
  fully blanked LAT window without delaying the next visible row. If one wins,
  that points to OE/LAT handoff margin rather than generic row-start timing.
- `oeenable1` / `oeenable2` are the secondary probes. They delay visible-row
  enable after blanking and should only win if the receiver wants settle time
  after OE releases, not more blanking ahead of LAT.

Offline evidence from this run:

- The `blankwindow-frontier` variants are already fully wired through
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/Makefile`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/Makefile),
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_run_candidate.sh`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_run_candidate.sh),
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py),
  and [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py).
- The only structural change per candidate is the intended one-NOP or two-NOP
  knob: `OE_BLANK_LEAD_NOPS` for `blanklead*` and `OE_ENABLE_NOPS` for
  `oeenable*`.
- Static validation is clean after restoring the SI-matrix frontier ordering to
  match the staged profile definitions.

Bench command to run when Logic is available again:

- `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-blankwindow-frontier-20260430 --profile blankwindow-frontier --threshold 1.8 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`
- Repeat the same profile at `--threshold 1.2` if any `1.8 V` variant wins.

Promotion rule:

- If `blanklead1` or `blanklead2` materially lowers chatter versus plain
  `rowpad1+addrsetup12` without disturbing exact `64/64/64`, promote that as
  the next fast-frontier candidate.
- If only `oeenable*` helps, treat the result as receiver settle-time evidence
  and expect a possible brightness/dwell tradeoff.
- If neither family moves the frontier, stop spending software time on row-tail
  timing and treat the remaining gap as physical SI / probing / receiver-path
  work.

## 2026-04-30 New active hypothesis: Control-tail RGB blanking on `phase-graycode`

Hypothesis:

- The next software-side lever worth testing is not more row-start padding. It
  is suppressing stale RGB drive during the blanked LAT/OE tail on top of the
  proven fast worker
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
  while keeping `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- `ctrlrgbblank` is the first probe because the strongest prior evidence is
  content-coupling, not row ownership: `SEED_ZERORGB=1` made the same fast
  worker pass full-channel `1.8 V` phase stress with exact `64/64/64`, and the
  later masked/red-pair sweeps identified simultaneous RGB aggressors as the
  main remaining bundle-level risk.
- `ctrlrgbblank-blanklead1` is the second probe because it combines residue
  removal with the best-looking blank-window adjustment, without reopening the
  row loop or copy boundary.

Offline evidence from this run:

- The `ctrlrgb-frontier` candidates were already fully wired through
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/Makefile`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/Makefile),
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py),
  [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py),
  and [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py).
- The only structural delta in `ctrlrgbblank` is `USE_CTRL_RGB_BLANK`; the
  combined branch adds only `OE_BLANK_LEAD_NOPS=1` on top of that. No row-loop,
  copy-loop, or pad-control drift was introduced.
- Fresh offline checks passed:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py`
  and
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_tool_selftest.py`.

Bench command to run when Logic is available again:

- `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-ctrlrgb-frontier-20260430 --profile ctrlrgb-frontier --threshold 1.8 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`
- Repeat the same profile at `--threshold 1.2` only if either `ctrlrgbblank`
  variant improves the `1.8 V` full-channel result without breaking exact row
  clocks.

Promotion rule:

- If `ctrlrgbblank` materially lowers chatter versus plain `rowpad1+addrsetup12`
  at the same `~2761` aggregate FPS, promote it ahead of the blank-window-only
  family as the next fast-frontier candidate.
- If only `ctrlrgbblank-blanklead1` wins, treat that as evidence that both
  stale control-tail RGB state and LAT blank-window width matter together.
- If neither `ctrlrgbblank` branch moves the frontier, stop spending software
  time on control-tail shaping and fall back to receiver-side / connector-side
  validation as the primary next step.

Current blocker:

- A live suite launch was attempted from this machine, but local capture is
  currently blocked by missing Logic 2: `detail=No Logic 2 app found in common
  local install paths`.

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

## 2026-04-29 Background Research Synthesis, round 6

Date: `2026-04-29`

This round narrows the remaining stable-ABI questions using kernel UAPI
guidance and mature public HUB75 drivers rather than more waveform folklore.

### 1. Formalize the future SRAM queue as an explicit SPSC ring

The local branch already has the right ingredients for row-plane publication:
`words_per_row_plane`, aligned transport strides, and even selftest helpers that
seed multiple fixed-size slots. The missing part is not another payload format;
it is an explicit single-producer/single-consumer contract.

Kernel documentation points in exactly that direction:

- the circular-buffer guidance assumes one producer and one consumer with head
  and tail indices,
- the perf mmap ring shows the memory-ordering pattern needed when producer and
  consumer run lockless across CPUs.

Implication:

- If `rp1-hub75` grows beyond static mmap snapshots, the stable metadata should
  describe a real SPSC ring, not an underspecified "slot array".
- Power-of-two `slot_count` is the least surprising shape because it matches the
  kernel circular-buffer helpers and cheap wrap arithmetic.

Concrete contract sketch:

- `slot_count`
- `slot_stride`
- `data_head` / `producer_head`
- `data_tail` / `consumer_tail`
- `commit_head` if publication and completion must be distinguished
- a documented acquire/release barrier rule for publishing and reclaiming slots

Why this matters:

- It turns the current row-plane concept into something userspace and a future
  worker can reason about mechanically.
- It also avoids a common trap where slot ownership is "implied" and later has
  to be repaired after underflow, overwrite, or wrap races show up.

Sources:

- [Circular Buffers](https://docs.kernel.org/6.15/core-api/circular-buffers.html)
- [Perf ring buffer memory synchronization](https://docs.kernel.org/userspace-api/perf_ring_buffer.html)

### 2. Keep ioctl extensibility boring and strict

The current local UAPI already starts correctly by putting `size` first and
using `copy_struct_from_user()`. The next step is to stay disciplined when the
header grows.

Kernel UAPI guidance strongly suggests:

- extend structs with new zeroed fields,
- reject unknown non-zero tail bytes,
- add a new ioctl number instead of overloading old semantics with version
  fields when behavior meaningfully changes.

Implication:

- Do not treat `RP1H_VERSION` as a future escape hatch for semantic overload.
- If row-plane rings, active streaming, or explicit ownership controls become
  qualitatively new operations, they likely deserve new ioctls rather than a
  silent reinterpretation of `RP1H_CONFIG`.

Concrete recommendation:

- Reserve more explicit padding / reserved words now in config and mmap header.
- Document "must be zero" semantics for new reserved fields from the start.
- Keep transport-description growth inside `RP1H_CONFIG`, but mint new ioctls
  for runtime queue control or live feeder operations.

Why this matters:

- It protects the prototype from painting itself into an ABI corner.
- It keeps userspace probing simple and matches newer kernel UAPI patterns.

Sources:

- [ioctl based interfaces](https://docs.kernel.org/next/driver-api/ioctl.html)
- [IOMMUFD general ioctl format](https://docs.kernel.org/6.6/userspace-api/iommufd.html)

### 3. Separate panel quirks from geometry before they get encoded in worker names

The public HUB75 ecosystem has accumulated distinct axes that are not the same
thing:

- geometry (`rows`, `cols`, chain count, parallel lanes),
- row addressing mode,
- multiplex mapping,
- pixel mapper / lane mapper,
- panel-chip initialization quirks.

The mature `hzeller` stack exposes those as separate controls such as chain,
parallel, row-address type, multiplexing, pixel mappers, and panel type. That
is useful here even though it does not support Pi 5 directly: it shows what
eventually becomes user-visible state once more panels are tried.

Implication:

- `mapper_id` alone is not enough if the branch expects to cover outdoor panels,
  ABC-addressed oddities, or FM6126A-style init requirements later.
- Stable metadata should keep panel topology separate from panel quirk identity.

Concrete ABI sketch:

- topology:
  `lane_count`, `chain_length`, `addr_line_count`
- logical mapping:
  `mapper_id`, `row_addr_type`, `multiplex_type`
- panel quirk identity:
  `panel_type` or `panel_init_id`

Why this matters:

- It prevents "new panel support" from becoming "new worker file plus new
  packed stream interpretation".
- It also keeps the packer transport-oriented while acknowledging that some
  panels need explicit initialization or remapping policy.

Sources:

- [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix)
- [Adafruit initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)

### 4. If active streaming ever lands, model it after callback-fed DMA periods

The existing `rp1-pio` driver already contains DMA plumbing, bounce buffers, and
transfer-state logging. Kernel DMAengine guidance suggests the natural streaming
shape is not "submit one giant transfer forever", but either:

- scatter-gather descriptors,
- cyclic DMA with fixed periods,
- or callback-driven refill of the next chunk.

Implication:

- A future active row-plane feeder should think in periods equal to one slot or
  a small slot batch, not whole frames.
- Slot completion and refill can be mapped onto DMA callbacks without changing
  the logical producer/consumer model.

Why this helps current branch thinking:

- It aligns the future runtime story with upstream kernel primitives that are
  already designed for continuous refill.
- It also matches the already-observed reality that full-frame residency is the
  wrong unit once the stream outgrows practical RP1 SRAM.

Sources:

- [DMA Engine API Guide](https://docs.kernel.org/driver-api/dmaengine/client.html)
- [`/Users/lampe/code/linux/drivers/misc/rp1-pio.c`](/Users/lampe/code/linux/drivers/misc/rp1-pio.c)

## Round 6 Decision Pressure

- The next design decision should probably be "what is the minimum stable
  row-plane SPSC ring header?" rather than "which extra worker filename should
  exist next?"
- The next ABI decision after that should be "which panel/topology/quirk fields
  must be explicit before `panel_count` becomes misleading?"
- None of the public sources changed the core architecture call:
  keep close-coupled scan timing on RP1-local execution, not on host-driven
  mailbox or userspace GPIO loops.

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

## 2026-04-29 Synthesis: what remains worth doing

At this point the remaining grounded work splits cleanly into promotion,
receiver validation, and one narrow software fallback.

What is now settled:

- Keep
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
  as the conservative direct-Pi default. It already passes the strongest
  normal-pattern gates with exact row clocks.
- Keep
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
  as the main speed-frontier promotion candidate. The later solid, walk,
  masked, and reduced-channel captures all support "real fast worker, worst
  case probe/SI stress" more than "hidden scheduling bug".
- Stop spending time on `addrprime` row-boundary variants for this worker.
  Both plain `addrprime` and `addrprime-rgbsetup1` improved some chatter
  metrics but failed the normal gray `1.2 V` gate, so they are not a clean
  direct-Pi path.

What the evidence now points to:

- The most credible fast-path SI risk is not generic address ownership. It is
  bundle-level coupling that shows up most strongly with simultaneous
  upper/lower red activity, with B as the primary victim line and D as the
  secondary one.
- The full-channel `phase` failures are therefore best treated as a stress
  discriminator. They still matter, but they no longer justify reopening broad
  worker timing sweeps by default.
- If a real receiver rejects the fast frontier, the first software fallback
  should be content shaping that de-correlates upper/lower red transitions.
  The current `phase-redstagger` experiments justify that direction; generic
  lower-half phase rotation does not.

Practical next queue:

1. Validate the current promotion trio at the connector or real panel before
   adding more worker variants:
   `splithead1-allslow-lat2-clknop-dwell1`,
   `splithead1-clkfast-directctrl-lat2-dwell1`,
   `splithead1-clkfast-directctrl-rowpad1-addrsetup12-lat2-dwell1`.
2. If the fast frontier only shows failures on red-pair-heavy real content,
   try a red-only transition limiter or equivalent content policy before
   changing worker timing.
3. Only return to CLK-pad or duty-cycle sweeps if the connector-side receiver
   still shows real clock misses at the fast row-body rate.

New grounded software idea, only if receiver validation is blocked:

- Add a seed/content mode that preserves the present fast worker but enforces a
  bounded upper/lower red transition budget per pixel clock window. This is
  more justified than another row-boundary experiment because the existing
  masked and red-stagger captures already identify a specific aggressor pair.

## 2026-04-29 Bench Update: `phase-graycode` beats `phase-redstagger`

Date: `2026-04-29`

What changed:

- The queued `phase-graycode` content-shaping run was exercised on the real
  Saleae + `totem1` bench.
- The first attempt failed for a useful reason: the remote
  `rp1_hub75_seed_state32` binary was stale and did not yet support
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- After rebuilding that helper on `totem1`, four full seven-channel captures
  were run against the current speed-frontier worker.

Measured captures:

- `phase-graycode`, `1.8 V`, full channels:
  PASS, exact `64/64/64`, remote aggregate `2761.446`,
  `rows_with_addr_change_during_64_clks=0`,
  `addr_edges_during_64_clks=0`,
  `edge_ratio_per_lat_edge=A:0.500 B:0.269 C:0.125 D:0.065`.
- `phase-redstagger`, `1.8 V`, full channels:
  remote aggregate `2761.455`, but control FAIL with
  `10521` chatter rows and `359146` address edges during clocks.
- `phase-graycode`, `1.2 V`, full channels:
  remote aggregate `2760.660`, control FAIL but much better than redstagger:
  `4920` chatter rows and `176264` address edges during clocks.
- `phase-redstagger`, `1.2 V`, full channels:
  remote aggregate `2761.472`, control FAIL with
  `56346` chatter rows and `3334501` address edges during clocks.

What this means:

- `phase-graycode` is now the strongest measured software-side content policy
  for the existing `rowpad1+addrsetup12` worker.
- It does not cost speed and it preserves exact row-clock structure.
- At `1.8 V`, it crosses the useful line from "improved but still failing" to
  "full-channel control PASS" on this analyzer setup.
- At `1.2 V`, it is still a stress failure, but the reduction versus
  `phase-redstagger` is large enough that it should become the default
  content-side discriminator if receiver-side validation is still blocked.

Immediate follow-up:

- Keep the conservative direct-Pi worker unchanged.
- If another fast-frontier Logic pass is needed, prefer `phase-graycode` over
  `phase-redstagger` or plain `phase`.
- The next high-value validation is connector/panel-side acceptance of
  `rowpad1+addrsetup12 + phase-graycode`, not another worker timing sweep.

## 2026-04-29 Background Research Synthesis, round 5

Date: `2026-04-29`

This round focuses on what current public Pi 5 HUB75 work implies for the next
stable `rp1-hub75` shape beyond the already-documented row-plane transport and
schedule split.

### 1. `panel_count` is too weak; the ABI wants explicit topology metadata

The public Pi 5 ecosystem has converged on topology-first configuration rather
than "one worker image per board". Adafruit's Pi 5 setup surface exposes lane
mapping, number of address lines, number of planes, and temporal-plane count as
configuration. The `bitslip6` Pi 5 implementation likewise treats board type,
port count, and chain count as first-class setup choices.

Implication:

- The current local ABI direction is right to carry geometry in-band, but
  `panel_count` alone is too lossy for a stable contract.
- The stable header should distinguish:
  independent parallel lanes, chained panels per lane, address-line count, and
  mapper / pinout identity.
- "Four panels" needs to mean either `4 x 1-lane`, `2 x 2-lane`, or
  `1 lane x 4 chained`, because those drive different packing and worker rules.

Concrete ABI sketch:

- keep `cols`, `rows`, `panel_count`,
- add `lane_count`,
- add `chain_length`,
- add `addr_line_count`,
- add `mapper_id` or equivalent lane/pixel map identifier.

Why this matters now:

- It lets the packer stay generic while keeping the worker free of filename
  encoded topology assumptions.
- It also cleanly separates "wider scan fanout" from "more pixels shifted per
  row", which becomes important if the branch ever grows beyond the single
  Adafruit-HAT wiring.

Sources:

- [Adafruit initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)
- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 2. Color fidelity policy should be explicit, not collapsed into `pwm_bits`

Public Pi 5 drivers are not just choosing panel geometry; they are also choosing
how image fidelity is traded for bandwidth and shimmer. Adafruit exposes both
plane count and temporal-plane count. The `bitslip6` path exposes BCM depth,
brightness policy, gamma, and dithering/tone-mapping choices as separate axes.

Implication:

- The current `pwm_bits` field is enough for today's branch prototypes, but it
  is not rich enough for a stable user-visible contract.
- The stable interface should separate physical scan format from image-fidelity
  policy, so future host-side transforms do not require a new stream format for
  every experiment.

Concrete ABI sketch:

- keep `pwm_bits` for the physical worker dwell table,
- add `temporal_planes` or `subframe_count`,
- add a small `dither_mode` / `fidelity_policy` enum,
- optionally add a `colorspace_flags` / `gamma_policy` field if host-side
  preconditioning becomes part of the supported path.

Why this is useful:

- It allows the packer to evolve toward better low-brightness behavior without
  turning every color-fidelity choice into a new worker binary family.
- It also keeps `RP1H_STREAM_RGB6_*` and `RP1H_STREAM_STATE32` focused on
  transport shape rather than on image-science policy.

Sources:

- [Adafruit initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)
- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 3. A tiny schedule token stream may scale better than more fixed knob fields

The public `protomatter.pio` for Pi 5 uses a compact command stream where one
bit distinguishes a delay token from a data-count token. That is a stronger
hint than the earlier "payload versus schedule" conclusion: a schedule may want
to be a miniature row program, not just a fixed struct with more booleans.

Implication:

- The stable path should keep the current fixed worker fast path for the known
  candidates, but the next extensibility hook should probably be a compact
  control-script format.
- That control script can stay tiny and branch-light while representing policy
  changes that would otherwise explode the worker filename matrix.

Concrete schedule-token idea:

- `SHIFT_RUN(count)`
- `DELAY(count)`
- `SET_CTRL(mask, value)` for row-boundary control families
- `LATCH`
- `SET_ADDR(value)`
- `DWELL(slot_id)`

Why this is grounded:

- It mirrors a proven public Pi 5 pattern rather than inventing a large custom
  bytecode VM.
- It gives the branch one escape hatch for panel quirks, alternate row tails,
  or future RGB6/state32 hybrids without freezing every choice into the ABI.

Recommendation:

- If this is explored, prototype it first as a selftest-side offline emitter and
  one experimental worker path, not as a mandatory replacement for the current
  fixed loop.

Sources:

- [Raw `protomatter.pio`](https://raw.githubusercontent.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter/main/src/protomatter.pio)
- [Adafruit Pi 5 PioMatter repo](https://github.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter)

### 4. Row-plane rings need slot ownership semantics, not only frame-level stats

The current mmap header exposes `frame_seq`, which is enough for "whole frame in
one resident buffer" experiments, but public DMA-heavy display designs almost
always end up in ping-pong or ring ownership problems before they hit raw
packing problems.

Implication:

- The stable row-plane publication path should reserve explicit metadata for
  slot ownership and producer/consumer progress.
- This is more important now that the branch already acknowledges that a full
  multi-panel packed frame can exceed the practical `64 KiB` SRAM window.

Concrete contract worth sketching:

- `slot_count`
- `slot_bytes`
- `producer_seq`
- `consumer_seq`
- `commit_seq`
- `overrun_count` or a sticky drop flag

Why this matters:

- It lets userspace publish one row-plane or one small batch at a time without
  requiring global frame residency.
- It also gives the worker a clean way to report underflow or stale-slot reuse
  instead of relying only on external logic captures.

Related local pressure:

- [`/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h`](/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h)
  already carries `words_per_row_plane` and `bytes_per_row_plane`; the missing
  piece is ownership semantics around those transport objects.

### 5. Keep PREEMPT_RT and CPU-isolation folklore out of the stable runtime story

The `bitslip6` implementation is useful as a contrast case, not as a target
architecture. It leans on host-side realtime scheduling, CPU isolation, and a
userspace bitbang loop to stabilize fast GPIO output. That is informative
because it shows where public Pi 5 GPIO folklore goes when the timing engine
stays on the host.

Implication:

- Those knobs are not part of the stable `rp1-hub75` runtime story unless the
  branch intentionally abandons the RP1-local worker model.
- Keep host governor / `isolcpus` / PREEMPT_RT advice in the benchmark and
  comparison bucket, not in the stable ABI or runtime design bucket.

Why this is useful:

- It keeps the branch from accidentally drifting toward "document the host
  tuning ritual" instead of solving publication and waveform quality at the
  actual RP1 worker boundary.
- It also sharpens the architectural contrast with PIOLib, whose mailbox
  latency is already documented as a poor fit for close-coupled scan control.

Sources:

- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)
- [PIOLib: A userspace library for PIO control](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)

## Updated Research-Backed Next Steps

### 1. Extend the UAPI sketch before adding more worker families

- Add a note or draft fields for topology:
  `lane_count`, `chain_length`, `addr_line_count`, `mapper_id`.
- Add room for fidelity policy:
  `temporal_planes` / `subframe_count`, plus a small policy enum.
- Add slot-level ring ownership metadata if the stable direction remains
  row-plane publication into shared SRAM.

### 2. Keep the current measurement priority

- Finish connector-side validation of the present three-candidate ladder.
- During the next CLK pad sweep, record duty-cycle shape explicitly, not just
  pass/fail rows.
- Treat analyzer-visible full-bundle phase stress as a discriminator, not as
  automatic proof that the worker schedule is still wrong.

### 3. If schedule generalization is explored, prototype it as tokens first

- Do not turn every new panel quirk into another worker filename family.
- Try one selftest-emitted control-token stream and one experimental worker
  reader before hardening more fixed header fields.

### 4. Preserve the negative conclusion on host-driven timing

- Do not reopen "stable runtime via Linux-host PIO or host bitbang" ideas.
- Keep the architecture centered on:
  host pack/publish -> shared SRAM transport objects -> RP1-local timing engine.

## 2026-04-29 Additional Receiver-Margin Context

Date: `2026-04-29`

This round adds primary-source context for the remaining direct-Pi speed
question: how to push the fast `splithead1` candidates harder without falling
off the connector or panel receiver margin.

### 1. RP1 pad controls make "more drive" a real SI trade, not a free speed win

Raspberry Pi's current GPIO documentation still exposes the same two pad knobs
that matter here:

- `SLEW`: `0 = slew rate limited`, `1 = slew rate not limited`
- `DRIVE`: `2/4/6/8/10/12/14/16 mA`

The same documentation also explicitly warns about simultaneous-switching
output limits and notes that capacitive load spikes can disturb neighboring
signals and the `3.3 V` rail. That matches the present bench picture well:
reduced-channel captures pass on the fast branches, while full-bundle captures
still show phase-sensitive stress that looks like loading/coupling more than a
row-ordering defect.

Implication:

- Do not assume the best fast branch will come from the strongest CLK or
  address drive.
- The likely optimum is now "minimum drive that still preserves receiver edge
  visibility", especially for CLK.
- Full-bundle misses on the fast workers are now consistent with an SSO / edge
  quality problem, not only with a worker schedule problem.

Source:

- [Raspberry Pi GPIO pads control](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio-pads-control)

### 2. Direct-Pi viability still depends on the panel input family and cable path

The long-running `rpi-rgb-led-matrix` guidance remains relevant here: if the
panel or adapter expects `74HC245`-class inputs rather than `74HCT245` or
`74AHCT245`, raw `3.3 V` signaling is structurally weaker and tends to fail
first as edge rate, cable length, or simultaneous switching increase.

That guidance also still prioritizes:

- shortest possible flat cable,
- proper level shifting where needed,
- slowdown only as a last-resort margin knob.

Implication:

- If the target direct-Pi path is expected to work without a level shifter, the
  receiver front-end matters as much as the worker waveform.
- If the panel-side input path is `HC`-family or otherwise marginal at `3.3 V`,
  more worker tuning will not turn that into a robust direct-connect product
  path.
- Connector-side validation should explicitly record cable length, adapter
  board, and receiver logic family before interpreting remaining fast-branch
  failures as software failures.

Source:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)

### 3. The next software-adjacent work should be a pad-strength descent, not another schedule family

The current evidence says:

- the no-`clknop` `splithead1` family already holds exact row clocks,
- `clkfast` and `clk12fast` improved high-threshold full-channel CLK behavior
  without changing the worker schedule,
- the remaining misses are concentrated in full-bundle SI stress.

That makes the best next tuning shape a descent sweep, not a more aggressive
drive sweep:

1. Hold the proven fast worker schedule fixed.
2. Keep address pins on the slower, already-clean side.
3. Sweep CLK down from the strongest fast-edge setting toward the weakest
   fast-edge setting that still passes receiver-side checks.
4. Only after that, consider lowering RGB drive or adding physical damping.

Practical promotion order:

- `clk12fast` -> `clk8fast` -> `clkfast` -> `clk4fast`
- Prefer the lowest-drive fast-edge point that still survives connector-side or
  panel-side validation.

Why this is the right direction:

- It directly follows the RP1 SSO warning instead of fighting it.
- It preserves the already-proven row-loop and copy-boundary schedule.
- It optimizes for "works directly on the Pi" rather than for the prettiest
  unloaded Saleae waveform.

### 4. The most likely physical win is modest source damping on CLK before more code work

Current public logic guidance remains consistent on source termination:
moderate source-series resistance is commonly used to absorb reflections, limit
effective slew, and reduce ringing when CMOS outputs drive transmission-line or
cable-like loads.

For this branch, that means:

- If the fast branch is clean at the worker and marginal at the receiver, try a
  small source resistor on `CLK` before reopening worker timing.
- `22-33 ohm` on `CLK` is the first practical hardware experiment.
- If `CLK` improves but latch/address still chatter, consider the same on
  `LAT`, then the row-address bundle.

Test rule:

- Place any series resistor at the source end, not the panel end.
- Change one family at a time: `CLK` first, then `LAT/OE`, then address.
- Keep the current preferred software ladder unchanged while evaluating the
  resistor changes.

Sources:

- [TI logic forum: series termination example using 33 ohm](https://e2e.ti.com/support/logic-group/logic/f/logic-forum/787666/sn74lvc2t45-series-termination-and-pull-up-resistors)
- [TI data-converter forum: source termination absorbs reflections and limits slew](https://e2e.ti.com/support/data-converters-group/data-converters/f/data-converters-forum/1287212/ads131m08-the-source-termination-resistor-placed-at-the-clock-buffer)

## Updated Direct-Pi Action Ladder

### 1. Finish the fast-path promotion with receiver-first criteria

- Keep the software candidate ladder unchanged:
  `allslow/clknop` -> `clkfast/directctrl` -> `rowpad1+addrsetup12`.
- Judge promotion by connector-side or real-panel behavior first, and Saleae
  full-bundle stress second.
- If the receiver accepts `clkfast`, treat that as the preferred direct-Pi fast
  class even if the harshest seven-channel `phase` capture still looks ugly.

### 2. Run a CLK-drive descent before inventing new worker variants

- Hold the proven `splithead1` fast schedule fixed.
- Re-run fast candidates in this order:
  `clk12fast`, `clk8fast`, `clkfast`, `clk4fast`.
- Promote the lowest-drive fast-edge setting that preserves real receiver
  margin.

### 3. If direct Pi is still marginal, do physical SI work before more timing work

- Shorten the cable first.
- Confirm the receiver input family (`HC` vs `HCT/AHCT` or adapter-buffered).
- Try source damping on `CLK`, then `LAT/OE`, then address if needed.
- Only return to worker-schedule changes if a real receiver capture shows a
  deterministic logic-ordering failure rather than generic bundle stress.

## 2026-04-29 Next active hypothesis: Gray-coded phase ordering

Hypothesis:

The remaining full-bundle `phase` failures are dominated by RGB transition
density, not by a row-ordering bug. A Gray-coded walk through the upper/lower
phase bits should keep the same fully dynamic six-lane stress while reducing
simultaneous bit flips enough to beat the current `phase-redstagger`
content-side probe.

Why this is worth trying now:

- `addrprime` and `addrprime-rgbsetup1` already showed that extra row-start
  scheduling work is no longer the efficient path.
- `phase-redstagger` improved the known upper/lower red victim case without
  touching worker speed, which is direct evidence that transition ordering
  matters.
- `phase-graycode` changes only the seed ordering, so any Logic change should
  be attributable to content-side transition density rather than worker drift.

Early offline result:

- `rp1_hub75_seed_state32` already supports
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- Offline transition counting now has a regression check in
  `rp1_hub75_tool_selftest.py` that locks in the expected ordering:
  `phase` has the highest average bit-flip density, `phase-redstagger` is
  lower, and `phase-graycode` is lower again.
- A dedicated measurement profile now exists:
  `content-shaping-signal`.

Bench run shape:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- First run:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-content-graycode-18v --profile content-shaping-signal --threshold 1.8 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`
- Follow-up run:
  repeat the same command at `--threshold 1.2`.
- Comparator:
  rerun the same profile with
  `--remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-redstagger`.

Decision rule:

- If `phase-graycode` beats `phase-redstagger` on full-channel chatter without
  disturbing exact `64/64/64` clocks or aggregate rate, promote it as the next
  content-side discriminator for connector/panel validation.
- If it does not materially improve on `phase-redstagger`, stop iterating on
  synthetic content patterns and return to connector-side or real-panel
  validation.

## 2026-04-29 Follow-on hypothesis: Graycode redguard

Hypothesis:

`phase-graycode` lowers aggregate transition density, but it still leaves a
meaningful share of same-color simultaneous toggles on the upper/lower red
pair. Since the masked captures already showed green-pair stress is much less
interesting than red-pair stress on this wiring, the next synthetic content
probe should keep Gray-code density while moving the busiest pair events off
red.

Tooling change:

- `rp1_hub75_seed_state32` now accepts
  `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-redguard`.
- This keeps independent upper/lower Gray coding, but swaps Gray bits `0` and
  `1` when assigning red vs green in both halves. Red gets the quieter Gray bit
  while blue remains unchanged.

Early offline result:

- `phase`: average `3.47` RGB bit flips per pixel step, pair events
  `R 2016`, `G 496`, `B 120`.
- `phase-redstagger`: average `2.97`, pair events
  `R 1008`, `G 496`, `B 120`.
- `phase-graycode`: average `2.02`, pair events
  `R 512`, `G 159`, `B 120`.
- `phase-graycode-redguard`: average `2.02`, pair events
  `R 159`, `G 512`, `B 120`.

Why this is worth a bench pass:

- It preserves the fast worker unchanged.
- It preserves the low average flip rate already achieved by `phase-graycode`.
- It directly targets the known sensitive aggressor pair instead of only
  reducing transitions in aggregate.

Bench run shape:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- First run:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-content-graycode-redguard-18v --profile content-shaping-signal --threshold 1.8 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-redguard`
- Comparator runs:
  rerun the same profile with `phase-graycode` and `phase-redstagger`.
- `1.2 V` follow-up:
  only if the `1.8 V` comparison stays exact on row clocks.

Decision rule:

- If `phase-graycode-redguard` materially lowers full-channel chatter versus
  `phase-graycode` without disturbing exact `64/64/64` clocks or aggregate
  rate, promote it as the best software-side content-shaped stress probe.
- If it does not beat `phase-graycode`, stop iterating on synthetic phase
  remaps and return to connector-side or real-panel validation.

## 2026-04-29 New active hypothesis: Graycode pairguard

Hypothesis:

`phase-graycode-redguard` only protects the red pair. The next synthetic
content discriminator should keep Gray coding on the upper half, then parity
shift and remap the lower-half Gray stream so the six-lane walk no longer
produces any same-color upper/lower pair flips at all.

Why this is grounded:

- The fast worker already looks timing-correct on reduced captures; the
  unresolved failures are full-bundle aggressor-content stress.
- Offline transition metrics now show:
  `phase-graycode` average flips `2.015` with pair events
  `R 512 / G 159 / B 120`;
  `phase-graycode-redguard` average flips `2.015` with pair events
  `R 159 / G 512 / B 120`;
  `phase-graycode-pairguard` average flips `2.000` with pair events
  `R 0 / G 0 / B 0`.
- This changes only seed ordering, so any Logic difference would still be
  attributable to content-side transition shaping rather than worker drift.

Implementation shape:

- `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-pairguard`
- upper half keeps the normal Gray-coded `R1/G1/B1` assignment
- lower half adds a `+4` phase shift on odd rows, then maps Gray bits to
  `G2/B2/R2` instead of `R2/G2/B2`

Bench run shape:

- Candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- First run:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py tools/testing/selftests/drivers/rp1-pio/.artifacts/hub75-content-pairguard-18v --profile content-shaping-signal --threshold 1.8 --sample-rate 250000000 --channels 0,1,2,3,4,5,6 --capture-seconds 0.005 --run-seconds 5.0 --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-pairguard`
- Comparator runs:
  rerun the same profile with `phase-graycode` and
  `phase-graycode-redguard`

Decision rule:

- If `phase-graycode-pairguard` materially lowers full-channel chatter while
  keeping exact `64/64/64` clocks and the same aggregate rate class, promote
  it as the best software-side stress discriminator before doing more physical
  SI work.
- If it does not beat `phase-graycode-redguard`, stop iterating on synthetic
  remaps and return to connector-side or panel-side validation.

## 2026-04-30 Background Research Synthesis, round 7

Date: `2026-04-30`

This round focuses on what current public RP1, Pi 5, and mature HUB75 sources
change about the next local branch decisions. The useful result is not "more
timing folklore"; it is a sharper boundary between software work that still has
real leverage and software work that should now yield to transport or physical
validation.

### 1. RP1 documentation keeps rejecting host-timed GPIO as the stable runtime

The official RP1 peripherals documentation still describes the same hard
constraint the branch has been working around since the start:

- host-to-RP1 GPIO control crosses PCIe,
- RP1 RIO exists as the right low-level GPIO primitive,
- but timely host-driven bit sequences remain latency-sensitive by design.

The important current details are stronger than a generic "PCIe is slower"
warning:

- RP1 documents typical host/RP1 link latency at about `1 us`,
- PCIe reads cost at least a request plus response,
- the recommended fast path is pipelined posted writes with architecture-safe
  ordering rather than read/modify/write loops,
- and RP1 explicitly provides atomic SET/CLEAR/XOR aliases to avoid paying the
  extra round trip.

Implication for this branch:

- The local architecture is pointed in the right direction already:
  userspace/kernel packer -> reserved SRAM publication -> RP1-local worker ->
  private GPIO engine.
- Do not reopen "can Linux just drive the waveform directly?" as a serious
  stable-runtime option.
- If the future worker needs host-side control updates beyond frame payloads,
  shape them as infrequent posted control words or queue descriptors, not as
  synchronous host pin choreography.

Why this matters to current tuning:

- It reinforces that the remaining work belongs in publication shape, worker
  locality, and physical output quality.
- It also argues that any future control/status ABI should be designed so the
  hot path only needs writes, and preferably SET/CLEAR style writes, from the
  host side.

Sources:

- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [RP1 misc driver thread applied to `drivers/next` on May 30, 2025](https://lkml.org/lkml/2025/5/30/1323)

### 2. Public Pi 5 PIO stacks argue for keeping transport ABI and timing engine separate

Adafruit's current Pi 5 HUB75 stack is now a useful public datapoint because it
does not try to preserve the legacy "Pi GPIO timing library" model. Their Pi 5
route is a distinct PIO-based engine exposed through `PioMatter`, and the
published initialization model separates:

- framebuffer colorspace,
- panel geometry,
- address-line count,
- lane mapping,
- plane count,
- and temporal dither count.

That is instructive even though this branch is not adopting their runtime:

- the transport/presentation ABI should avoid baking one timing engine's
  private scheduling assumptions into the frame format,
- plane depth and topology metadata are first-class configuration, not
  afterthoughts,
- and temporal-plane policy is a real throughput/quality knob in public Pi 5
  practice now.

Implication for `rp1-hub75`:

- The current split between packed payload description and RP1-side timing
  ownership is good and should stay.
- `panel_count`, `lane_count`, `chain_length`, `addr_line_count`,
  `words_per_row_plane`, and aligned row-plane stride metadata are the right
  kind of stable fields.
- If the ABI grows again, the most grounded future addition is not a new raw
  pixel format first; it is metadata that leaves room for timing-policy choices
  such as reduced plane count, temporal dither, or alternate lane maps without
  changing publication semantics.

In other words:

- keep the worker contract geometry-aware and timing-engine-agnostic,
- do not collapse it back into a "just hand me RGB888 and I will guess the
  scan engine" interface.

Sources:

- [Adafruit Pi 5 PioMatter repo](https://github.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter)
- [Adafruit Triple Matrix Bonnet initialization guide, published July 15, 2025 and last edited September 4, 2025](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)

### 3. Public fast Pi 5 GPIO repos are evidence against a scheduler-tuned stable design, not for it

The most aggressive public Pi 5 GPIO-only HUB75 repo currently visible is
`bitslip6/rpi-gpu-hub75-matrix`. It is useful evidence, but mostly in the
negative architectural sense.

What it shows:

- Pi 5 can benchmark very fast raw GPIO-driven HUB75 output,
- the design still needs a dedicated real-time-ish render thread,
- it explicitly recommends isolated CPUs, `nohz_full`, performance governor,
  and PREEMPT_RT tuning,
- and it keeps double-buffered frame staging separate from the GPIO pulse loop.

Implication:

- yes, the hardware can be pushed,
- but a stable Linux-side runtime that depends on boot-arg CPU isolation,
  scheduler priority rituals, and RT-kernel assumptions is not the shape to
  optimize this branch toward.

What is still worth borrowing conceptually:

- split content generation from scan-out,
- keep display-side ownership over swap timing,
- and keep at least double-buffer semantics at the publication boundary.

That matches the local queued `rp1-hub75` direction well. The lesson is not to
copy the runtime. The lesson is that even public success cases still end up
building a dedicated scan engine and a separate producer queue.

Sources:

- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 4. The remaining failures look even more like simultaneous-switching and level-translation problems

The public signal-integrity guidance lines up with what the Saleae work on this
branch has been showing:

- Raspberry Pi's GPIO documentation warns that drive strength is not a current
  limit and explicitly calls out Simultaneous Switching Output limits,
- the same documentation warns about large current spikes and cross-pin
  interference when many GPIOs switch into capacitive loads,
- and the mature `hzeller/rpi-rgb-led-matrix` guidance still points first to
  short cables, proper HCT/AHCT level shifting, and only then to slower GPIO
  timing as a fallback.

This matches the local pattern unusually well:

- reduced-channel captures clean up,
- full-bundle low-threshold stress is what still misbehaves,
- content shaping changes the failure rate without changing worker order,
- and the fastest remaining misses increasingly look like bundle-level loading
  and observation sensitivity rather than one missed instruction boundary.

Implication for next bench priorities:

- receiver-side and connector-side validation deserve priority over more plain
  instruction shuffles,
- active level translation and cable/return-path quality are now first-class
  experiment variables,
- and pad-drive/slew descent is a better software follow-up than more
  aggressive timing.

Practical next-step framing:

- if a fast branch works through a proper Active3 or AHCT-buffered path, treat
  that as stronger evidence than seven-channel direct-header Saleae stress.
- if it still fails through a good level-shift path, then reopen worker-side
  aggressor reduction; otherwise move the effort toward the interconnect.

Sources:

- [Raspberry Pi GPIO pads control docs](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio-pads-control)
- [hzeller HUB75 library README](https://github.com/hzeller/rpi-rgb-led-matrix)

### 5. The local `misc` transport helper is upstream-shaped enough to keep refining

The current upstream RP1 work is still converging around a minimal RP1 `misc`
driver plus overlay-based peripheral discovery, not around a giant special-case
display stack. That is useful context for this branch because it suggests the
current `rp1-hub75` direction is not fighting the grain if it stays modest:

- a transport/presentation helper in `drivers/misc`,
- explicit UAPI layout,
- no claim that Linux owns the scan loop,
- no attempt to masquerade as a generic DRM/KMS path prematurely.

Implication:

- keep the scope disciplined,
- keep the ABI explicit and inspectable,
- and treat "frame packing plus queue publication for an RP1-local worker" as
  a defensible prototype shape rather than a temporary hack that must become a
  monolithic GPIO runtime.

## Net recommendation after this research round

Promote these as the grounded branch priorities now:

- Keep the current packer/queue/worker split. Public RP1 and Pi 5 material
  keeps validating that separation.
- Do not spend another round on generic host-side timing or Linux scheduler
  tricks.
- Treat future ABI growth as geometry/topology/timing-policy metadata growth,
  not as a return to opaque full-frame snapshots.
- Push the next validation round toward connector-side or panel-side checks
  with known-good level translation and short interconnects.
- If software tuning continues, bias toward lower simultaneous-switching stress
  and gentler pad-drive envelopes rather than more instruction rescheduling.

## 2026-04-30 Background Research Synthesis, round 7

### 1. The queued mmap ABI is already converging on the kernel's documented SPSC ring model

The strongest upstream-shaped documentation match for the new queue ABI is the
kernel circular-buffer guidance:

- https://docs.kernel.org/6.15/core-api/circular-buffers.html
- https://docs.kernel.org/6.1/core-api/wrappers/memory-barriers.html

Why this matters for the branch:

- The current `producer_head` / `consumer_tail` publication model in
  `rp1-hub75` is already the same acquire/release pattern the kernel docs use
  for lockless single-producer/single-consumer rings.
- That means the present double-buffer contract is not a dead-end prototype; it
  is a restricted instance of a well-documented kernel pattern.
- If the queue grows beyond two slots, the next step should be a power-of-2
  ring with ordinary `CIRC_SPACE*()` / `CIRC_CNT*()` reasoning, not a custom
  one-off queue design.

Implication:

- Keep the current header fields.
- Keep the SPSC ownership story explicit.
- When widening the queue, follow the kernel circular-buffer model directly.

### 2. RP1 documentation keeps validating the "host packs, RP1 worker drives" split

The RP1 peripherals documentation remains the best primary source for the basic
transport decision:

- https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf

The important parts for this branch are:

- host-visible RIO accesses cross PCIe and incur about `1 us` of unavoidable
  latency for timely read/write sequencing,
- posted writes can pipeline, but ordering still matters,
- pad control is intentionally small and simple: drive strength plus slew
  control, not some rich hardware timing engine.

That lines up with the current branch direction almost perfectly:

- Linux should publish packed work.
- The time-critical row engine should run on RP1-local execution context.
- The remaining software frontier is worker timing policy, not host GPIO
  cleverness.

Implication:

- Do not re-open any architecture that depends on the host CPU sequencing
  row-boundary GPIO events directly in production.

### 3. Other successful HUB75 stacks all expose explicit control-plane timing knobs

The most useful public comparisons were:

- `rpi-rgb-led-matrix`:
  https://github.com/hzeller/rpi-rgb-led-matrix
- Adafruit bonnet guide:
  https://learn.adafruit.com/adafruit-rgb-matrix-bonnet-for-raspberry-pi/driving-matrices
- ESPHome HUB75 docs:
  https://esphome.io/components/display/hub75

Repeated pattern across them:

- panel type / init differences are real,
- row addressing styles vary,
- some fast hosts still need explicit slowdown or extra blanking,
- `latch_blanking` and `clock_phase` are exposed as first-class runtime knobs
  in at least one modern stack instead of being baked into a single program.

The lesson for this branch is that the durable ABI is probably:

- stable packed pixel transport,
- plus a small worker timing descriptor set,
- not a growing zoo of monolithic candidate binaries.

Grounded worker knobs to preserve room for:

- blanking width around `LAT`,
- address-to-first-clock guard time,
- clock phase / edge convention,
- row-address style or multiplex style,
- panel-init or control preamble hooks.

### 4. FM6126A-style panels are a concrete argument for a future control preamble path

Useful public references:

- official Pico examples:
  https://github.com/raspberrypi/pico-examples
- FM6126A patch against `pio_hub75`:
  https://gist.github.com/usedbytes/c1678ec72dd0c11e7666a999773699d9
- `rpi-rgb-led-matrix` panel-type support:
  https://github.com/hzeller/rpi-rgb-led-matrix

The FM6126A patch is particularly useful because it shows a real panel bring-up
transaction that is not normal frame streaming: hold `LAT` high for the last
few shifted cycles to program driver registers before normal display traffic.

Implication for this branch:

- the current direct-address panel path does not need this immediately,
- but the UAPI should avoid assuming that every meaningful output transaction is
  a packed frame plane,
- and future growth will be cleaner if there is a distinct path for small
  panel-control ops or a worker-side init script.

### 5. The electrical evidence keeps pointing toward cleaner blanking, not stronger clock drive

Relevant primary docs:

- Raspberry Pi GPIO electrical guidance:
  https://www.raspberrypi.com/documentation/hardware/raspberrypi/bcm2835.pdf
- RP1 peripherals:
  https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf

The useful overlap with the local captures is:

- Raspberry Pi warns about simultaneous-switching output stress and interference
  when many pins move hard at once.
- RP1 only gives modest drive/slew choices.
- The branch's own measurements already show that faster/stronger `CLK` drive
  does not recover believable row-boundary margin, while slower/softer control
  settings often look cleaner.

Implication:

- The highest-value next software experiments are the ones that widen the fully
  blanked control window and increase believable address guard time.
- Additional "make clock stronger" sweeps should now be considered
  low-probability.

### 6. External address latching is the clean fallback if direct-wire proof stalls

The clearest public articulation of this fallback was:

- `hub75-framebuffer` latched mode:
  https://docs.rs/hub75-framebuffer/latest/hub75_framebuffer/latched/index.html
- SmartMatrix hardware notes:
  https://github.com/pixelmatix/SmartMatrix

That design latches row address externally and gates `CLK` while the latch is
open. The timing sequence it documents is almost exactly the sequence the local
bench wants to prove in software:

- shift pixels,
- blank,
- update row address with `LAT` asserted while `CLK` is blocked,
- unblank and continue.

Implication:

- Continue pushing the pure direct-RIO route first.
- But if the branch cannot get meaningfully above the current single-digit
  `addr_to_first_clk` margin without giving away too much refresh, interpret
  that as an architecture signal rather than a mere tuning failure.
- In that case, external address latching plus clock gating is the primary
  fallback architecture, and the existing RGB-only transport formats still
  remain useful.

## Net recommendation after this research round

- Keep evolving `rp1-hub75` as a transport-and-publication helper, not a Linux
  scan-loop owner.
- Treat the current queue ABI as the seed of a documented SPSC ring, not a
  temporary special case.
- Preserve UAPI space for future worker timing descriptors and small control
  preambles.
- Spend the next bench time on blank-window / address-guard experiments and on
  receiver-side validation, not on more raw clock-drive escalation.
- If direct-wire control margin remains stuck around `4 ns`, be ready to pivot
  to external address latching rather than endlessly reshuffling row-tail code.
