# RP1 HUB75 Tuning Synthesis

This file is an archived synthesis note for the current `rp1-hub75` branch.
The active tuning entrypoint is now
[`HUB75_TUNING.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md).

The branch direction in tree is now fairly clear:

- the Linux side is becoming a transport-only HUB75 packer,
- topology is being carried explicitly in UAPI,
- queued presentation metadata already exists,
- the remaining fast-path uncertainty is increasingly electrical rather than
  purely software-scheduling.

Primary local context:

- [drivers/misc/rp1-hub75.c](/Users/lampe/code/linux/drivers/misc/rp1-hub75.c)
- [include/uapi/misc/rp1_hub75_if.h](/Users/lampe/code/linux/include/uapi/misc/rp1_hub75_if.h)
- [Documentation/misc-devices/rp1-hub75.rst](/Users/lampe/code/linux/Documentation/misc-devices/rp1-hub75.rst)
- [tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md)

## 2026-04-30 Measurement Follow-Through

Date: `2026-04-30`

The checked-in Saleae artifacts still support the same top-level conclusion:
the current `2761` direct-Pi frontier is timing-correct, and the remaining
uncertainty is mostly low-threshold bundle margin rather than a reopened row
ordering bug.

Useful concrete closure from the artifact recheck:

- `phase-graycode` remains the best low-threshold discriminator for the `2761`
  direct-Pi worker.
- `phase-graycode-redguard` is clean at `1.8 V`, but it still does not beat
  plain `phase-graycode` on the low-threshold margin gate.
- `phase-redstagger` remains a measured negative.
- The next software-side measurement should compare the new same-speed
  `rowhold1` and `rowhold2` row-end hold probes against the plain `2761`
  worker, not reopen older content-shaping branches.

Tooling is now staged for that next pass:

- `rp1_hub75_measure_suite.py --profile rowhold-frontier`
- `rp1_hub75_si_matrix.py --profile rowhold-frontier`

## 2026-04-29 Background Research Synthesis, round 8

Date: `2026-04-29`

This round focused on what current kernel docs, RP1 docs, and public Pi 5
HUB75 projects imply about where this branch should and should not spend time.

### 1. PIOLib remains a control plane, not a scan engine

Raspberry Pi's PIOLib write-up is explicit that RP1-side PIO control goes
through a firmware mailbox path and that many PIOLib operations cost around
`10 us` or more. That is acceptable for setup and low-rate orchestration. It is
not credible as the hot path for row service that is already being evaluated on
nanosecond-scale edge placement.

Implication:

- Keep treating `rp1-pio` / PIOLib as configuration-time or helper-peripheral
  plumbing.
- Do not reopen "drive the stable runtime from Linux PIO control" as an
  incremental tuning idea.
- The current architectural split still looks right:
  host packs -> shared publication memory -> RP1-local execution.

Why this matters:

- It narrows the design space and avoids a false branch.
- It reinforces the current move toward prepacked streams and RP1-local
  execution instead of tighter host coupling.

Sources:

- [PIOLib: A userspace library for PIO control](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)
- [RP1 PIO driver in tree](/Users/lampe/code/linux/drivers/misc/rp1-pio.c)

### 2. RP1 hardware pacing exists, but it points to a different architecture branch

The RP1 peripherals documentation shows useful hardware primitives:

- shared SRAM accessible to all bus masters,
- an interconnect sized around `128b` width and `16`-beat bursts,
- PWM FIFO plus DMA request support,
- pacing support such as PWM FIFO `DWELL_TIME` and DMA tick generators.

Inference from the sources:

- RP1 clearly has hardware intended to consume streams at paced rates while
  tolerating bus latency.
- If a future offload experiment is wanted, the credible one is a DMA-paced
  helper/serializer prototype, not another mailbox-controlled runtime.

Why this does not overturn the current branch:

- HUB75 runtime here is a wide control bundle: RGB, address, OE, LAT, and CLK.
- RP1 PWM serializer mode is interesting, but it is not a drop-in replacement
  for the current direct-RIO worker shape.
- That makes it a separate architecture experiment, not the next tuning knob
  for the present worker family.

Recommendation:

- Keep this branch focused on shared-memory publication, receiver-side SI work,
  and UAPI cleanup.
- If hardware offload curiosity remains, isolate it in a separate prototype
  branch and judge it as a different runtime design.

Sources:

- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Linux circular buffer documentation](https://docs.kernel.org/6.15/core-api/circular-buffers.html)

### 3. Public Pi 5 stacks keep separating transport from layout and fidelity policy

Public Pi 5 HUB75 stacks keep exposing configuration above the transport layer:

- Adafruit exposes geometry plus `n_addr_lines`, `n_temporal_planes`,
  `serpentine`, and `rotation`.
- `bitslip6` exposes chain/port topology plus gamma, tone mapping, dithering,
  and bit-depth controls.
- `hzeller` continues to treat parallelism, chain depth, dithering, slowdown,
  and board choice as first-class tuning axes.

Implication:

- The next meaningful UAPI additions are more likely identity/policy fields than
  more transport enums.
- `wiring_profile` / `panel_layout` / fidelity-policy growth is more promising
  than multiplying `RP1H_STREAM_*`.

Why this matters:

- It keeps transport identifiers about payload shape only.
- It leaves room for bonnet variants, stacked arrangements, and future
  host-side fidelity controls without baking them into worker names.

Sources:

- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/initialization-config)
- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)

### 4. The ecosystem still treats "almost works" failures as electrical first

The mature public HUB75 guidance remains consistent:

- prefer parallel outputs over deeper chains when possible,
- prefer active boards / proper level shifting over marginal direct wiring,
- use quality knobs such as reduced bit depth or dithering before assuming the
  core emitter is conceptually wrong.

Inference for this branch:

- Once software has already found clean lower-speed and plausible higher-speed
  classes, remaining failures are more likely to be connector/cable/receiver
  margin than another hidden row-ordering bug.
- Receiver-side validation is now more informative than another generic
  instruction shuffle.

Sources:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/initialization-config)

## Concrete Implications For This Branch

### 1. Keep the current software work narrow

- Preserve the transport-only packer direction.
- Keep the next UAPI iteration focused on publication semantics, topology
  identity, and fidelity policy.
- Avoid reopening generic worker-family proliferation without a very specific
  physical-capture hypothesis.

### 2. Treat the shared-memory queue as the main software path

- Continue treating the stable publication unit as a fixed-size row-plane or
  slot-based object with clear producer/consumer ownership.
- Keep dense payload size separate from transport stride; the current aligned
  row-plane metadata is moving in the right direction.

### 3. Prefer receiver-first validation over more generic emit tuning

- If the current fast workers survive real receiver testing, promote them and
  demote the harshest bench-only failures.
- If they fail there too, switch effort to SI work: cable, probe loading,
  level shifting, return path, and board choice.

### 4. Keep alternate offload ideas quarantined

- A PWM/DMA helper-runtime experiment could be interesting.
- It should be treated as a forked prototype, not as a continuation of the
  current direct-RIO tuning ladder.

## 2026-04-29 Active Narrow Hypothesis

The next still-credible software experiment is not another new worker family.
It is a tiny row-boundary hold probe on top of the existing fast
`rowpad1+addrsetup12` frontier:

- keep `splithead1 + copydelay5 + directctrl + rowpad1 + addrsetup12`,
- add only `ROW_END_HOLD_NOPS=1` or `2`,
- judge it only against full-channel Logic captures using the current harsh
  discriminator (`phase-graycode`, `1.2 V`, `250 MS/s`).

Reasoning:

- stronger address drive, including B-only drive, was already a measured
  negative,
- broader content shaping is already demoted behind receiver-first validation,
- a tiny post-row hold is the smallest remaining timing knob that can change
  what the Logic sees at the row handoff without reopening the proven bulk row
  loop.

Status from this run:

- the rowhold probes are present in the selftest tree and in the suite profile
  `rowhold-frontier`,
- the baseline fast worker still launches on `totem1` at about `2761.460`
  aggregate FPS under `phase-graycode`,
- local Saleae automation was unavailable (`127.0.0.1:10430` refused), so the
  Logic captures for the new probes remain pending.

## 2026-04-29 Background Research Synthesis, round 9

Date: `2026-04-29`

This round focused less on scan timing itself and more on which public kernel
and ecosystem patterns should shape the next ABI moves on this branch.

### 1. The next publication step should look like a textbook SPSC ring

The strongest kernel-native guidance is still the circular-buffer material:
power-of-2 ring sizing plus release/acquire publication semantics for one
producer and one consumer. That maps unusually well onto the current branch.

Why it fits:

- the local ABI already has power-of-2 pressure in `slot_count`,
- the ownership split is already naturally SPSC:
  host producer -> RP1 worker consumer,
- the payload unit is fixed-size and pointer-free,
- `producer_head` / `consumer_tail` already name the right abstraction.

Implication:

- The next stable publication object should be a transport-aligned row-plane
  slot ring, not a whole-frame snapshot and not an ad hoc mailbox protocol.
- The software contract should stay very boring:
  producer fills slot payload, does a release-store on head;
  consumer acquire-loads head, consumes payload, does a release-store on tail.

What this argues against:

- inventing a more exotic lockless protocol before the RP1 worker exists,
- tying correctness to wakeup timing,
- growing queue semantics around a double-buffer special case if a generic
  power-of-2 ring is already the obvious destination.

Source basis:

- Linux circular-buffer documentation explicitly frames the intended model as
  one producer, one consumer, with `smp_store_release()` /
  `smp_load_acquire()` ordering for the indices.

Sources:

- [Circular Buffers](https://docs.kernel.org/6.15/core-api/circular-buffers.html)

### 2. Seqcount-style metadata is plausible; sync_file is not yet justified

Kernel locking guidance points to a useful distinction:

- `seqcount_t`/`seqlock_t` are good for publishing a consistent pointer-free
  metadata snapshot to retrying readers,
- `sync_file`/`dma_fence` are for explicit cross-driver buffer handoff.

That matters here because the current branch is still a single logical
producer/consumer pipeline, not a multi-driver graphics stack.

Inference:

- If the mmap header grows live metadata beyond just heads/tails, a seqcount on
  fixed-size descriptors or stats could be defensible.
- Do not pull in fence-style kernel/userspace synchronization just to model
  frame-present completion; the existing seq numbers plus `WAIT_PRESENT` fit the
  problem better.

Why this is a useful boundary:

- seqcounts require pointer-free protected data and serialized writers, which
  matches slot descriptors and counters,
- sync files make more sense only if this branch later grows a real second
  in-kernel consumer, imported buffers, or explicit driver-to-driver ownership
  transfer.

Recommendation:

- keep presentation completion in the current ioctl/waitqueue model,
- if header reads ever need atomic multiword consistency, consider a small
  seqcount-protected descriptor block rather than escalating to dma-fence.

Sources:

- [Sequence counters and sequential locks](https://docs.kernel.org/locking/seqlock.html)
- [Sync File API Guide](https://docs.kernel.org/driver-api/sync_file.html)

### 3. Public panel stacks keep proving that panel identity is not just geometry

The most useful ecosystem signal this round is that mature stacks separate at
least four concerns:

- geometry,
- address protocol,
- panel-specific initialization quirks,
- image-quality policy.

Examples:

- Adafruit's Pi 5 PioMatter setup exposes `n_addr_lines`, `rotation`,
  `serpentine`, `n_planes`, and `n_temporal_planes`.
- `hzeller` distinguishes chain depth, parallel lanes, row-address type,
  multiplexing, panel chip quirks such as `FM6126A`, and PWM/dither knobs.
- `bitslip6` keeps gamma, tone mapping, bit depth, brightness, and dithering as
  user-facing controls rather than transport identities.

Implication for this branch:

- `mapping` should remain "pixel-to-pin mapper identity".
- A future ABI likely wants separate fields for panel electrical/protocol
  identity, not more `STREAM_*` values.

Concrete candidates:

- `row_addr_type` or equivalent address-protocol selector,
- `panel_type` / init-quirk selector for FM6126A/FM6127-style families,
- optional layout policy fields such as serpentine/rotation if the host packer
  is expected to own that transform,
- fidelity policy fields for `pwm_bits` adjuncts such as temporal dithering or
  future host-side gamma class selection.

This is the strongest argument yet for keeping stream format about payload shape
only, and moving panel oddities into explicit identity/policy words.

Sources:

- [Adafruit Pi 5 HUB75 initialization config](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/initialization-config)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [bitslip6 Pi 5 HUB75 repo](https://github.com/bitslip6/rpi-gpu-hub75-matrix)

### 4. The RP1 PWM/DMA path remains real, but it is a serializer experiment

The RP1 peripherals documentation still points to a credible alternate runtime:

- a shared `64kB` SRAM visible to all bus masters,
- interconnect characteristics tuned around `128b` width and `16`-beat bursts,
- PWM FIFO backed by `128-bit` storage,
- DMA request generation with configurable `DWELL_TIME`,
- dedicated tick generators for DMA pacing.

That makes a paced serializer prototype more plausible than a mailbox-driven
PIO runtime. But it still does not make it the natural continuation of the
current direct-RIO worker path.

Why:

- HUB75 output here is a wide composite state machine, not just a duty stream,
- the current branch already carries direct-RIO-oriented and worker-expanded
  payload formats,
- moving to PWM/DMA would change the consumer architecture, timing model, and
  likely the preferred packed representation.

Recommendation:

- Treat PWM/DMA as an alternate consumer branch.
- If prototyped, judge it on whether it can consume the same row-plane slot
  publication contract rather than on whether it can reuse the exact same hot
  loop.

Sources:

- [RP1 peripherals documentation](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [DMA Engine API Guide](https://docs.kernel.org/driver-api/dmaengine/client.html)

### 5. Fidelity-policy growth is now more justified than transport growth

The public Pi 5 stacks are increasingly explicit that visual quality is shaped
by policy knobs above the transport:

- bit depth / number of planes,
- temporal dithering,
- gamma and tone mapping,
- brightness and panel-specific calibration.

That suggests the branch should stop treating fidelity as an afterthought.

Implication:

- after topology identity, the highest-value ABI expansion is probably a small
  fidelity-policy surface rather than more runtime packer variants.
- a compact quality profile is likely more future-proof than baking every
  quality mode into transport names.

Practical near-term interpretation:

- Keep the packer transport-only.
- Leave room for host-side quality choices to affect how RGB888 is reduced into
  the publication format without renaming the consumer each time.

## Concrete Implications For This Branch After Round 9

### 1. Make the queue language more intentional

- Start describing the future stable publication unit as an SPSC row-plane ring,
  not merely "double-buffered queued frames".
- Keep power-of-2 slot semantics and explicit producer/consumer ownership.

### 2. Separate three UAPI growth axes cleanly

- transport shape: `stream_format`, row-plane sizing, aligned stride,
- panel identity/topology: address protocol, panel quirk family, lane/chain,
- fidelity policy: plane count adjuncts, temporal dithering, gamma/tone hooks.

### 3. Resist premature synchronization generalization

- `WAIT_PRESENT` plus sequence numbers are enough for now.
- Fence-style synchronization is only worth revisiting if another kernel
  subsystem or real DMA-export/import path appears.

### 4. Keep alternate consumers behind the same publication contract

- If a PWM/DMA serializer branch is explored, try to make it consume the same
  slot/ring description first.
- That preserves comparability and avoids turning one transport experiment into
  an ABI fork.

## 2026-04-29 Receiver-Margin And Pad-Control Synthesis, round 9

Date: `2026-04-29`

This round focused on the remaining question the branch actually cares about:
how to raise HUB75 digital edge rate enough to be useful while keeping signal
integrity inside the likely direct-Pi operating envelope.

### 1. RP1 exposes exactly the pad knobs expected for a speed-vs-SI sweep

Current Raspberry Pi GPIO documentation for Raspberry Pi 5-class systems
describes per-pad drive-strength control from `2 mA` through `16 mA`, plus a
slew-rate control bit and the usual input hysteresis control. The same
documentation explicitly warns about simultaneous-switching-output limits and
board/cable/load dependence.

Implication:

- The next meaningful electrical experiments should vary pad configuration
  before inventing another worker family.
- The first hypothesis to test is not "drive hardest", but "use the lowest
  drive and most-limited slew that still meets panel setup/hold at the target
  clock".

Why this matters:

- HUB75 here switches several outputs together on every pixel clock edge.
- If failures are caused by overshoot, ringing, or ground bounce, higher drive
  strength can easily make the visible result worse while making bench edges
  look sharper.
- This gives a credible path to increase usable clock rate without assuming
  that the only dial is software timing slack.

Sources:

- [Raspberry Pi GPIO pad control documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
- [Compute Module 5 datasheet GPIO guidance](https://storage.raspberrypi.com/product-information/hawl3l9kl3xwo8tj8e2msztrus1n?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=product-information%2F20251002%2Feu-west-1%2Fs3%2Faws4_request&X-Amz-Date=20251002T001432Z&X-Amz-Expires=172800&X-Amz-Signature=b23f284b88a344c770e0c8cc70887085b52d1484ad7fc502a3d575ca9d32d34a&X-Amz-SignedHeaders=host&response-content-disposition=attachment%3B+filename%3D%22RP-008180-DS-cm5-datasheet.pdf%22%3B+filename%2A%3DUTF-8%27%27RP-008180-DS-cm5-datasheet.pdf&response-content-type=application%2Fpdf)

### 2. Common panel receiver silicon is not obviously the first hard frequency wall

Public timing tables for common HUB75 receiver drivers such as ICN2038S and
FM6126A-class parts indicate clock capability in the tens of MHz, with setup
and hold requirements in the single-digit nanoseconds and minimum OE/LAT pulse
widths on the order of a few tens of nanoseconds.

Inference:

- The branch's likely near-term limit is not the nominal shift-register core of
  the panel silicon by itself.
- The more probable first wall is the full path: RP1 pad -> HAT/bonnet or
  direct wiring -> IDC cable -> panel input buffer -> receiver chain.

Why this matters:

- It argues against treating every higher-rate failure as "panel chips are too
  slow".
- It supports separating two questions during testing:
  1. Can the panel family accept the target edge timing in principle?
  2. Can the current physical interconnect deliver those edges cleanly enough?

Sources:

- [ICN2038S timing table](https://www.alldatasheet.com/html-pdf/1170915/ETC1/ICN2038S/1064/9/ICN2038S.html)
- [FM6126A timing/electrical tables](https://www.alldatasheet.net/datasheet-pdf/pdf/1145498/FUMAN/FM6126A.html)

### 3. Ecosystem guidance still points to interconnect quality and level shifting first

The mature Pi HUB75 ecosystem continues to converge on the same operational
guidance:

- use proper level shifting or an active bonnet/HAT,
- keep ribbon cables short,
- slow only as much as required for the panel and interconnect,
- treat marginal 3.3 V direct drive as a panel- and cable-dependent hack rather
  than a stable baseline.

Implication for this branch:

- The target should not be "fastest waveform into arbitrary direct wiring".
- The credible target is "fast enough to likely work when the physical path is
  sane, and optionally still survive direct Pi wiring in the friendlier cases".

This aligns with the user's top-level goal better than maximizing unloaded edge
speed on a scope.

Sources:

- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [Adafruit Pi 5 HUB75 wiring guide](https://learn.adafruit.com/rgb-matrix-panels-with-raspberry-pi-5/wiring)

## Concrete Receiver-First Tuning Ladder

The next tuning pass should be a small electrical matrix, not a new software
branch.

### 1. Hold software format steady while sweeping electrical knobs

Recommended order:

- Use one already-plausible worker format as the reference fast path.
- Keep row order, bitplane order, and publication layout fixed during SI work.
- Change only one of these per sweep:
  - RP1 drive strength
  - slew-rate limit
  - cable length / adapter path
  - level shifter / bonnet presence
  - clock rate

Reason:

- Otherwise software and electrical regressions alias into the same failure
  signature.

### 2. Bias the first sweep toward lower edge energy, not higher

Recommended initial matrix:

- drive strength around the lower-middle settings first, not `16 mA`,
- slew limiting enabled first,
- shortest available cable,
- active level-shifting path first,
- then raise clock until the first repeatable panel-visible corruption point.

Interpretation:

- If corruption appears only after removing slew limiting or after increasing
  drive strength, the branch is SI-limited rather than setup/hold-limited.
- If corruption appears at the same absolute clock under both gentle and strong
  edges, the receiver timing budget is more likely the limiting factor.

### 3. Separate clock-edge margin from OE/LAT margin

The current transport notes already distinguish fully pre-expanded RIO words
from worker-generated tails. The next physical captures should treat these as
different risk classes:

- CLK/data corruption usually points to interconnect integrity or receiver
  setup/hold.
- OE/LAT corruption can come from row-tail pulse width, blanking placement, or
  address transition timing even when the shift path is otherwise clean.

Branch implication:

- If needed, spend future ABI growth on explicit timing-policy metadata for row
  tails and blanking, not on more payload stream identifiers.
- A small set of timing controls such as extra blanking clocks, LAT width, or
  address-setup padding is more defensible than adding another prepacked pixel
  transport enum.

### 4. Promote a measured target, not a theoretical maximum

Success criteria for this branch should be framed as:

- a clock/fidelity operating point that survives real panel reception,
- with a sane physical path,
- at the lowest drive/slew settings that remain reliable.

That is a better promotion bar than "highest frequency seen on a local bench
capture", because it optimizes for deployable margin instead of oscilloscope
appearance.
