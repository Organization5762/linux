# HUB75 Direct-RIO Tuning Snapshot

This file is the active entrypoint for continued HUB75 tuning work.

The detailed chronological experiment log currently lives at:

- [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260430/rp1-hub75-tuning.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/archive/failed-experiments-20260430/rp1-hub75-tuning.md)

## Pi5 GPIO Timing Boundary

Do not tune the Pi5/RP1 path as if it were a Pi4 BCM GPIO path. Pi4 HUB75
support is fundamentally slower: GPIO rise time is roughly `24 ns` versus about
`16 ns` on Pi5, and the Pi4 path cannot force a full output word in one
operation. It has to set and clear separately, which costs more operations and
leaves stable HUB75 operation around `1-1.5 MHz` in practice.

For the RP1/RIO worker, prefer candidates that force a complete output word or
use single-purpose `RIO_SET`/`RIO_CLR` only where that is actually cheaper.
Long Pi4-style settle padding should be treated as a last resort after a
Saleae capture shows a concrete timing violation.

Pi 5 RIO details to keep in mind:

- Peripheral base is reachable at `0x1f00000000`; GPIO control starts at
  offset `0xd0000`, RIO at `0xe0000`, and pad control at `0xf0000`.
- A GPIO line must be assigned to RIO by setting its function-select field to
  `0x05`.
- RIO has normal `OUT`/`OE` registers plus alias windows: `+0x1000` XOR,
  `+0x2000` SET, `+0x3000` CLR.
- Pad control exposes drive strength in bits `5:4` and fast slew in bit `0`.
  For HUB75, keep CLK as the first fast-slew experiment and avoid globally
  strengthening every bundle unless the analyzer shows it helps.
- A tight userspace RIO XOR loop has been observed producing well-formed
  ~`25 ns` pulses without memory barriers. That is a useful upper-bound sanity
  check: if our worker slows down, first suspect memory/source expansion or
  extra operations, not basic RP1 GPIO capability.

Applied 2026-05-16 experiment:

- Added
  `rgb888cache-rowmajor-outfast-frame8-dwell4-warm16-addr2slow-clkfast-latoe2slow-lat2-addrnop4-preclk0`.
- This uses row-major RGB888 expansion but shifts each row via full-word
  `RIO_OUT` writes with fast CLK slew instead of the conservative RGB set/clear
  shifter.
- Static-source scanner rate:
  - `totem1`: about `7238` per-panel FPS.
  - `totem4`: about `7080` per-panel FPS.
- Animated RGB888 source writes still reduce `totem4` to about `214` per-panel
  FPS. The bottleneck is shared-SRAM RGB888 re-expansion/publication, not GPIO
  edge rate.

Conclusion: use the Pi5 timing headroom for direct output, but move full-color
dynamic scenes toward kernel-prepacked row-major bitplanes/state32 instead of
doing per-scan RGB888 source expansion on RP1.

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
- Those demoted addrprime payloads are archived under
  `archive/failed-experiments-20260430/`; the static audit now guards against
  accidentally reintroducing them into the active manifest or runner.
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
  `rowpad1+addrsetup12` frontier seeded with `phase-graycode`.
- The shared worker already has the important software knobs:
  copy-boundary pacing, explicit LAT/OE control, per-address pad control,
  address-setup padding, and row-loop alignment.

In other words: software has already found a clean `2525` class, a gray-clean
`2574` class, and a fast `2761` class. The remaining uncertainty is mostly at
the receiver / connector margin layer.

## Immediate Recommendation

Do not reopen generic micro-scheduling work on the already-measured branches.
If another bench pass runs next, keep the receiver-first order:

- conservative baseline:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
- speed frontier:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
- gray-clean fast branch, if the speed frontier fails receiver-side:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`

If both fast branches fail at the real receiver, stop spending time on row-loop
shuffles and move to physical SI work instead.

The local tooling now matches that recommendation more directly:

- `rp1_hub75_run_candidate.sh` can override RP1 pad drive and slew after the
  worker reaches its ready state, but before the scan loop is kicked, via
  `RP1_HUB75_PAD_DRIVE*` and `RP1_HUB75_PAD_SLEW*`.
- `rp1_hub75_si_matrix.py --pad-profile d-victim-electrical` stages the first
  narrow address-victim sweep on the current promotion candidates.
- `rp1_hub75_si_matrix.py --pad-profile bd-victim-electrical` and
  `--pad-profile b-victim-electrical` keep the raw-count `B` signal in the
  follow-up order.
- `rp1_hub75_si_matrix.py --pad-profile frontier-electrical` stages a small
  drive/slew sweep on top of the current `2574` and `2761` frontier workers
  without rebuilding payload binaries.
- `rp1_hub75_si_matrix.py --pad-profile frontier-asymmetric` now stages the
  more targeted direct-Pi compromise that was still missing:
  keep the non-clock bundle slower/weaker, but selectively push only `CLK`
  stronger/faster.
- `rp1_hub75_si_matrix.py --pad-profile frontier-bclk-hybrid` now stages the
  combined direct-Pi hypothesis that the separate sweeps could not test in one
  pass: keep the bundle conservative, push only `CLK`, and treat `B`
  differently from the rest of `ADDR`.
- `rp1_hub75_si_matrix.py --pad-profile frontier-bdclk-hybrid` now stages the
  same combined direct-Pi hypothesis with the normalized-victim pair:
  keep the bundle conservative, push only `CLK`, and treat `B` plus `D`
  differently from the rest of `ADDR`.

## 2026-04-30 Current direct-Pi decision ladder

Use this ordering for the next direct-Pi receiver pass:

1. prove the receiver path on the conservative `2525` allslow baseline,
2. try the plain `2761` `rowpad1+addrsetup12` frontier before reopening the
   slower `2574` branch, because under the current `phase-graycode` low-
   threshold full-channel gate it is materially cleaner as well as faster,
3. if the plain `2761` branch still misses, exhaust post-launch pad-policy
   overrides in this order:
   `d-victim-electrical` -> `bd-victim-electrical` ->
   `b-victim-electrical` -> `frontier-asymmetric` ->
   `frontier-dclk-hybrid` -> `frontier-bclk-hybrid` ->
   `frontier-bdclk-hybrid`,
4. only if those electrical sweeps stay flat should software-side
   `blankwindow-frontier` or `ctrlrgb-frontier` get more bench time,
5. if a translated connector or real panel accepts `2761` in any of those
   direct-Pi shapes, promote it and stop treating header-probe stress as the
   deciding gate.

Why the `2761` branch now outranks the plain `2574` branch for direct-Pi
experiments:

- on the active harsh full-channel discriminator
  (`phase-graycode`, `1.2 V`, `250 MS/s`), the `2761` worker is not just
  faster; it is also materially cleaner than the `2574` worker,
- the remaining failure signature is now better explained by routed-victim SI
  than by row-ordering instability,
- that makes post-launch electrical shaping on top of `2761` a better next
  speed-vs-margin use of bench time than reopening another slower worker branch
  first.

Direct-Pi promotion bar:

- exact `64/64/64` row clocks between LAT pulses,
- no first-CLK address ordering faults,
- a clean panel-side or connector-side result on the translated receiver path,
- and no evidence that the faster branch regresses visually relative to the
  `2525` allslow baseline.

If the receiver passes that bar, keep the faster branch even if the harsh
full-header Saleae capture still shows some low-threshold victim sensitivity.

## 2026-04-30 Logic-capture synthesis: low-threshold misses are consistently `B`-heavy

Fresh result-summary reruns across the current full-channel Saleae artifacts
sharpened one point that is now too consistent to leave implicit: the remaining
low-threshold full-bundle misses are not generic `ADDR` noise. They are
persistently `B`-dominated while CLK timing stays exact.

Measured full-channel misses:

| capture | aggregate FPS | chatter rows | in-row addr edges | dominant addr edge signal | dominant short-pulse signal |
| --- | ---: | ---: | ---: | --- | --- |
| `phase-graycode clkfast directctrl 1.2 V` | `2574.351` | `5767` | `188276` | `B:100354` (`53.3%`) | `B:72131` (`61.9%`) |
| `phase-graycode rowpad1 1.2 V` | `2760.747` | `1304` | `59506` | `B:29018` (`48.8%`) | `B:15008` (`49.6%`) |
| `phase-graycode rowpad1 addrprime 1.2 V` | `2550.353` | `8566` | `158811` | `B:85796` (`54.0%`) | `B:61500` (`62.5%`) |
| `phase-graycode rowpad1 addrprime rgbsetup1 1.2 V` | `2744.746` | `4128` | `63082` | `B:29827` (`47.3%`) | `B:15220` (`48.0%`) |
| `phase-graycode-redguard 1.2 V` | `2761.514` | `4806` | `194328` | `B:86948` (`44.7%`) | `B:51587` (`46.4%`) |
| `phase-redstagger 1.8 V` | `2761.514` | `10544` | `359022` | `B:131436` (`36.6%`) | `B:73598` (`38.3%`) |

Interpretation:

- the remaining misses are still exact on row clocks and first-CLK timing, so
  this does not look like an unmeasured generic row-ordering bug,
- `rowpad1+addrsetup12` is still the best software-side speed frontier because
  it cuts total low-threshold chatter sharply relative to the `2574` branch
  while staying in the `2761` class,
- but the *residual* failure signature remains `B`-heavy across both threshold-
  driven and content-driven stress captures,
- so the next live direct-Pi order should prioritize the normalized `D`
  victim first, keep `B` in the follow-up order, and defer
  `blankwindow-frontier` until electrical sweeps stay flat or a real receiver
  specifically implicates the LAT/OE handoff.

## 2026-04-30 New tooling hypothesis: separate extra row-start edges from in-row chatter

One bounded software-side gap remained in the active checker flow: it could
tell when `min_addr_to_first_clk_ns` collapsed, but it could not distinguish
the single expected row-address update before row start from extra pre-first-
CLK address activity. That ambiguity is exactly what made the old `addrprime`
family hard to judge.

The local checker path now reports that class separately:

- `rows_with_extra_addr_change_before_first_clk`
- `extra_addr_edges_before_first_clk`
- `extra_addr_edges_before_first_clk_by_signal`
- `addr_pulse_edges_before_first_clk_le32ns_by_signal`

Current interpretation:

- if a candidate keeps `rows_with_addr_change_during_64_clks=0` but grows the
  new `extra ... before_first_clk` counters, it is probably a row-start-only
  publication problem rather than row-body address chatter,
- if both the row-start-extra counters and the in-row chatter counters stay
  flat, the remaining issue is more likely still receiver/probe-side SI.

Early validation status:

- offline tool fixtures now include a synthetic row-start-only disturbance and
  prove the new counters fire without tripping the existing in-row gate,
- no live Logic capture has been rerun yet on bench hardware, so this is ready
  for the next capture pass rather than promoted as a hardware result.

## 2026-04-30 Logic-capture normalization: `D` is the worst victim, `B` is the biggest sink

Fresh reruns with normalized per-bit victim scoring now refine the earlier
`B`-heavy statement:

- `B` still carries the largest raw chatter count in every failing full-channel
  capture,
- but that raw count is biased by the binary row sequence because `B` has four
  times as many legitimate transition opportunities as `D`,
- once the chatter shares are normalized against the expected binary row
  transition mix (`A/B/C/D = 8/4/2/1`), `D` is the most over-amplified victim
  in the current failing captures while `B` stays the largest raw sink.

Representative normalized in-row edge victims:

| capture | raw-dominant edge signal | normalized victim |
| --- | --- | --- |
| `phase-graycode clkfast directctrl 1.2 V` | `B:100354` | `D:4.033x` |
| `phase-graycode rowpad1 1.2 V` | `B:29018` | `D:3.673x` |
| `phase-graycode rowpad1 addrprime 1.2 V` | `B:85796` | `D:4.257x` |
| `phase-graycode rowpad1 addrprime rgbsetup1 1.2 V` | `B:29827` | `D:4.576x` |
| `phase-graycode-redguard 1.2 V` | `B:86948` | `D:3.987x` |
| `phase-redstagger 1.8 V` | `B:131436` | `D:2.641x` |

Interpretation:

- a `B`-only electrical sweep is still justified because it is the biggest raw
  receiver sink,
- but it is no longer the whole story; the existing captures say the quietest
  legitimate bit (`D`) is the one being over-excited the most,
- so the next electrical order should become:
  `d-victim-electrical` first, `bd-victim-electrical` second,
  `b-victim-electrical` third, then the `CLK`-asymmetric hybrids, then the
  combined `B/D/CLK` hybrid.

## 2026-04-30 New combined electrical hypothesis: hybrid `CLK` plus `D`

The normalized-victim rerun also leaves one narrower electrical gap between the
plain `D`-victim sweep and the already staged `B/D/CLK` hybrid:

- `d-victim-electrical` can answer whether `D` alone is the best victim to
  soften or sharpen,
- `frontier-asymmetric` can answer whether `CLK` alone needs help against an
  otherwise conservative bundle,
- but neither one answers whether the actual direct-Pi compromise is "help only
  `CLK` while treating only `D` differently from the rest of the bundle".

That is now worth one bounded follow-up because the current artifacts already
show two persistent facts at the same time:

- `D` is the most over-amplified victim once the binary row sequence is
  normalized out,
- `CLK` visibility remains a separate constraint on the faster branches.

The new staged profile for that question is:

- `rp1_hub75_si_matrix.py --pad-profile frontier-dclk-hybrid`

It keeps the non-clock bundle at `4 mA` slow slew, selectively pushes only
`CLK` to `4 mA` or `8 mA` fast slew, and then probes `D` in two directions:
`2 mA slow` as the receiver-victim mitigation, and `4 mA fast` as the
"threshold ambiguity on the victim itself" cross-check.

Suggested command once Logic is available:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-dclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Interpretation rule:

- if one `frontier-dclk-hybrid` variant keeps the `1.8 V` clean pass and
  lowers low-threshold full-bundle chatter versus both plain
  `frontier-asymmetric` and plain `d-victim-electrical`, it becomes the best
  remaining single-line direct-Pi pad-policy candidate,
- if it is flat, then the remaining direct-Pi space is increasingly about
  `B+D` together or about the translated receiver path rather than another
  single-line hybrid.

## 2026-04-30 New combined hypothesis: control-tail blanking plus `D`/`CLK` shaping

One bounded cross-term remains worth testing before reopening broader software
churn:

- the software-side `ctrlrgbblank` family removes stale RGB residue during the
  blanked LAT/OE tail,
- the electrical-side `frontier-dclk-hybrid` family treats `D` as the most
  over-amplified victim while selectively helping `CLK`,
- but the current queue never tests those together as one direct-Pi shape.

The next focused bench command should therefore be:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile ctrlrgb-dclk-frontier \
  --pad-profile frontier-dclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

That preset keeps the candidate list narrow to the plain `2761` baseline,
`ctrlrgbblank`, `ctrlrgbblank-blanklead1`, and `blanklead1`, then runs those
four workers directly against the staged `D`/`CLK` hybrid pad variants.

The active workspace now also stages two closely related candidates in the same
`ctrlrgb-*` frontiers:

- `ctrlrgbblank-blankhold1`
- `ctrlrgbblank-blankhold2`

They answer a narrower question than `blanklead1`: whether clearing RGB during
blanking and then keeping OE blanked for one or two extra tail NOPs helps more
than widening the blanked LAT lead alone, while still leaving the fast row body
unchanged.

Interpretation rule:

- if a `ctrlrgbblank` plus `frontier-dclk-hybrid` combination beats both the
  plain `ctrlrgb` family and the plain `D`/`CLK` electrical family at the same
  `~2761` aggregate FPS, promote that combined shape as the last credible
  direct-Pi software-plus-pad frontier,
- if the combined sweep is flat, stop spending software budget on control-tail
  shaping and keep the remaining work on receiver-path validation or physical
  SI cleanup.

## 2026-04-30 New combined hypothesis: control-tail blanking plus `B`/`D`/`CLK` shaping

One bounded follow-up remains after the narrower `D/CLK` cross-term:

- `frontier-dclk-hybrid` is the right first combined electrical sweep because
  `D` is the most over-amplified normalized victim,
- but the same captures still show `B` as the biggest raw chatter sink, so a
  flat `D/CLK` result would not actually close the strongest combined victim
  story,
- the missing direct-Pi cross-term is therefore "keep the control-tail
  blanking candidates, but run them against the stronger `B/D/CLK` pad-policy
  family before giving up on software-plus-pad shaping."

The focused bench command for that follow-up is:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile ctrlrgb-bdclk-frontier \
  --pad-profile frontier-bdclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

That preset intentionally stays narrow: the plain `2761` baseline,
`ctrlrgbblank`, `ctrlrgbblank-blanklead1`, and `blanklead1`, all against the
same four-worker comparison already used by `ctrlrgb-dclk-frontier`, but now
with the stronger `B/D/CLK` electrical family.

Interpretation rule:

- if a `ctrlrgbblank` plus `frontier-bdclk-hybrid` combination beats both the
  plain `ctrlrgb` family and the narrower `ctrlrgb-dclk-frontier` result at
  the same `~2761` aggregate FPS, promote it as the last credible direct-Pi
  software-plus-pad frontier before falling back to receiver-path work,
- if it is also flat, stop spending software time on control-tail shaping and
  treat the remaining gap as receiver-path / connector / physical-SI work.

## Next Bench Order

Run the electrical victim sweeps before reopening row-loop or row-boundary worker
variants.  The current captures show `B` as the largest raw sink and `D` as the
most over-amplified normalized victim, so the next live order is:

1. `d-victim-electrical`
2. `frontier-dclk-hybrid`
3. `bd-victim-electrical`
4. `b-victim-electrical`
5. `frontier-asymmetric`
6. `frontier-bclk-hybrid`
7. `frontier-bdclk-hybrid`
8. `ctrlrgb-dclk-frontier` if the pure electrical sweeps stay inconclusive but
   the receiver still points at a fast direct-Pi shape,
9. `ctrlrgb-bdclk-frontier` only if the narrower `ctrlrgb-dclk-frontier` cross-
   term is flat and the strongest remaining story is still combined `B` plus
   `D` victim pressure.

The harness can now stage that ordered ladder in one sweep:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile-seq promotion-ladder \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Expanded form, if the alias ever needs to be inspected explicitly:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile-seq d-victim-electrical,frontier-dclk-hybrid,bd-victim-electrical,b-victim-electrical,frontier-asymmetric,frontier-bclk-hybrid,frontier-bdclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Suggested commands once Logic is available:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile d-victim-electrical \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile frontier-dclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile bd-victim-electrical \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Combined control-tail plus `D/CLK` follow-up only after the pure electrical
sweeps stay inconclusive:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile ctrlrgb-dclk-frontier \
  --pad-profile frontier-dclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Combined control-tail plus `B/D/CLK` follow-up only if the narrower combined
`D/CLK` sweep stays flat:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile ctrlrgb-bdclk-frontier \
  --pad-profile frontier-bdclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Raw-count `B` victim follow-up:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --pad-profile b-victim-electrical \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

CLK-asymmetric follow-up once the victim-only sweeps are flat:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-asymmetric \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Combined `D/CLK` hybrid follow-up before reopening the raw-count `B` hybrid:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-dclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Combined `B/CLK` hybrid follow-up:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-bclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

If the victim sweeps stay flat, keep the receiver-first promotion order strict:

1. conservative baseline:
   `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-allslow-lat2-clknop-regcount-dwell1`
2. speed frontier:
   `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-lat2-regcount-dwell1`
3. gray-clean fast branch, if the speed frontier fails receiver-side:
   `state32-dsramcache-copy11plane-clkout-addrsetupnop8-seedoe-copydelay5-splithead1-clkfast-directctrl-lat2-regcount-dwell1`

## Closed Branches

Do not reopen generic micro-scheduling work on already-measured branches unless
a real receiver shows a deterministic logic error that the current captures
missed.  These are closed as promotion paths for now:

- `addrprime` and `addrprime+rgbsetup1`: archived under
  `archive/failed-experiments-20260430/` and guarded by the static audit.
- `phase-graycode-redguard`: useful as a stress variant, but it did not beat
  plain `phase-graycode` on the low-threshold margin gate.
- `phase-redstagger`: retained as a negative control, not a promotion content
  policy. A fresh offline replay across the saved full-bundle captures keeps
  that demotion grounded: `phase-graycode` and `phase-graycode-redguard` both
  still pass at `1.8 V`, while `phase-redstagger` alone fails at the same
  threshold with `10544` chatter rows and `359022` in-row address edges.
- new row-loop or boundary workers: defer until the electrical victim sweeps
  and receiver-path validation stop explaining the failures.

Only if those electrical sweeps stay flat or a real receiver implicates the
LAT/OE handoff, run the blank-window frontier:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile blankwindow-frontier \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

If that still points at blanked-tail coupling rather than plain LAT/OE width,
run the control-tail RGB blanking frontier:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile ctrlrgb-frontier \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

## Useful Suite Entry Points

Promotion-order receiver check:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile direct-pi-promotion \
  --sample-rate 250000000 \
  --channels 0,1,2,3,4,5,6
```

Receiver/SI matrix including the conservative baseline:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile promotion \
  --sample-rate 250000000 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Combined `B/D/CLK` hybrid follow-up once the victim-only sweeps are flat:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  --profile fast-si \
  --pad-profile frontier-bdclk-hybrid \
  --thresholds 1.8,1.2 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Blanked-LAT/OE software follow-up only after the electrical sweeps stay flat:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile blankwindow-frontier \
  --sample-rate 250000000 \
  --threshold 1.2 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Control-tail RGB blanking follow-up once `blankwindow-frontier` stops moving:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile ctrlrgb-frontier \
  --sample-rate 250000000 \
  --threshold 1.8 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

## 2026-04-30 Background Research Synthesis

External public implementations and docs mostly reinforce the current branch
direction instead of suggesting a different core architecture.

What the outside world consistently does:

- HUB75 stacks still reduce to the same physical contract: six concurrent color
  shift chains plus row address, LAT and OE, with color depth synthesized by
  repeated bitplane refresh rather than by any panel-local framebuffer. The
  Adafruit Protomatter overview states this model plainly and treats
  row/address/shift timing as the whole job.
- Mature drivers on other MCUs push refresh into a dedicated peripheral-backed
  path and then fight memory pressure, not pixel math. SmartMatrix describes
  DMA-backed background refresh; the ESP32 DMA library explicitly calls SRAM
  the price paid for high refresh; the newer `esp-hub75` work advertises a
  zero-copy framebuffer for the same reason.
- Pi-specific public projects have already split into two distinct camps:
  Adafruit's Pi 5 stack goes through RP1 PIO userspace access, while
  `rpi-gpu-hub75-matrix` uses BCM2712-side GPIO/GPU generation and double
  buffering. That means there is no single de-facto Pi 5 path to imitate, and
  the current RP1-core transport-worker route remains a valid differentiated
  architecture.
- Official Raspberry Pi documentation says RP1 contains two Cortex-M3 cores,
  an 8-channel DMA controller, and only 64 kB of shared SRAM. That memory
  budget matches the branch's decision to treat whole-frame residency as the
  exceptional case and row-plane publication as the stable planning unit.
- Linux kernel mmap/ring-buffer docs keep converging on the same pattern the
  branch is already sketching: a metadata page up front, explicit producer /
  consumer publication points, and sub-buffer style ownership rather than
  hidden overwrite semantics.

What this should change locally:

- Keep `STATE32` as the direct-Pi tuning/default route. It matches the public
  pattern of spending memory to remove hot-loop control expansion, and current
  measurements already show that software scheduling has been pushed far enough
  that receiver margin dominates.
- Keep `RGB6_PACKED` and `RGB6_BYTE` as the bandwidth-reduction route for the
  eventual RP1-resident worker, not as the immediate direct-Pi promotion path.
  External DMA-focused libraries reach their wins by reducing transfer volume
  and letting dedicated hardware expand timing locally, which is much closer to
  the planned RP1 worker than to the current AP-driven direct-Pi path.
- Promote "row-plane blocks plus metadata page" from an implementation detail
  to the intended stable export shape. The current header already behaves like a
  meta-page; the next widening step should look like fixed-size plane blocks in
  a published ring, not a larger opaque frame blob.
- Treat latch blanking as a future policy knob, but keep it out of the kernel
  ABI until the receiver/electrical sweeps stop explaining failures. Public
  HUB75 libraries often expose blanking and brightness shaping, but that only
  becomes worth freezing here once the branch is no longer mostly SI-limited.
- Keep gamma / CIE correction in userspace tooling, not in this transport UAPI.
  Public stacks commonly offer perceptual correction, but they do so as a
  rendering policy layered above the transport buffer; that matches the current
  "pack RGB888 input, do not own rendering policy" direction.

What not to spend time on yet:

- Do not pivot the branch toward a generic Linux display pipeline or dma-buf
  export just because those mechanisms exist. They become relevant only once a
  real RP1-side DMA or display consumer exists; today the sharper problem is
  still publication shape plus receiver margin.
- Do not assume public Pi 5 PIO code is a drop-in architectural template. The
  Adafruit path depends on `/dev/pio*` userspace access, while this branch is
  explicitly trying to reserve RP1-local execution and SRAM publication.
- Do not overfit to panel-generic software features such as more pixel mappers,
  more multiplexing types, or panel-init sequences until the branch needs to
  support hardware beyond the current Adafruit-HAT-style measured topology.

The main synthesis is simple: public implementations agree that the scarce
resource is transport/memory bandwidth around the scan engine, not the RGB
packing math itself. For this branch that means the right next abstractions are
row-plane publication, stable producer/consumer metadata, and receiver-path
validation, not another round of generic micro-scheduling variants.

## 2026-04-30 External refresh: what narrows the next branch moves

This pass pulled in newer public RP1/Pi 5 material plus the most relevant
public HUB75 stacks. The useful result is not "more ideas"; it is a tighter
filter on which ideas are still worth branch time.

### 1. Host control-plane latency is a hard architectural constraint on Pi 5

Raspberry Pi's December 17, 2024 PIOLib write-up makes one point unusually
clear: on Pi 5, most PIO control operations go through RP1 firmware and take at
least `10 us`, while the directly reachable path is basically FIFO-style data
movement rather than rich host-side register twiddling. The RP1 peripherals
document says the host<->RP1 PCIe hop alone is typically about `1 us`, and
explicitly warns that read/write latency matters for timely GPIO sequences.

What that means locally:

- the branch is right to keep Linux in the publication/transport role,
- RP1-local execution should continue to own the hot `CLK/LAT/OE` loop,
- and any tempting "just drive more of this from host-side PIO calls" direction
  should be treated as architecturally wrong, not merely suboptimal.

### 2. Public Pi-era HUB75 stacks still treat topology as runtime data

hzeller's mature Raspberry Pi matrix stack and SmartMatrix both keep panel
topology explicit at runtime:

- hzeller exposes row-address types, multiplexing families, panel init types,
  slowdown, and chain/parallel topology as separate knobs,
- SmartMatrix exposes panel scan family and stacking/topology choices instead
  of burying those assumptions in one worker shape.

That matches the local ABI direction better than a worker-name explosion.

What should survive into any future stable UAPI:

- row-address family / multiplex metadata,
- panel count / chain length / lane count,
- and, if needed later, panel-init or quirk descriptors.

What should *not* be the long-term interface:

- another growing pile of worker-specific scheduling verbs whose only purpose
  is to encode one measured panel family's row loop.

### 3. External experience says electrical margin still outranks scheduler churn

The outside evidence keeps landing on the same failure modes the branch is
already seeing:

- hzeller documents that some panels need extra GPIO slowdown, shorter cables,
  and proper level shifting, especially when the panel input side is `74HC245`
  instead of `74HCT245` or `74AHCT245`,
- SmartMatrix recommends `5 V` level shifting as the baseline expectation,
- TI's current SN74AHCT245 product page still makes the key reason explicit:
  TTL-compatible inputs at `4.5..5.5 V`,
- TI logic guidance still points to source-side series damping, roughly
  `22..50 ohm`, as the first normal overshoot/ringing fix near the driver.

That combination strengthens the branch's current receiver-first order:

1. exhaust the bounded RP1 pad-policy sweeps,
2. validate through a known-good `HCT/AHCT` translated path,
3. only then spend hardware effort on source damping,
4. and only reopen software timing work if the translated path still points
   back at row-boundary semantics.

### 4. Latch blanking is real, but it is still a later-stage policy knob here

The ESP32 DMA HUB75 stack exposes latch blanking directly and documents the
tradeoff clearly: more blanking can help panel behavior but reduces brightness.
That lines up with the local `blankwindow` / hold-family experiments, but it
also suggests a discipline:

- blanking is a legitimate future runtime knob,
- however it should not be frozen into the kernel-facing ABI until the branch
  proves that receiver/electrical work has stopped explaining most failures.

In other words, blanking is worth tuning, but still not worth *stabilizing* as
API policy ahead of topology and publication semantics.

### Net result

The new external pass makes four branch-level calls sharper:

- keep `STATE32` as the direct-Pi/default tuning route,
- keep the RP1-resident worker path focused on compact transport plus local
  timing expansion,
- spend the next real bench cycles on receiver-path validation and electrical
  shaping rather than new host-side loop families,
- and if the ABI grows, grow it around topology and publication metadata first,
  not around more scheduler-local worker variants.

Relevant sources:

- [RP1 peripherals: GPIO pads and RIO latency](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [PIOLib: A userspace library for PIO control](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)
- [Adafruit Pi 5 PioMatter README](https://github.com/adafruit/Adafruit_Blinka_Raspberry_Pi5_Piomatter)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [pixelmatix/SmartMatrix README](https://github.com/pixelmatix/SmartMatrix)
- [TI SN74AHCT245 product page](https://www.ti.com/product/SN74AHCT245)
- [TI guidance on source-side damping for ringing](https://e2e.ti.com/support/logic-group/logic/f/logic-forum/1436619/sn74lvc3g17-signal-ringing-after-long-trace)

## 2026-04-30 External synthesis: what the RP1 fabric and public stacks imply next

This pass was less about "find another clever worker loop" and more about
which constraints are now strong enough to shape the branch structure.

### 1. The current row-plane alignment direction is not cosmetic, it matches RP1 fabric

The RP1 peripherals document makes two details unusually relevant here:

- the interconnect is dimensioned so that naturally aligned `256B` bursts map
  cleanly onto PCIe Max Payload traffic,
- and RP1 exposes the shared SRAM to the AP through BAR2 while internal bus
  masters can also access that SRAM directly.

That materially strengthens the current `words_per_row_plane_aligned` /
`bytes_per_row_plane_aligned` metadata:

- row-plane publication is the right granularity for any future SRAM ring or
  descriptor list,
- `256B` transport stride should stay a first-class field in the ABI even if
  the logical packed payload remains dense,
- and any future RP1-side DMA consumer should be fed naturally aligned blocks
  rather than a "whole frame blob" abstraction that ignores the bus shape.

In other words, the branch should keep thinking in "publish aligned row-plane
blocks" rather than "publish one giant frame and let the worker carve it up".

### 2. The branch is already converging on the same split used by successful HUB75 stacks

The public stacks differ in peripherals, but they converge on one structural
idea:

- Adafruit Protomatter assumes atomic GPIO set/clear and a dedicated refresh
  engine,
- SmartMatrix pushes refresh through DMA/peripheral machinery that runs in the
  background,
- Pico/RP2040 HUB75 projects split rendering from scanout, often with one core
  or one subsystem dedicated to the deterministic output path,
- hzeller's Pi stack treats panel refresh as the dominant real-time job and
  warns that heavy host-side work interferes with visual stability.

That is effectively the same architecture this branch is moving toward:

- Linux/userspace: render and publish packed rows/planes,
- RP1 worker: own deterministic `CLK/LAT/OE` timing,
- transport contract: compact metadata plus scan-order-ready payloads.

That convergence is useful because it means the current branch direction is not
idiosyncratic; it matches what other working HUB75 systems eventually discover.

### 3. RP1 PIO remains useful evidence, but not the right default runtime for this branch

The December 17, 2024 PIOLib write-up is still the sharpest official warning:
most host-mediated PIO control operations cost at least `10 us`, and the only
host-reachable fast path is essentially FIFO-style data movement. That makes
PIO on Pi 5 a good fit for "configure once, then stream", but a poor fit for a
host-driven HUB75 control loop that would need frequent fine-grained state
changes.

Public RP1 PIO work such as the DSHOT project is still informative because it
shows RP1-local engines can keep generating waveforms while the main CPU is
busy. But it is not a reason to pivot the HUB75 branch back toward a PIO-first
runtime:

- HUB75 wants broad GPIO fanout plus row-address/LAT/OE choreography,
- the branch already has a direct-RIO worker path that matches those needs
  better,
- and RP1 only has one PIO block with four state machines, which is a scarce
  shared resource compared with the more explicit "worker owns RIO timing"
  model.

So the practical reading is: keep learning from PIO examples, but do not let
them pull the stable runtime away from the SRAM plus local-worker plus RIO
architecture.

### 4. If the ABI grows past double buffering, follow existing kernel SPSC patterns

The local queued ABI is already phrased as an SPSC publication contract, and
the in-tree `af_xdp` docs are a good precedent for what "grow this carefully"
should mean:

- head/tail ownership stays explicit,
- rings stay power-of-two sized,
- the producer publishes records by filling payload first and then advancing a
  producer index,
- the consumer retires records by finishing consumption first and then
  advancing a consumer index.

That suggests a cleaner future expansion path than adding more bespoke ioctls:

- keep the current `slot_count = 2` path for now,
- if wider queueing becomes necessary, promote it to an explicit power-of-two
  ring with producer/consumer index rules that look like the existing header
  contract,
- and avoid a design where seqnums imply ownership but slot reuse rules remain
  ambiguous.

The current header fields are already close to that destination, which is a
good sign. The main thing not to do is grow into an ad hoc "multi-slot but not
really ring-shaped" middle state.

### 5. A future host-memory DMA path now has a clearer trigger condition

The kernel DMA docs plus the RP1 BAR/SRAM layout sharpen one architectural
boundary:

- today, shared SRAM is the right prototype rendezvous because it is simple,
  bounded, and visibly reachable from both sides,
- but once there is a real RP1 DMA-side consumer, the next transport step
  should probably be a coherent host-memory ring allocated with the DMA API,
  not an ever more elaborate reuse of the `64 KiB` SRAM window.

Why that matters:

- `dma_alloc_coherent()` gives a proper DMA-visible buffer with alignment
  guarantees,
- the kernel memory-barrier rules already define the ordering between writing a
  coherent buffer and then kicking an MMIO engine,
- and that is a much more standard long-term substrate than treating shared
  SRAM as the only durable frame queue.

So the branch should treat shared SRAM as the right near-term publication
scratchpad, but not silently assume it must also be the final large-depth frame
queue mechanism.

### Net result

This research narrows the branch choices more than it broadens them:

- keep the stable abstraction centered on aligned row-plane publication,
- keep the runtime split between Linux-side packing and RP1-local scanout,
- keep direct RIO as the default timing engine instead of drifting toward
  host-mediated PIO control,
- keep queued mode SPSC and power-of-two if it ever grows wider than two
  slots,
- and reserve "host coherent DMA ring" as the next transport step only when an
  actual RP1 DMA consumer exists.

Useful references for this pass:

- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [PIOLib announcement and latency notes](https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/)
- [Adafruit Protomatter README](https://github.com/adafruit/Adafruit_Protomatter)
- [JuPfu HUB75 LVGL README](https://github.com/JuPfu/hub75_lvgl)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [pixelmatix/SmartMatrix README](https://github.com/pixelmatix/SmartMatrix)
- [Marian-Vittek RP1 DSHOT PIO README](https://github.com/Marian-Vittek/raspberry-pi-dshot-pio)
- [G33KatWork RP1 reverse-engineering README](https://github.com/G33KatWork/RP1-Reverse-Engineering)

## 2026-04-30 New active hypothesis: control-tail blanking plus delayed OE enable

One bounded software-only cross-term was still missing from the staged
frontier:

- `blankwindow-frontier` already tests whether plain `oeenable1` or
  `oeenable2` helps the fast `2761` worker by itself,
- `ctrlrgb-frontier` already tests whether clearing stale RGB during the
  blanked control tail helps, with either wider blank lead or longer blank
  hold,
- but nothing in the queue yet asks whether the receiver wants both at once:
  suppress stale RGB during blanking, then delay visible-row enable slightly
  before the dwell body starts.

That is a different settle-time story than `blanklead*` or `blankhold*`. It
keeps the proven row body untouched and only changes what the receiver sees
immediately after OE is released.

The staged candidates for that question are:

- `ctrlrgbblank-oeenable1`
- `ctrlrgbblank-oeenable2`

They are now wired through:

- `rp1_hub75_measure_suite.py --profile ctrlrgb-oeenable-frontier`
- `rp1_hub75_si_matrix.py --profile ctrlrgb-oeenable-frontier`

Suggested bench command once Logic is available:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_measure_suite.py \
  OUTDIR \
  --profile ctrlrgb-oeenable-frontier \
  --sample-rate 250000000 \
  --threshold 1.8 \
  --channels 0,1,2,3,4,5,6 \
  --remote-env RP1_HUB75_SEED_STATE32_PATTERN=phase-graycode
```

Promotion rule:

- if `ctrlrgbblank-oeenable1` or `ctrlrgbblank-oeenable2` materially lowers
  chatter versus both plain `oeenable*` and plain `ctrlrgbblank` without
  disturbing exact `64/64/64`, promote it as the next software-side direct-Pi
  frontier,
- if the combined family is flat, that closes the remaining pure software
  settle-time cross-term and strengthens the case for spending the next budget
  on pad-policy, connector, or translated-receiver validation instead.

## 2026-04-30 Offline capture synthesis: content sensitivity is now a first-class bench axis

Fresh rereads of the saved local Saleae artifacts sharpen the split between the
current fast branches:

- the RGB6 `dwell213` refill worker still holds the direct-Pi speed target at
  about `1202` aggregate FPS with exact `64/64/64`, but both the patterned and
  solid-black captures keep the same collapsed setup margin:
  `min_addr_to_first_clk_ns=4.0`,
- forcing RGB black on that worker collapses most in-row "address chatter"
  (`3732` chatter rows and `58136` in-row address edges down to `442` and
  `960`), which is strong evidence that most of the remaining `B/D` activity is
  coupling-driven rather than deterministic row-address motion,
- but the unchanged `4 ns` minimum address setup means the branch is still not
  credible as a direct-in-Pi promotion candidate on this bench,
- the pre-expanded copyframe `preclk1` worker is a different shape: it stays
  much faster at about `4209` aggregate FPS and keeps believable setup
  (`min_addr_to_first_clk_ns=104.0`), and the solid-black plus `3.3 V`
  threshold captures both pass strict control,
- its gray-pattern failure is therefore better explained as content-coupled
  victim sensitivity than as row-boundary timing collapse.

Immediate consequence:

- do not spend more worker-scheduling budget trying to "save" the RGB6
  `dwell213` branch for direct-Pi promotion unless a new capture first proves
  the setup margin is materially above `4 ns`,
- treat the pre-expanded copyframe path as the highest-value remaining speed
  frontier once live Logic capture is available again, because it already keeps
  believable setup margin at `>4 kHz` aggregate and only needs a tighter answer
  on content sensitivity.

The local harness now supports that content-sensitive question directly:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1 \
  --seed-profile state32-graycode-vs-black \
  --thresholds 3.3,1.8 \
  --channel-set full=0,1,2,3,4,5,6
```

That sweep keeps the candidate fixed and answers the most useful next question
with one command: whether the same pre-expanded fast path that already passes on
black stays acceptably quiet on `phase-graycode`, or whether its remaining gap
is fundamentally content-shaped and needs panel-side / connector-side SI work
rather than another software timing edit.

Current capture blocker:

- live Logic automation is still unavailable on this host:
  `saleae_automation=DOWN port=10430`,
  `logic_app_candidates=none`,
  `detail=No Logic 2 app found in common local install paths`.
- Until that changes, treat saved capture analysis plus harness staging as the
  only honest progress bar; do not claim fresh direct-Pi evidence without a new
  Saleae export.

## 2026-04-30 External synthesis: blank-window work is justified, but only as the last software lever

The new outside read lines up unusually cleanly with the current local
frontier:

- Raspberry Pi's current GPIO pad documentation explicitly warns about
  simultaneous switching output limits and ties them to PCB quality,
  decoupling, load, and other board-level factors outside software control,
- the RP1 peripherals document confirms that the relevant pads expose exactly
  the controls this branch is already sweeping: drive strength and slew-rate
  limiting,
- mature HUB75 stacks on other MCUs still call out OE blanking around LAT as a
  real anti-ghosting lever, but describe it as a brightness trade rather than
  a free timing win,
- and the better-documented "latched" designs go one step further and
  explicitly block `CLK` while the new row address is presented under `LAT`.

That combination sharpens the meaning of the local `blanklead*`,
`oeenable*`, and `ctrlrgbblank*` families.

### 1. Pad-policy sweeps should be read as SSO management, not "more drive fixes timing"

The official Pi/RP1 docs make the electrical point more clearly than most
community material:

- higher configured drive is about meeting output specs under load, not about a
  current limit or guaranteed signal improvement,
- and simultaneous edge switching is explicitly called out as board- and
  decoupling-sensitive.

For this branch that means:

- the asymmetric direct-Pi pad profiles are conceptually correct,
- the right default bias remains "keep address victims gentle, accelerate only
  the edge that buys visible setup margin", especially `CLK`,
- and a flat result from those asymmetric sweeps is stronger evidence for a
  physical-path ceiling than for a missing worker instruction shuffle.

### 2. The blank-window frontier is the last grounded software timing probe

External HUB75 implementations repeatedly describe the same mechanism:

- blank outputs before and around `LAT`,
- let the row-address handoff happen while LEDs are dark,
- accept the corresponding brightness loss if the panel needs it.

That is almost exactly what the local `blanklead1` / `blanklead2` probes are
testing on top of the already-proven `rowpad1+addrsetup12` worker. So the
current local priority is well chosen:

1. finish the asymmetric pad-policy sweeps on plain `rowpad1+addrsetup12`,
2. if they stay flat, run `blanklead1` and `blanklead2` before reopening any
   unrelated row-loop ideas,
3. treat `oeenable*` as secondary evidence for receiver settle-time only.

If `blanklead*` fails to move the full-channel low-threshold gate, the honest
reading is not "needs another scheduler family". It is that software-only
blank-window control has probably reached its useful limit on this wiring path.

### 3. If software blanking fails, the next hardware idea should be clock-gated row latching

One especially relevant public design pattern is the explicit gating of `CLK`
while `LAT` is high and the new row address is being presented. That matters
because it turns the current local suspicion into a concrete hardware next
step:

- if the branch keeps seeing exact in-row clocks but bundle-sensitive
  row-boundary chatter,
- and if `blanklead*` plus asymmetric pad profiles do not materially change the
  outcome,
- then the next experimental tier should be a tiny external latch / clock-gate
  path near the panel input, not another round of software micro-scheduling.

That hardware step would test the same underlying hypothesis as the current
software work, but with stronger isolation: the row-address handoff would no
longer share a live pixel clock path at all while `LAT` is asserted.

### 4. Promotion should be judged through a translated, short-cable path before more worker churn

The Pi HUB75 ecosystem still converges on the same practical warnings:

- short cables matter,
- `74HCT245` / `74AHCT245` style translated inputs matter,
- plain `74HC245` input stages are a known source of 3.3 V margin trouble,
- and when a faster host outruns the panel, "slow the GPIO edge path down" is a
  normal workaround, not an embarrassment.

That fits the branch's current state almost too well. The software path is
already exact enough that the next promotion question should be:

- does the current `2761` frontier survive a known-good translated connector or
  real receiver path,

not:

- can one more row-loop or copy-loop variation paper over the same electrical
  path from the source side.

### Net result

The research tightens the next-work order instead of broadening it:

- keep `rowpad1+addrsetup12` plus `phase-graycode` as the main fast frontier,
- keep asymmetric pad-policy sweeps ahead of new worker variants,
- keep `blanklead1` / `blanklead2` as the last justified software timing
  probes,
- and if those all stay flat, move directly to translated-path / connector-side
  validation or a small clock-gated latch experiment.

Useful references for this pass:

- [Raspberry Pi GPIO pad control docs](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
- [RP1 peripherals PDF](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [hzeller/rpi-rgb-led-matrix README](https://github.com/hzeller/rpi-rgb-led-matrix)
- [ESP32 HUB75 DMA README](https://github.com/Tonio5978/ESP32-HUB75-MatrixPanel-I2S-DMA)
- [hub75_framebuffer latched docs](https://docs.rs/hub75-framebuffer/latest/hub75_framebuffer/latched/index.html)

## 2026-04-30 External refresh: direct-Pi physical validation ladder

The active branch no longer needs another generic timing family to answer the
main promotion question. The remaining uncertainty is whether the fast `2574`
and `2761` workers survive a receiver path that is realistic for a Pi-driven
panel and not artificially harsh in the same way as the full-header probe
bundle.

Current outside references tighten that ladder:

- Raspberry Pi's current pad-control documentation still warns explicitly about
  simultaneous switching output limits and board/load dependence, so stronger
  drive is still a trade rather than a free margin gain.
- TI's current logic pages still make the `HC` versus `AHCT` split unusually
  relevant here: `SN74HC245` remains a CMOS-input part, while
  `SN74AHCT245` remains a TTL-input part.
- TI's current guidance on LVCMOS ringing still matches the branch's hardware
  suspicion: small source-series resistance near the driver is the normal first
  damping move, not another software reschedule.

Practical implication:

- the next direct-Pi gate should favor a short-cable translated receiver path
  using `74HCT245` / `74AHCT245`-class inputs before spending more time trying
  to "win" against a harsher unbuffered or `HC`-threshold path,
- a plain `74HC245`-class input should be treated as a stricter negative test,
  not as the default promotion target for raw `3.3 V` signaling,
- and if the fast branch is close but still rings, the next hardware lever is a
  small source resistor on `CLK`, then `LAT/OE`, before touching the address
  bundle.

Recommended physical order for the next promotion pass:

1. Keep the software candidate fixed at the plain `2761`
   `rowpad1+addrsetup12` worker and validate it through a short translated
   receiver path first.
2. If that translated path passes, promote the branch even if the harsh
   full-header Saleae bundle still shows some low-threshold victim sensitivity.
3. If the translated path is close but not yet clean, try source damping on
   `CLK` first with roughly `22-33 ohm` placed at the Pi side.
4. Only if `CLK` damping helps partially should the same experiment extend to
   `LAT` and `OE`.
5. Only after those steps stay flat should the next hardware experiment become
   a small clock-gated latch stage that blocks `CLK` while `LAT` is asserted
   and row address changes.

Why this order is now stronger than another worker branch:

- the active captures already keep exact `64/64/64` row clocks and no
  first-CLK ordering faults,
- the residual failures remain content- and victim-shaped instead of looking
  like a generic scheduler collapse,
- and the current official pad and logic references both point toward receiver
  thresholding plus transmission-line behavior as the most likely remaining
  ceiling.

Promotion reading rule:

- if `2761` passes through `HCT/AHCT` translation or with only modest `CLK`
  damping, treat that as evidence that the direct-Pi timing engine is already
  good enough,
- if it fails even there, keep the software frozen and move the next budget to
  physical-path isolation rather than reopening copy-loop or row-loop churn.
