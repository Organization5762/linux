# HUB75 Direct-RIO Tuning Snapshot

This file is the active entrypoint for continued HUB75 tuning work.

The detailed chronological experiment log currently lives at:

- [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260430/rp1-hub75-tuning.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260430/rp1-hub75-tuning.md)

## Current Best Candidates

- Preferred direct-Pi candidate:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- High-speed candidate needing receiver-side validation:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- Speed-frontier candidate needing heavy receiver-side validation:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- High-speed pre-expanded candidate, pending panel-side validation:
  `state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1`

Why these matter:

- They keep exact `64/64/64` clocks between LAT pulses.
- The conservative `splithead1` branch already proves one paced first `copy11`
  burst is enough; the old fully slowed refill is no longer the useful default.
- The `clkfast-directctrl` branch is the current best gray-clean fast path at
  about `2574` aggregate FPS.
- The `rowpad1+addrsetup12` branch is the best balanced speed frontier at about
  `2761.5` aggregate FPS, but still looks like connector / bundle-level SI
  stress under the harshest full-channel captures.
- A fresh `2026-04-29` full-channel `phase-graycode` threshold sweep sharpens
  that result: at `1.8 V` the `2574` and `2761` workers both pass, but at
  `1.2 V` the faster `rowpad1+addrsetup12` worker is materially cleaner than
  the slower `clkfast-directctrl` worker (`1304` chatter rows / `59506`
  in-row address edges versus `5767` / `188276`).
- The queued `addrprime` and `addrprime+rgbsetup1` row-boundary variants are
  now measured negatives on that same gate. They do not beat the plain
  `rowpad1+addrsetup12` worker once full-channel low-threshold Saleae stress is
  used as the discriminator.
- A fresh `2026-04-29` full-channel `phase-graycode-pairguard` closure also
  stays exact at `1.8 V` on the `2761` worker, but regresses to `6156` chatter
  rows / `111631` in-row address edges at `1.2 V`; it is materially worse than
  plain `phase-graycode`, so the synthetic content branch is now closed there
  too.
- The pre-expanded copyframe path is much faster at about `4209` aggregate FPS,
  but still belongs in the "receiver-margin candidate" bucket rather than the
  safe default bucket.

## What Is Actually Limiting Speed Now

- The conservative direct-Pi path is no longer obviously software-limited; the
  main copy-boundary publication burst has already been tamed.
- The remaining fast-path failures split into two buckets:
  `phase 3.3 V` full-channel bad-clock rows that track CLK edge visibility and
  probe loading, and `phase 1.8 V` full-channel address chatter that looks more
  like bundle-level SI stress than a deterministic row-ordering bug.
- Within that low-threshold bundle-stress bucket, content shape currently moves
  the result more than the extra first-word worker shims. The strongest
  measured software/content pairing on this bench is still the plain
  `rowpad1+addrsetup12` frontier seeded with `phase-graycode`; the queued
  `phase-graycode-pairguard` branch closed as a negative at `1.2 V`.
- The shared worker already has the important software knobs:
  copy-boundary pacing, explicit LAT/OE control, per-address pad control,
  address-setup padding, and row-loop alignment.

In other words: software has already found a clean `2525` class, a gray-clean
`2574` class, and a fast `2761` class. The remaining uncertainty is mostly at
the receiver / connector margin layer.

## Immediate Recommendation

Do not reopen generic micro-scheduling work on the already-measured branches.
If another bench pass runs next, keep the promotion order:

- conservative baseline:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- gray-clean fast branch:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- speed frontier:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`

If both fast branches fail at the real receiver, stop spending time on row-loop
shuffles and move to physical SI work instead.

## 2026-04-29 Bench Pass: Phase-Graycode Threshold Sweep Closed

Fresh full-channel Saleae captures at `250 MS/s`, channels `0..6`, using
`RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`:

| candidate | threshold | remote aggregate FPS | control result | key outcome |
| --- | --- | ---: | --- | --- |
| `splithead1 clkfast directctrl` | `1.8 V` | `2573.550` | PASS | exact `64/64/64`; `0` chatter rows |
| `splithead1 clkfast directctrl` | `1.2 V` | `2574.351` | FAIL | `5767` chatter rows; `188276` in-row address edges |
| `splithead1 clkfast directctrl rowpad1 addrsetup12` | `1.8 V` | `2761.547` | PASS | exact `64/64/64`; `0` chatter rows |
| `splithead1 clkfast directctrl rowpad1 addrsetup12` | `1.2 V` | `2760.747` | FAIL | `1304` chatter rows; `59506` in-row address edges |
| `splithead1 clkfast directctrl rowpad1 addrprime addrsetup12` | `1.2 V` | `2550.353` | FAIL | regresses badly: `8566` chatter rows; `2252` first-CLK address sequence faults |
| `splithead1 clkfast directctrl rowpad1 addrprime rgbsetup1 addrsetup12` | `1.2 V` | `2744.746` | FAIL | still worse than plain rowpad1: `4128` chatter rows; min addr setup falls to `4 ns` |

Interpretation:

- The content-shaped comparison is now closed on this bench.
- With the same `phase-graycode` seed, the faster `2761` rowpad1 worker has
  better low-threshold margin than the slower `2574` worker.
- The extra row-boundary shaping variants do not help enough to justify their
  added complexity; the plain `rowpad1+addrsetup12` worker remains the best
  software-side speed frontier.

## 2026-04-29 Bench Pass: Phase-Graycode Pairguard Closed

Fresh full-channel Saleae captures at `250 MS/s`, channels `0..6`, using
`RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode-pairguard` on:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`

Results:

| threshold | remote aggregate FPS | control result | key outcome |
| --- | ---: | --- | --- |
| `1.8 V` | `2761.560` | PASS | exact `64/64/64`; `0` chatter rows; min addr setup `64 ns` |
| `1.2 V` | `2760.650` | FAIL | `6156` chatter rows; `111631` in-row address edges |

Interpretation:

- This closes the last queued synthetic content remap on the current fast
  frontier.
- `phase-graycode-pairguard` preserves the clean `1.8 V` result, but it is
  clearly worse than plain `phase-graycode` where the low-threshold margin
  matters (`6156` chatter rows / `111631` edges versus `1304` / `59506`).
- Do not promote `pairguard` and do not spend more time on synthetic
  content-shaping variants unless a real receiver points to a specific
  color-pair failure that the current graycode seed still misses.

## 2026-04-30 Receiver-First Next Step

The old `addrprime` branch is no longer the next thing to measure. That
question is already closed enough to demote it:

- plain `addrprime` and `addrprime+rgbsetup1` can reduce some reduced-channel
  chatter signatures,
- neither variant materially beat the plain
  `rowpad1+addrsetup12+clkfast-directctrl` branch on the full-channel
  low-threshold gate,
- neither variant earned promotion as the likely direct-Pi fast default.

That leaves one practical software question and one practical hardware
question.

### Software question that still matters

Does the already-proven fast trio rank the same way at the real receiver as it
does under the current Saleae stress captures?

The trio is:

- conservative direct-Pi baseline:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- high-speed direct-Pi branch:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`
- speed-frontier branch:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`

### Hardware question that still matters

If the fast branches fail at the connector or the panel, is the failure mainly:

- CLK edge visibility / return-path margin, or
- full-bundle address victim chatter near the row boundary?

That distinction decides whether more software is justified at all.

## 2026-04-29 New Software Hypothesis: row-end hold on the fast frontier

The explored row-boundary work so far mostly changed one of two things:

- setup before the first CLK of the row (`addrsetup*`, `addrprime*`), or
- row-loop alignment / in-row speed class (`rowpad*`, `clk*fast`).

One small timing window remains largely untested in the shared worker: the hold
between the last row CLK-low transition and the LAT/OE tail.

Hypothesis:

- If some of the remaining low-threshold address chatter is a victim effect at
  the row end rather than only at the row start, then keeping the fast
  `rowpad1+addrsetup12+clkfast-directctrl` body but adding a tiny post-shift
  hold before LAT may improve full-channel low-threshold captures without
  reopening the slower first-CLK setup family.

Local exploration added a shared `ROW_END_HOLD_NOPS` knob plus two candidates:

- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1`
- `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1`

Why this is grounded:

- it leaves the already-proven fast row body intact,
- it does not strengthen address pads,
- it does not move the first-CLK setup point again,
- it tests the complementary row-end window that the earlier `addrprime`
  family did not cover.

Expected discriminator:

- If `rowhold1` or `rowhold2` reduces `1.2 V` full-channel chatter on
  `phase-graycode` without dropping out of the current fast class, that would
  justify one more narrow software pass.
- If both are neutral or worse, the software-side row-boundary hypothesis is
  weaker still and the branch should move even more decisively toward receiver
  and connector SI work.

Suggested first bench commands once payload binaries are available:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold1-lat2-regcount-dwell1 \
  OUTDIR \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6 \
  --threshold 1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_candidate.py \
  state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-rowhold2-lat2-regcount-dwell1 \
  OUTDIR \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6 \
  --threshold 1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Local note:

- The source wiring for these candidates is in place, but this workspace does
  not currently have `arm-none-eabi-*` or `ld.lld` plus `llvm-objcopy`, so the
  new `.bin` payloads could not be emitted here in this run.

## Next Bench Matrix

Prefer a short receiver-first sweep over more candidate generation.

### Pass 1: normal direct-Pi acceptance

- Run the three promotion candidates above with the usual gray content.
- If the real receiver accepts the `2574` branch, it becomes the preferred fast
  candidate.
- If it also accepts the `2761` branch, promote that as the speed frontier and
  treat the harshest Saleae full-channel failures as bench-stress artifacts
  unless the panel shows real corruption.

### Pass 2: harsh content discriminator only if needed

- If the `2761` branch is borderline rather than obviously broken, rerun only
  that branch with `RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode`.
- Use that as a receiver-margin discriminator, not as a new default content
  policy.
- Do not reopen `phase-graycode-redguard` or `phase-graycode-pairguard`; both
  closures failed to earn promotion over plain `phase-graycode`.

### Pass 3: physical SI branch if both fast paths fail

- Stop creating new row-loop or boundary workers.
- Re-measure the current `2574` and `2761` branches at the panel connector with
  the smallest channel set that still answers the question:
  `CLK/LAT/OE`, then `CLK/LAT/OE/B`, then full `0..6` only if needed.
- Focus on cable, connector, probe ground, and return-path changes before any
  new instruction scheduling.

## Useful Suite Entry Point

A dedicated promotion-order suite profile now exists:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile direct-pi-promotion \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6
```

For the content-shaped discriminator on only the speed frontier:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1 \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

## Receiver/SI Matrix Helper

The missing bench helper is now filled in: there is a dedicated matrix runner
for the receiver-first SI pass described above.

Default behavior:

- sweeps the two fast candidates that still matter (`2574` and `2761` class),
- sweeps the practical Saleae thresholds (`1.8 V`, `1.2 V`),
- sweeps the channel sets that answer the current hardware question in the
  right order: `CLK/LAT/OE`, `CLK/LAT/OE/B`, then full `0..6`,
- writes one TSV plus one JSON summary instead of making the operator compare
  many separate directories by hand.

Command:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --sample-rate 250000000 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Promotion-useful variant that also includes the conservative baseline:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --sample-rate 250000000
```

Interpretation rule:

- if reduced-channel passes stay clean but the full bundle breaks, treat that
  as physical SI evidence first,
- if the `2574` branch survives the receiver-side matrix and the `2761` branch
  does not, promote `2574` as the fast direct-Pi branch,
- if both survive receiver-side validation, promote `2761` as the speed
  frontier and stop treating the harshest Saleae full-bundle stress as a
  software blocker,
- if both fail only in the full bundle, move directly to cable / connector /
  source-damping work instead of inventing another row-boundary worker.

## Promotion Rule From Here

- Promote `2525` only as the safe baseline, not as the speed target.
- Promote `2574` if the real receiver is clean with ordinary content.
- Promote `2761` only if the receiver stays clean enough that remaining Saleae
  failures still look like probe/bundle stress instead of visible panel
  breakage.
- Keep `4209` in the experimental bucket until a real receiver proves that the
  much smaller software margin is acceptable.

## 2026-04-29 Background Research Synthesis, round 6

Date: `2026-04-29`

This round focuses on what current RP1 documentation, kernel documentation, and
public Pi 5 HUB75 projects still imply for the branch after the recent topology
and transport work already landed locally.

### 1. The next stable row-plane queue should be a power-of-2 SPSC ring

The local UAPI already moved in the right direction: the mmap header now
describes dense row-plane size plus a `256`-byte aligned publication stride via
`words_per_row_plane_aligned` and `bytes_per_row_plane_aligned`, and the config
already exposes `lane_count`, `chain_length`, and `addr_line_count`.

The missing piece is not more geometry. It is ownership semantics.

Linux's circular-buffer guidance is very close to this workload:

- one producer: Linux/userspace packer,
- one consumer: RP1 core1 worker,
- fixed-size row-plane slots,
- no reason to require a contended global lock.

Implication:

- Prefer a power-of-2 slot ring with `head` / `tail` ownership and release /
  acquire ordering over a looser "frame sequence plus flags" contract.
- Reserve one slot empty, exactly like the kernel circular-buffer guidance, so
  full vs empty stays trivial.
- Keep the stable unit as one transport-aligned row-plane slot rather than a
  variable-sized frame fragment.

Concrete header fields worth sketching next:

- `slot_count`
- `slot_stride_bytes`
- `producer_head`
- `consumer_tail`
- `overrun_count` or sticky `drop_count`

Why this is stronger than the earlier generic ring idea:

- It matches documented kernel SPSC guidance instead of inventing a custom
  publish protocol.
- It maps directly onto the current branch's "plane-sized blocks or a ring"
  direction without forcing dma-buf or a multi-process synchronization story.

Sources:

- [Linux circular buffer documentation](https://docs.kernel.org/6.15/core-api/circular-buffers.html)
- [Current local UAPI header](/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h)

### 2. The existing `256`-byte transport alignment is not arbitrary

RP1's published interconnect details matter here. The peripherals document says
the AXI crossbar is `128` bits wide and supports up to `16` beats per transfer.
That makes `256` bytes the natural full-width burst size.

Implication:

- Keep `RP1H_TRANSPORT_ALIGN = 256` as a first-class transport unit unless new
  measurement proves otherwise.
- If a future row-plane ring is formalized, make `slot_stride_bytes` a multiple
  of `256` and keep the dense logical payload size separate from the transport
  stride, exactly like the current metadata already does.

Why this matters now:

- It turns the current aligned-row-plane fields from "convenient padding" into
  a documented interconnect-friendly choice.
- It argues against shrinking the publication unit to odd byte counts just to
  make the mmap payload look denser.

Sources:

- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Current local packer implementation](/Users/lampe/code/linux/drivers/misc/rp1-hub75.c)

### 3. The branch should keep treating RP1-side reads and polling as hostile to scan timing

The RP1 RIO section remains a strong architectural constraint, not just a
historical note. Raspberry Pi documents about `1 us` of unavoidable host-to-RP1
link latency at the design PCIe width/speed, notes that reads cost more because
they round-trip, and explicitly warns that other APB activity can perturb RIO
timing.

Implication:

- Keep the runtime model write-mostly and precomputed.
- Avoid any "just read back the pin state" or "poll status while scanning"
  recovery ideas inside the stable hot path.
- Keep logic-capture instrumentation and debug polling outside active-scan
  measurements whenever possible.

Why this helps the current branch:

- It reinforces the present choice to publish state into SRAM and let the RP1
  worker emit ordered writes, rather than coupling the worker to host-side
  feedback during row service.
- It also means future validation should prefer external captures and receiver
  observation over RP1-side readback experiments.

Sources:

- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [PIOLib latency discussion](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)

### 4. The pad-control results now justify a hardware-first SI branch

RP1 explicitly exposes four drive strengths (`2/4/8/12 mA`) and a fast/slow
slew control per pad. That matters because the current worker family has
already converted those electrical choices into measured software-equivalent
branches:

- faster CLK slew helps the `phase 3.3 V` bad-clock failures,
- the same fast-slew choices worsen low-threshold full-bundle margin,
- address-drive experiments did not reveal a hidden row-ordering bug.

Inference from the sources plus local captures:

- The branch has likely extracted most of the useful software-only information
  from pad-drive permutations.
- The next discriminating work is probably connector-side probing, receiver-side
  validation, and possibly inline damping / return-path cleanup, not another
  broad instruction shuffle.

Recommendation:

- Treat any new worker variant as justified only if it isolates a bundle-level
  aggressor hypothesis.
- Otherwise move effort to connector-side measurement and panel validation.

Sources:

- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Archived tuning log](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260429/rp1-hub75-tuning.md)

### 5. Public Pi 5 projects still argue for keeping fidelity policy separate from transport

The public Pi 5 HUB75 ecosystem still converges on topology plus fidelity
configuration rather than a single packed-frame assumption. Adafruit exposes
`n_addr_lines`, `n_planes`, `n_temporal_planes`, and explicit lane mapping.
The `bitslip6` project independently exposes port count, chain count, BCM depth,
brightness, gamma, and dithering/tone-mapping controls.

The local branch has already acted on the topology lesson by adding
`lane_count`, `chain_length`, and `addr_line_count`. The remaining actionable
lesson is to keep fidelity policy out of the transport identifier.

Implication:

- If the UAPI grows again, the next likely fields are not more geometry; they
  are `temporal_planes` / `subframe_count` and a compact fidelity-policy enum.
- Keep `RP1H_STREAM_*` focused on transport shape.

Why this still matters:

- It keeps the packer free to grow host-side low-brightness policy without
  freezing that policy into worker filenames or stream-format enums.

Sources:

- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)
- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

## Updated Research-Backed Next Steps

### 1. Keep the next software step ABI-shaped, not worker-shaped

- Draft the row-plane ring metadata first:
  `slot_count`, `slot_stride_bytes`, `producer_head`, `consumer_tail`,
  `overrun_count`.
- Keep the ring single-producer / single-consumer and power-of-2 sized.
- Preserve dense logical payload size separately from transport stride.

### 2. Keep `256`-byte slot alignment unless measurement disproves it

- The alignment now has an interconnect rationale, not just a convenience one.
- If a row-plane slot is exposed formally, keep its stride `256`-aligned even if
  the dense row-plane payload is smaller.

### 3. Do receiver-side SI work before new generic worker families

- Validate the current `2525`, `2574`, and `2761` classes at the real receiver.
- If the fast paths fail there, stop reopening row-loop timing and move to
  connector / return-path / damping work.
- If the fast paths pass there, treat the harshest full-bundle Saleae misses as
  bench-stress limits rather than proof of row-ordering failure.

## 2026-04-29 Background Research Synthesis, round 7

Date: `2026-04-29`

This round focused on what the surrounding public Pi 5 HUB75 ecosystem implies
about the branch's next constraints, rather than just what the RP1 documents
say in isolation.

### 1. If the row-plane ring lands, separate ownership before optimizing payload

The Linux circular-buffer guidance is stronger than just "use a ring." It also
implies that producer-owned and consumer-owned state should stay conceptually
separate, and only the publication edges need ordering.

Implication for the local ABI sketch:

- Keep `producer_head` owned by userspace and `consumer_tail` owned by the RP1
  worker.
- Make the slot array fixed-size and power-of-2, with one slot intentionally
  unused to keep full/empty detection trivial.
- If false sharing ever shows up in profiling, separate the head/tail words from
  the rest of the header instead of complicating the slot payload format.

Why this matters:

- It keeps the next software step narrowly about publication correctness.
- It avoids turning "ring buffer" into another excuse to re-open row-plane
  packing, payload layout, or frame-fragment semantics prematurely.

Sources:

- [Linux circular buffer documentation](https://docs.kernel.org/6.15/core-api/circular-buffers.html)
- [Linux memory barriers documentation](https://docs.kernel.org/6.2/core-api/wrappers/memory-barriers.html)

### 2. Public Pi 5 stacks treat board topology and pinout as real configuration, not incidental trivia

Adafruit's Pi 5 stack exposes explicit geometry, lane mapping, address-line
count, temporal planes, and pinout selection. Its public board documentation
also treats the active-3 topology, E-line selection, and panel wiring order as
first-class setup concerns. That is consistent with the local branch's topology
work and suggests one more likely ABI boundary.

Implication:

- If the transport UAPI needs one more topology-facing concept, it is more
  likely a compact `pinout` / `wiring_profile` enum than more raw dimensions.
- Keep the existing exported pin masks for the worker, but do not assume every
  future consumer is the exact current bonnet wiring forever.

Why this is useful:

- It preserves the current "transport-only" direction while leaving room for
  future board variants without inventing a new stream format.
- It matches how the public Pi 5 software stacks already separate geometry from
  board wiring.

Sources:

- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)
- [Adafruit Triple Matrix Bonnet PCB repo](https://github.com/adafruit/Adafruit-Triple-LED-Matrix-Bonnet-PCB)

### 3. Level shifting and cable/board quality remain the default explanation for "almost works" failures

The broader HUB75 Raspberry Pi ecosystem has been repeating the same hardware
lesson for years: borderline panels often fail because of logic-threshold and
signal-integrity margins, especially with direct wiring, weak level translation,
or longer flat cables. The Pi 5-specific stacks are newer, but they converge on
the same idea by standardizing around dedicated bonnet/active boards and
topology-specific setup.

Inference for the current branch:

- The remaining `phase 3.3 V` and `phase 1.8 V` edge cases are now more
  plausibly "board/cable/receiver margin under stress" than hidden row-ordering
  bugs.
- A pass/fail split between direct-Pi probing and a real receiver should be
  interpreted as evidence about electrical margin first, not as proof that the
  packer or worker model is still wrong.

Practical consequence:

- Prioritize captures that vary cable length, bonnet/adapter choice, receiver
  threshold, and probe loading before spending another cycle on generic
  instruction reordering.

Sources:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [Adafruit Triple LED Matrix Bonnet wiring and help pages](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/wiring)

### 4. Public high-performance projects buy speed with quality knobs, not just tighter emit loops

The `bitslip6` Pi 5 project pushes refresh aggressively, but it also exposes
bit depth, brightness, gamma, tone mapping, dithering, port count, and chain
count as explicit user controls. Adafruit similarly exposes `n_planes` and
`n_temporal_planes` as first-class choices. That is an important ecosystem
signal.

Implication:

- The branch should continue treating transport, topology, and fidelity policy
  as separate layers.
- If later work needs more headroom, the most reusable answer is likely host
  policy control over subframe count / temporal planes / fidelity mode, not yet
  another worker-family explosion.

Why this matters now:

- It supports the current move away from encoding behavior into worker names.
- It suggests the next meaningful user-visible control surface belongs in the
  packer ABI, not in increasingly specialized RP1-side schedules.

Sources:

- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)
- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/adafruit-triple-led-matrix-bonnet-for-raspberry-pi-with-hub75/initialization-config)

## Additional Research-Backed Next Steps

### 1. If a ring is added, keep it minimal and ownership-driven

- Add only the publication metadata needed for SPSC operation.
- Leave payload layout and slot contents as the current row-plane unit.
- Treat cacheline separation as an implementation detail to revisit only if
  measurement justifies it.

### 2. Add topology identity before adding more transport variants

- A future `pinout` / `wiring_profile` enum is more likely to pay off than a new
  `RP1H_STREAM_*` value.
- Keep stream-format growth reserved for real payload-shape differences.

### 3. Make the next validation matrix electrical on purpose

- Compare the current preferred branches across at least two physical setups:
  direct wiring vs proper bonnet/adapter.
- Vary flat-cable length and probe loading deliberately.
- Promote or retire the fast branches based on receiver behavior under those
  controlled SI changes, not on generic bench captures alone.
