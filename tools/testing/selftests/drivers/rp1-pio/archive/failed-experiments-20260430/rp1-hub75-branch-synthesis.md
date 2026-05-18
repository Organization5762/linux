# RP1 HUB75 Tuning Synthesis

This file is an archived branch-level synthesis note for the `rp1-hub75`
direction. The active tuning entrypoint is now
[`HUB75_TUNING.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md).

Detailed bench chronology still lives in:

- [tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md)

Primary local implementation context:

- [drivers/misc/rp1-hub75.c](/Users/lampe/code/linux/drivers/misc/rp1-hub75.c)
- [include/uapi/misc/rp1_hub75_if.h](/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h)
- [Documentation/misc-devices/rp1-hub75.rst](/Users/lampe/code/linux/Documentation/misc-devices/rp1-hub75.rst)
- [drivers/misc/rp1-pio.c](/Users/lampe/code/linux/drivers/misc/rp1-pio.c)

## Current branch read

- The branch is converging on a transport-only Linux packer plus an RP1-local
  scan worker.
- The two-slot queued mmap ABI is already the beginnings of a real
  producer/consumer publication contract.
- The remaining fast-path uncertainty is increasingly about receiver margin and
  row-boundary visibility, not about rediscovering a fundamentally different row
  loop.

## 2026-04-29 Background research synthesis

### 1. The queued mmap ABI should be treated as an explicit SPSC contract

The current `slot_count = 2` design in
[Documentation/misc-devices/rp1-hub75.rst](/Users/lampe/code/linux/Documentation/misc-devices/rp1-hub75.rst)
is already structurally a single-producer, single-consumer queue:

- userspace packs into the free slot,
- userspace publishes a new head,
- the display-side worker promotes on `RP1H_SIGNAL_VSYNC`,
- the worker publishes the consumed tail.

Linux's queue guidance says the stable rule for this kind of structure should
be acquire/release publication, not an informal "the other side will probably
see the writes in time" contract.

Implication:

- keep the current two-slot prototype,
- document the intended memory-order rules now,
- treat `producer_head` / `consumer_tail` as real publication state,
- if this grows beyond two slots, add per-slot generation or sequence ownership
  instead of relying on `pending_slot` alone.

Why this matters:

- it keeps the UAPI aligned with normal kernel lockless-queue practice,
- it keeps future RP1-local consumers from growing bespoke synchronization,
- it preserves a clean path from double-buffering to a wider power-of-2 ring.

Sources:

- [Linux circular buffer documentation](https://docs.kernel.org/6.15/core-api/circular-buffers.html)
- [Linux memory barrier documentation](https://docs.kernel.org/6.2/core-api/wrappers/memory-barriers.html)

### 2. If live streaming is added later, the natural Linux shape is a callback-fed row-plane ring

DMAEngine client guidance is direct here: slave/cyclic DMA callbacks may
prepare and submit the next transaction. That fits a row-plane or small-block
ring much better than a one-shot full-frame burst.

This matches the current branch unusually well:

- `words_per_row_plane_aligned` and `bytes_per_row_plane_aligned` already
  describe transport-sized publication units,
- RP1 shared SRAM is small enough that descriptor-driven row-plane publication
  is more credible than demanding full-frame residency for larger parallel
  cases,
- the DMA observability work already in
  [drivers/misc/rp1-pio.c](/Users/lampe/code/linux/drivers/misc/rp1-pio.c)
  is the right kind of groundwork for a later feeder prototype.

Recommendation:

- keep the current branch mmap-first,
- if active feeding is explored later, prototype it as a separate callback-fed
  row-plane ring rather than mutating the current queue ABI into a giant-burst
  transport.

Sources:

- [DMA Engine API Guide](https://docs.kernel.org/driver-api/dmaengine/client.html)
- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)

### 3. Row-tail blanking is a real ecosystem knob, not a local oddity

Public DMA-backed HUB75 stacks keep exposing some variant of:

- latch blanking around LAT/OE,
- clock-phase choice,
- temporal dithering / reduced low-bit duty to trade brightness for margin.

That gives useful context to the staged `rowhold1` / `rowhold2` probes in the
selftest tree:

- a tiny post-row hold is the same class of knob other mature stacks expose,
- if it helps, it should probably be promoted as a semantic row-tail control,
  not buried forever in another opaque worker suffix,
- if it does not help, the evidence gets stronger that the remaining gap is
  electrical margin rather than missing a standard row-tail control.

Sources:

- [ESP32 HUB75 DMA README](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA)
- [bitslip6 Pi 5 HUB75 README](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 4. Topology and fidelity policy still belong above transport

The public Pi 5/HUB75 stacks continue to separate:

- transport/output format,
- panel topology and address-line count,
- temporal dithering / plane count,
- layout identity and mapper choice,
- brightness, tone, and gamma policy.

That reinforces the current branch direction:

- keep `stream_format` about payload shape,
- keep `panel_count` / `lane_count` / `chain_length` / `addr_line_count`
  explicit,
- spend future UAPI growth on layout or fidelity policy before adding more
  transport enums.

Most credible next-growth candidates:

- temporal-plane or dithering policy,
- stronger layout or wiring-profile identity,
- a semantic row-tail blanking/hold control if the current probe family wins on
  real receiver tests.

Sources:

- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/initialization-config)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [bitslip6 Pi 5 HUB75 README](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 5. Promotion decisions should weight known-good electrical paths more heavily than marginal direct wiring

Public guidance is still consistent:

- prefer parallel outputs over deeper chains,
- use proper level shifting or active boards,
- expect corruption or ghosting when panels are unhappy with raw `3.3 V`
  signaling or long cables.

So a failed fast-worker test under marginal direct wiring should not
automatically reopen row-loop design. It is stronger evidence that the branch
needs validation under the intended electrical envelope first.

Practical consequence:

- any direct-Pi accept/reject decision should be weighted more heavily when run
  through a known-good level-shifted path or active parallel board than when
  judged only from harsh bench wiring.

Sources:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [ESP32 HUB75 DMA README](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA)

## Concrete branch implications

- Keep the current Linux side transport-only.
- Treat the two-slot mmap queue as the seed of the stable publication ABI.
  2026-04-30 status: the local driver now publishes mmap queue progress with
  explicit release-ordered header updates and the public documentation/UAPI
  comments now describe `producer_head` / `consumer_tail` as the SPSC
  publication points.
- Prefer receiver-first validation over more generic worker proliferation.
- If the current rowhold probes lose, demote further row-loop churn and move
  effort to SI and receiver-path validation.
- If active feeding is revisited later, prototype a row-plane DMA ring as a
  separate branch rather than folding it into the current queue prematurely.

## 2026-04-30 Tooling closure

The remaining software-side timing probes are now closed enough that there is
no justification for inventing another worker family before bench results come
back.

What changed locally:

- `rp1_hub75_si_matrix.py` now exposes the same `blankhold-frontier` profile
  already staged in `rp1_hub75_measure_suite.py`, so the two narrow boundary
  hold families can be compared with the same reduced-channel-to-full-bundle SI
  workflow.

Practical consequence:

- the next software-side measurement order is now explicit:
  `rowhold-frontier`, then `blankhold-frontier` only if row-end holds are flat,
- if neither hold family materially improves the `2761` frontier under the
  real receiver or the low-threshold full-bundle gate, stop spending time on
  row-boundary scheduling and move the branch fully into connector / return-path /
  damping work.

## 2026-04-30 Additional background research synthesis

### 1. RP1's own hardware model reinforces the current transport split

The RP1 peripherals document makes two branch-relevant points explicit:

- host writes to RP1 GPIO cross PCIe, with about `1 us` of inherent link
  latency,
- RP1 does provide atomic set/clear/xor register aliases, but those are about
  reducing read-modify-write cost, not about making host-driven bit-banging
  competitive with an RP1-local scan loop.

That is strong confirmation that the branch's current shape is the right one:

- Linux should publish coarse transport objects,
- RP1-local code should own the row clocking and row-tail timing,
- future ABI work should optimize publication boundaries, not resurrect
  host-timed row loops.

The same document also confirms that RP1 pad tuning is a real hardware axis:
GPIO drive is selectable at `2/4/8/12 mA`, Schmitt input is configurable, and
slew can be forced `fast` or `slow`. That means the existing selftest pad-drive
and pad-slew sweeps are not ad hoc bench tricks; they are directly aligned with
first-class RP1 pad controls and should be treated as the preferred next knob
before inventing more software timing variants.

Sources:

- [RP1 Peripherals: atomic access and clocks](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [RP1 Peripherals: GPIO pad controls and RIO latency](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)

### 2. Receiver-path validation should require a known-good logic family

Public Raspberry Pi HUB75 guidance is unusually blunt here:

- some panels or adapter paths using `74HC245` do not reliably accept `3.3 V`
  inputs,
- `74HCT245` or `74AHCT245`-class level shifting is the expected fix,
- faster Pis often need either active translation or an explicit slowdown knob
  to avoid visible garbage.

That matters for how this branch interprets fast-path failures. A rejection on
direct `3.3 V` wiring into an uncertain receiver path is not strong enough
evidence to reopen row scheduling on its own. Promotion or rejection of the
current `2574` and `2761` workers should be weighted most heavily when tested
through:

- a known-good HCT/AHCT or equivalent active board,
- short controlled ribbon paths,
- then RP1 pad-drive and slew sweeps as the first electrical knob.

This matches both the hzeller README guidance and the newer Pi 5 GPU/HUB75
stack, which explicitly recommends active boards for proper level translation.

Sources:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [bitslip6/rpi-gpu-hub75-matrix README](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 3. Future row-plane publication should probably grow descriptors, not just bigger slots

The most useful public DMA-side parallel is not "copy bigger frames faster".
It is that mature HUB75 DMA stacks often split responsibilities into separate
transfer objects:

- pixel payload transfer,
- control / latch / blanking transfer,
- buffer switching,
- and only limited CPU intervention at publication boundaries.

That is especially relevant because the branch already knows that a four-panel
packed frame group can exceed the convenient `64 KiB` shared-SRAM window. If
the branch graduates from today's two-slot frame queue to row-plane publication,
the natural next step is not merely "more slots". It is a small descriptor
language with explicit ownership:

- generation or sequence,
- object type (`row-plane payload` vs future `control tail` if needed),
- byte count / stride,
- producer-owned vs consumer-owned state.

Inference from the public stacks:

- the stable abstraction boundary is likely "publish transport work items to an
  RP1-local timing engine",
- not "guarantee whole-frame residency" and not "extend the current mmap header
  with a pile of implicit timing meaning".

Sources:

- [Linux circular buffer documentation](https://docs.kernel.org/6.15/core-api/circular-buffers.html)
- [mrcodetastic discussion on built-in-memory driver DMA partitioning](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA/discussions/324)

### 4. Panel-specific timing policy still belongs above the transport ABI

The broader HUB75 ecosystem continues to separate transport from panel policy:

- latch blanking is exposed as an explicit user-facing knob,
- clock phase is exposed as an explicit panel-compatibility knob,
- topology and chain layout remain separate configuration concerns,
- gamma / tone / brightness remain clearly above the scan transport.

That argues for restraint in the `rp1-hub75` ABI:

- keep the current transport formats transport-shaped,
- avoid baking latch-blanking or clock-phase semantics into the packer unless
  the RP1-local worker contract actually needs them,
- spend future ABI growth on clear policy fields only after the worker/runtime
  boundary is stable enough to justify them.

Practical consequence:

- if `rowhold` or `blankhold` wins, prefer naming it as a worker/runtime timing
  policy,
- do not automatically turn it into another packed-stream format enum.

Sources:

- [ESP32 HUB75 DMA README: latch blanking and clock phase](https://github.com/mrcodetastic/ESP32-HUB75-MatrixPanel-DMA)
- [Adafruit Pi 5 HUB75 guide: panel geometry and serpentine topology](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/multiple-matrix-panels)

## Updated branch implications

- Keep treating host-to-RP1 transfer as coarse publication, never as a timing
  surface.
- Make receiver validation on a known-good translated path the promotion gate
  for the current fast workers.
- Prefer RP1 pad drive/slew sweeps before any new row-boundary worker family.
- If row-plane publication is pursued, design descriptor ownership metadata
  early instead of stretching the current frame-slot semantics too far.

## 2026-04-30 Local analyzer recheck

With live Saleae automation still unavailable on this host, the saved local
Logic captures remain the best direct measurement source for continuing work.

Rechecked local artifacts:

- [`.artifacts/hub75-profile-smoke2`](/Users/lampe/code/linux/.artifacts/hub75-profile-smoke2)
  still support demoting the `addrprime` branch family.
- plain `rowpad1+addrsetup12` measured about `2758.150` aggregate FPS with
  `10340` chatter rows and `392708` in-row address edges.
- `addrprime` reduced chatter rows to `5565`, but it dropped to about
  `2558.385` aggregate FPS and still carried `248784` in-row address edges.
- `addrprime+rgbsetup1` climbed back to about `2718.305` aggregate FPS, but it
  regressed harder on SI at `12723` chatter rows and `489234` in-row address
  edges.

What changed locally:

- `rp1_hub75_si_matrix.py` now exports the address-victim summary fields that
  matter for future promotion passes:
  `control_rows_checked`, `control_addr_edges_during_64_clks`,
  `control_addr_pulse_edges_le32ns`, `control_min_lat_to_first_clk_ns`, and
  `control_min_addr_to_first_clk_ns`.
- the SI matrix summary schema is now `rp1-hub75-si-matrix-v2`, so future
  `rowhold-frontier`, `blankhold-frontier`, and pad-profile sweeps can be
  ranked directly from one TSV/JSON summary instead of opening each run
  directory by hand.

Practical consequence:

- do not spend another pass on `addrprime`.
- when live Logic comes back, run `rowhold-frontier` first, then
  `blankhold-frontier`, and judge them by the new SI matrix summary columns
  before considering any further worker variants.
