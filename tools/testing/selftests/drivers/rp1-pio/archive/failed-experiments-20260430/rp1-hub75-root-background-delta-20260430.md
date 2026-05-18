# HUB75 Direct-RIO Tuning Snapshot

This repo-root file is only the short entrypoint.

The active detailed tuning log and ongoing synthesis live at:

- [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md)

## 2026-04-30 Background research delta

- The external evidence still points at the same remaining boundary as the
  local captures: once row timing is exact, the next failures are usually
  electrical, not scheduler-local.
- Official Raspberry Pi and RP1 pad docs explicitly frame drive/slew tuning as
  pad-behavior control under load and warn about simultaneous switching output
  limits. That matches the branch's asymmetric pad-profile strategy.
- Public HUB75 stacks consistently treat OE blanking around `LAT` as a real
  anti-ghosting lever, but as a brightness trade rather than a free win. That
  keeps `blanklead1` / `blanklead2` as the last grounded software probes.
- Better-isolated designs explicitly block `CLK` while `LAT` is high and the
  row address changes. If the current pad and blank-window sweeps stay flat,
  that is the most credible next hardware experiment, not another row-loop
  family.
- The practical promotion gate should now be a short-cable translated receiver
  path (`HCT/AHCT`-class input) or real panel validation before more worker
  churn.
- If that translated path is close but still marginal, the first physical
  follow-up should be modest source damping on `CLK` before touching `LAT/OE`
  or reopening software timing families.
