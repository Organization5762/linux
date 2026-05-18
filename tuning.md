# HUB75 Direct-RIO Tuning Snapshot

This repo-root file is only the short entrypoint.

The active detailed tuning log and ongoing synthesis live at:

- [`/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md`](/Users/lampe/code/linux/tools/testing/selftests/drivers/rp1-pio/HUB75_TUNING.md)

## 2026-04-30 Background research delta

- The external evidence still points at the same remaining boundary as the
  local captures: once row timing is exact, the next failures are usually
  electrical, not scheduler-local.
- RP1 and Raspberry Pi pad docs both frame drive/slew tuning as pad behavior
  under load, not as a free timing fix. They also warn about simultaneous
  switching and capacitive-load effects, which fits the branch's current
  bundle-sensitive low-threshold chatter.
- Public HUB75 stacks consistently treat `OE` blanking around `LAT` as a real
  anti-ghosting lever, but as a brightness trade rather than a free win. That
  keeps `blanklead1` / `blanklead2` as the last grounded software probes.
- Better-isolated designs explicitly block `CLK` while `LAT` is high and the
  row address changes. If the current pad and blank-window sweeps stay flat,
  that is the most credible next hardware experiment, not another row-loop
  family.
- Mature Pi-era panel guidance still converges on the same promotion gate:
  short cable, translated receiver path, and `HCT/AHCT`-class input before
  spending more time trying to "win" against raw `3.3 V` direct drive.
- The practical promotion ladder is now:
  translated receiver validation -> modest `CLK` source damping if needed ->
  `LAT/OE` damping only if `CLK` helps -> small clock-gated latch experiment
  only if the prior steps stay flat.

Sources:

- [RP1 peripherals datasheet](https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf)
- [Raspberry Pi GPIO pad control documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio-pads-control)
- [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix)
- [ESP32 HUB75 DMA latch blanking notes](https://github.com/tidbyt/ESP32-HUB75-MatrixPanel-I2S-DMA)
- [hub75-framebuffer latched timing notes](https://docs.rs/hub75-framebuffer/latest/hub75_framebuffer/latched/index.html)
- [Batsocks BCM timing overview](https://www.batsocks.co.uk/readme/p_art_bcm.htm)
