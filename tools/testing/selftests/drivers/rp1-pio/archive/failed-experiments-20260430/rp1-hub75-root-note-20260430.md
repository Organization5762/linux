# Direct-RIO HUB75 Experiment Log

This root note is the lightweight entrypoint for ongoing HUB75 tuning work.
The actively maintained tuning snapshot remains:

- `tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md`

## 2026-04-30 Status

- Live Saleae automation is currently blocked on this host:
  `saleae_automation=DOWN port=10430`,
  `logic_app_candidates=none`,
  `detail=No Logic 2 app found in common local install paths`.
- The saved logic-analyzer captures still support one useful split:
  the RGB6 `dwell213` branch meets the `~1200` aggregate-FPS target but keeps an
  implausibly small `min_addr_to_first_clk_ns=4.0`, while the pre-expanded
  copyframe `preclk1` branch keeps `min_addr_to_first_clk_ns=104.0` and only
  fails under content-shaped chatter.
- Solid-black capture remains the fastest way to separate real row-address
  motion from RGB-coupled victim activity:
  the RGB6 `dwell213` captures drop from `3732` chatter rows / `58136`
  in-row address edges on pattern data to `442` / `960` on black, without any
  improvement in the underlying `4 ns` setup margin.
- The next high-value analyzer run, once Logic 2 is back, should keep the
  candidate fixed and sweep content explicitly on the pre-expanded path:

```bash
python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_si_matrix.py \
  OUTDIR \
  state32-copyframe-fastpad-rowloop-dwell1-addr2slow-clk2slow-latoe2slow-lat2-addrnop8-rgbsetclr-preclk1 \
  --seed-profile state32-graycode-vs-black \
  --thresholds 3.3,1.8 \
  --channel-set full=0,1,2,3,4,5,6
```

## Current Direction

- Do not spend more software timing work on the RGB6 `dwell213` branch for
  direct-in-Pi promotion unless a fresh capture proves the address setup margin
  is materially above `4 ns`.
- Treat the pre-expanded copyframe `preclk1` path as the remaining speed
  frontier with believable setup margin, and use the analyzer to answer whether
  its failure mode is really content-coupled instead of reopening generic
  row-boundary scheduling edits.

## New Hypothesis

- A new software-side branch is now queued around the faster
  `rowpad1+addrsetup12` direct-control path: clear RGB during the blanked
  control tail and then hold OE blanked slightly longer before the next row
  starts.
- The concrete candidates are:
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold1-lat2-regcount-dwell1`
  and
  `state32-dsramcache-copy11plane-clkout-addrsetupnop12-seedoe-copydelay5-splithead1-clkfast-directctrl-rowpad1-ctrlrgbblank-blankhold2-lat2-regcount-dwell1`.
- Rationale: both `ctrlrgbblank` and `blankhold` already existed separately, so
  this is a low-risk cross-term that changes only the blanked control tail and
  leaves the fast 64-clock row body intact.
- This run only wired and validated the hypothesis offline. The new wrappers
  are now available through `rp1_hub75_run_candidate.sh`,
  `rp1_hub75_measure_suite.py`, and the existing `ctrlrgb-dclk-frontier` /
  `ctrlrgb-bdclk-frontier` SI-matrix profiles.
- Offline verification passed:
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_static_audit.py`
  and
  `python3 tools/testing/selftests/drivers/rp1-pio/rp1_hub75_tool_selftest.py`.
