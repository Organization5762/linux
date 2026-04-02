# RP1 Benchmarks

This directory contains user-space benchmarks for the Pi 5 RP1 PIO stack plus a small runner that compares baseline and optimized modes.

## Build

Run this on the Raspberry Pi 5:

```sh
make -C tools/pio
make -C tools/pwm
```

`tools/pio/Makefile` builds:

- `rp1_pio_dma_bench`
- `rp1_pio_dma_sweep`
- `rp1_pio_mailbox_bench`
- `rp1_pio_mailbox_ping`
- `rp1_pio_stream_write_bench`
- `rp1_pio_xfer_batch_bench`

`tools/pwm/Makefile` builds:

- `rp1_pio_pwm_sysfs_bench`

## DMA Throughput

Compare the runtime-selectable `rp1_pio` DMA modes:

```sh
python3 tools/pio/rp1_benchmark_suite.py dma --json /tmp/rp1-dma.json
```

The runner reloads `rp1_pio` between modes, measures several samples per mode,
and prints a summary table. If the module exports extra DMA parameters such as
`tx_use_sram`, `tx_use_cyclic`, `tx_use_user_pages`,
`tx_cache_user_pages`, `tx_skip_cpu_sync`, or `tx_reuse_desc`,
the suite adds those comparison modes
automatically.

For kernels that export `tx_min_buf_count`, the DMA matrix includes:

- `baseline`: no alignment, no SRAM, no cyclic DMA, no direct user-pages DMA, minimum TX ring depth forced to `1`
- `buffered`: same as baseline, but with `tx_min_buf_count=4`
- `aligned`: buffered plus 128-bit TX descriptor alignment
- `sram`: aligned plus RP1 SRAM-backed TX buffers
- `cyclic`: aligned plus cyclic DMA
- `userpages`: aligned plus direct DMA from pinned userspace pages
- `userpages_nocache`: same as `userpages`, but disables the user-page cache
- `userpages_nosync`: `userpages` plus skipped post-TX CPU sync on cached mappings
- `userpages_reuse`: `userpages` plus cached DMA descriptor reuse
- `userpages_reuse_nosync`: `userpages_reuse` plus skipped post-TX CPU sync

Useful knobs:

- `--samples 5`
- `--xfer-size 131072`
- `--data-bytes 8388608`
- `--rp1-pio-module /path/to/rp1-pio.ko`

For live in-place tuning on a kernel that already has `rp1_pio` loaded, use
the single-process sweep tool instead of spawning a fresh `libpio` benchmark
process per mode:

```sh
sudo ./tools/pio/rp1_pio_dma_sweep 200000000 32 65532 1 1 4194304 3
sudo ./tools/pio/rp1_pio_dma_sweep 200000000 1 65532 1 1 4194304 3
```

It reuses one client and one state machine across the entire mode matrix,
rewrites the `rp1_pio` sysfs parameters between cases, and prints both a
summary table and per-mode JSON objects.

`rp1_pio_dma_bench` also accepts an optional final `dmactrl` argument to
override the TX state machine DMA control word after `pio_sm_config_xfer()`.
That is useful for A/B testing FIFO threshold changes without rebuilding the
kernel:

```sh
./tools/pio/rp1_pio_dma_bench 200000000 1 65532 1 1 4194304 0x80000110
```

To compare the built-in DW AXI DMA driver tuning knobs exposed by this branch,
run the dedicated matrix helper:

```sh
sh tools/pio/rp1_dw_axi_bench_matrix.sh /tmp/rp1-dw-axi.jsonl
```

That keeps the PIO side in a fixed mode, sweeps `mem_burst_len` and
`arwlen_override`, writes newline-delimited JSON, and restores the original DW
AXI parameter values when it exits.

To compare the branch's small-transfer MMIO fast path, run the dedicated MMIO
matrix helper:

```sh
sh tools/pio/rp1_mmio_bench_matrix.sh /tmp/rp1-mmio.jsonl
```

That fixes the general PIO settings to an aligned non-user-pages baseline,
sweeps transfer sizes from `4` to `128` bytes, toggles `tx_use_mmio`, varies
`tx_mmio_max_words`, and reports both bandwidth and transfer-call rate.

For short, single-shot captures on an unstable bench host, use the shell helper
that writes newline-delimited JSON and keeps the whole run local to the Pi:

```sh
env \
  RP1_MAILBOX_MODULE=/home/michael/linux-codex/drivers/mailbox/rp1-mailbox.ko \
  RP1_FW_MODULE=/home/michael/linux-codex/drivers/firmware/rp1-fw.ko \
  RP1_PIO_MODULE=/home/michael/linux-codex/drivers/misc/rp1-pio.ko \
  RP1_PWM_PIO_MODULE=/home/michael/linux-codex/drivers/pwm/pwm-pio-rp1.ko \
  sh tools/pio/rp1_capture_window.sh /tmp/rp1-capture.jsonl
```

For repeated reboot-driven capture on a host that may bounce unexpectedly,
install the boot-time service and let the Pi write a short benchmark burst
automatically after each boot:

```sh
cp tools/pio/rp1_boot_capture.env.example tools/pio/rp1_boot_capture.env
sudo install -m 0644 tools/pio/rp1_boot_capture.service /etc/systemd/system/rp1-boot-capture.service
sudo systemctl daemon-reload
sudo systemctl enable rp1-boot-capture.service
sudo reboot
```

Results land under `/home/michael/rp1-boot-results/` by default. The env file
controls the profile name, DMA mode list, whether to include the `dmactrl` A/B,
and whether to capture the PWM matrix. The boot capture defaults keep the DMA
matrix short, but `DMA_MODES` can be overridden to include
`userpages_nosync`, `userpages_reuse`, and `userpages_reuse_nosync` on kernels
that export those parameters.

To turn a directory of newline-delimited JSON captures into a comparable report,
use the summary helper:

```sh
python3 tools/pio/rp1_capture_summary.py /home/michael/rp1-boot-results --latest 5
```

That prints one row per boot with the measured `baseline`, the fastest DMA mode
seen on that boot, its delta versus baseline, and the mailbox ping numbers,
followed by per-mode medians across the selected captures.

## RP1 Notes

Primary sources:

- RP1 peripherals datasheet:
  `https://datasheets.raspberrypi.com/rp1/rp1-peripherals.pdf`
- PIOLib article:
  `https://www.raspberrypi.com/news/piolib-a-userspace-library-for-pio-control/`
- Raspberry Pi kernel work:
  `https://github.com/raspberrypi/linux/pull/6994`
  `https://github.com/raspberrypi/linux/pull/7190`
- Original throughput discussion:
  `https://github.com/raspberrypi/utils/issues/116`

Relevant hardware facts:

- RP1 PIO is an RP2040-style block: one PIO, four state machines, 32
  instruction slots.
- On Pi 5, most host-side PIO control operations go through RP1 firmware
  mailbox calls. Only the FIFOs are directly reachable from the host through
  DMA.
- RP1's interconnect is 128 bits wide and optimized for 16-beat bursts.
- RP1 exposes 64 KiB of shared SRAM that the DMA engine can access without the
  host-memory PCIe slow path.

Relevant state-machine facts from the RP2040 PIO programmer's model:

- A state machine normally has separate 4-word TX and RX FIFOs, but unidirectional
  flows can join them into a single 8-word FIFO.
- Autopull/autopush can refill or drain the shift registers in the same machine
  cycle that executes an `OUT` or `IN`, unless the FIFO side stalls.
- State machines can synchronize cycle-accurately through shared IRQ flags using
  `IRQ` and `WAIT IRQ`.
- Matching clock dividers can be restarted together to keep multiple state
  machines in lockstep.
- Fractional dividers add jitter; integer dividers are preferable for the
  highest-rate, lowest-jitter streaming workloads.

Kernel implications:

- Mailbox latency matters for setup and control, but steady-state throughput is
  dominated by DMA -> FIFO refill efficiency.
- Favor long DMA bursts and match the PIO FIFO threshold to the negotiated DMA
  burst size.
- Keep TX descriptors 16-byte aligned so the DMA engine can sustain 128-bit
  memory fetches.
- Prefer double-buffered or cyclic TX rings so userspace copying overlaps DMA.
- Prefer RP1 shared SRAM for TX bounce buffers when the working set fits.
- Reserve the RP1 "heavy" DMA channels for PIO where possible.
- Use FIFO join for unidirectional helpers and favor multi-SM batched setup
  paths for lockstep interfaces such as clock-plus-data generators.

Measured effect on `totem1` using the benchmark's `dmactrl` override:

- On the April 2, 2026 rerun with the rebuilt branch `rp1-pio.ko`,
  `out_count=1` and `xfer_size=65532` measured about `45.98 MiB/s`
  with the kernel default and about `45.89 MiB/s` with `0x80000110`.
- On this host, that override no longer improves the single-word consumer case.

Measured effect on `totem1` using the DW AXI matrix helper on the latest `#5`
boot with `PIO_MODE=aligned`:

- `default`
  `mem_burst_len=16 arwlen_override=0`
  `45.531 MiB/s`
- `burst8`
  `mem_burst_len=8 arwlen_override=0`
  `45.525 MiB/s`
- `burst32`
  `mem_burst_len=32 arwlen_override=0`
  `45.542 MiB/s`
- `arw16`
  `mem_burst_len=16 arwlen_override=16`
  `45.534 MiB/s`
- `arw32`
  `mem_burst_len=16 arwlen_override=32`
  `45.530 MiB/s`
- `burst32_arw32`
  `mem_burst_len=32 arwlen_override=32`
  `45.527 MiB/s`

On this host, those built-in DW AXI DMA parameter changes are all within noise;
the current defaults (`mem_burst_len=16`, `arwlen_override=0`) are already in
the best observed band.

Measured effect on `totem1` using the MMIO matrix helper on the latest `#5`
boot:

- `4` byte transfers:
  DMA-only `35892 calls/s`, `0.137 MiB/s`
  MMIO `~80600-80956 calls/s`, `0.307-0.309 MiB/s`
- `8` byte transfers:
  DMA-only `35948 calls/s`, `0.274 MiB/s`
  best MMIO (`tx_mmio_max_words=8`) `85368 calls/s`, `0.651 MiB/s`
- `16` byte transfers:
  DMA-only `37124 calls/s`, `0.566 MiB/s`
  best MMIO (`tx_mmio_max_words=32`) `84768 calls/s`, `1.293 MiB/s`
- `32` byte transfers:
  DMA-only `37028 calls/s`, `1.130 MiB/s`
  best MMIO (`tx_mmio_max_words=16`) `83896 calls/s`, `2.560 MiB/s`
- `64` byte transfers:
  DMA-only `35108 calls/s`, `2.143 MiB/s`
  MMIO with `tx_mmio_max_words=16` or `32` `~41150 calls/s`, `2.512 MiB/s`
- `128` byte transfers:
  DMA-only `34076 calls/s`, `4.160 MiB/s`
  `tx_mmio_max_words=32` regresses to `20932 calls/s`, `2.555 MiB/s`

On this host, the MMIO fast path is a clear win for very small writes up to
`64` bytes, but extending the threshold all the way to `32` words (`128`
bytes) is counterproductive. The current branch's small-transfer sweet spot on
`totem1` is roughly `8` to `16` words.

To compare the scalar tiny-transfer ioctl path against the branch's batched
vector TX ioctl, run:

```sh
sudo ./tools/pio/rp1_pio_xfer_batch_bench
sudo ./tools/pio/rp1_pio_xfer_batch_bench 8 32 1.0 200000000 32 65532 1
```

That benchmark sets up one PIO state machine with raw ioctls, then measures:

- `scalar`: one `PIO_IOC_SM_XFER_DATA32` per fragment
- `batch`: one `PIO_IOC_SM_XFER_DATA32V` for a whole fragment bundle

Measured effect on `totem1` on April 2, 2026 with the rebuilt `rp1-pio.ko`:

- `32`-byte fragments, `16` fragments per call:
  scalar `1.096 MiB/s`
  batch `11.486 MiB/s`
  about `10.5x` faster
- `8`-byte fragments, `32` fragments per call:
  scalar `0.272 MiB/s`
  batch `5.807 MiB/s`
  about `21.3x` faster

On this host, once the large streaming path is already near `48 MB/s`, the new
batch ioctl is the next meaningful latency/throughput lever for fragmented
output workloads.

## PWM Update Rate

Compare the PWM driver modes:

```sh
python3 tools/pio/rp1_benchmark_suite.py pwm --gpio 4 \
  --pwm-module /home/michael/linux-codex/drivers/pwm/pwm-pio-rp1.ko \
  --json /tmp/rp1-pwm.json
```

This removes any existing `pwm-pio` overlay, reloads `pwm_pio_rp1` for each mode, reapplies the overlay, then benchmarks duty-cycle update throughput through sysfs.
If `--chip-path` is omitted, the suite now auto-detects the RP1 PIO PWM
`pwmchip` sysfs node after each overlay reload.

Useful knobs:

- `--samples 5`
- `--period-ns 5000000`
- `--pwm-module /path/to/pwm-pio-rp1.ko`

## Mailbox A/B

Compare a baseline `rp1_fw`/`rp1_mailbox` pair against a patched pair:

```sh
python3 tools/pio/rp1_benchmark_suite.py mailbox \
  --baseline-rp1-fw /tmp/baseline/rp1-fw.ko \
  --patched-rp1-fw drivers/firmware/rp1-fw.ko \
  --baseline-rp1-mailbox /tmp/baseline/rp1-mailbox.ko \
  --patched-rp1-mailbox drivers/mailbox/rp1-mailbox.ko \
  --rp1-pio-module drivers/misc/rp1-pio.ko \
  --json /tmp/rp1-mailbox.json
```

The mailbox suite unloads the RP1 stack, inserts the requested module pair, reloads `rp1_pio`, then measures ioctl round-trip latency with `PIO_IOC_SM_IS_CLAIMED`.

On some Pi images, unloading `rp1_adc` can destabilize module reference counts.
`rp1_pio_mailbox_mode.sh` therefore skips `rp1_adc` unload by default; enable it
only if needed:

```sh
UNLOAD_RP1_ADC=1 tools/pio/rp1_pio_mailbox_mode.sh ...
```

## Notes

- The runner expects to execute on a Pi 5 with passwordless `sudo`.
- It deliberately reloads modules and removes/reapplies the `pwm-pio` overlay. Run it on a bench system, not a production workload.
- It does not restore the previous module/overlay state when it finishes; it leaves the system in the last tested mode.
- Only run one DMA or mailbox benchmark thread at a time. If another process is
  holding `/dev/pio0`, the wrappers now fail fast; you can confirm the device is
  idle with `sudo fuser /dev/pio0`.

## Measured Results

Measured on `totem1` on April 2, 2026 with kernel `6.12.79-v8-16k+`.

### DMA TX throughput

Command shape:

```sh
rp1_pio_dma_bench 200000000 32 65532 0.4 1 4194304
```

Installed-kernel module summary:

- `baseline`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_min_buf_count=1`
  `27.13 MiB/s`
- `buffered`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_min_buf_count=4`
  `27.51 MiB/s`
- `aligned`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_min_buf_count=4`
  `46.10 MiB/s`
- `sram`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=Y tx_min_buf_count=4`
  `43.84 MiB/s`
- `cyclic`
  `tx_align_128b=Y tx_use_cyclic=Y tx_use_sram=N tx_min_buf_count=4`
  `45.53 MiB/s`

Historical rebuilt branch `rp1-pio.ko` summary before the rebuilt boot image
was installed:

- `baseline`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_min_buf_count=1`
  `27.44 MiB/s`
- `buffered`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_min_buf_count=4`
  `27.65 MiB/s`
- `optimized`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_min_buf_count=4`
  `45.89 MiB/s`
- `sram`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=Y tx_use_user_pages=N tx_cache_user_pages=N tx_min_buf_count=4`
  `46.01 MiB/s`
- `cyclic`
  `tx_align_128b=Y tx_use_cyclic=Y tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_min_buf_count=4`
  `45.53 MiB/s`
- `userpages`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `46.08 MiB/s`
- `userpages_nocache`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `46.17 MiB/s`

Current rebuilt branch module rerun on the latest `6.12.79-v8-16k+ #5` boot
on April 2, 2026:

- `baseline`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=1`
  `44.92 MiB/s`
- `buffered`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.56 MiB/s`
- `aligned`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.70 MiB/s`
- `sram`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=Y tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.64 MiB/s`
- `cyclic`
  `tx_align_128b=Y tx_use_cyclic=Y tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.29 MiB/s`
- `userpages`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_skip_cpu_sync=N tx_reuse_desc=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `45.77 MiB/s`
- `userpages_nocache`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `45.72 MiB/s`
- `userpages_nosync`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_skip_cpu_sync=Y tx_reuse_desc=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `45.75 MiB/s`
- `userpages_reuse`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_skip_cpu_sync=N tx_reuse_desc=Y tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `45.80 MiB/s`
- `userpages_reuse_nosync`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_skip_cpu_sync=Y tx_reuse_desc=Y tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `45.61 MiB/s`

Current rebuilt branch booted-image summary from automatic boot capture
(`boot-auto-20260402-022500-...-c3ea227a-04aa-47ee-a2d4-c4c047334c84.jsonl`):

- `baseline`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=1`
  `44.90 MiB/s`
- `buffered`
  `tx_align_128b=N tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `46.00 MiB/s`
- `aligned`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.91 MiB/s`
- `sram`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=Y tx_use_user_pages=N tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_min_buf_count=4`
  `45.91 MiB/s`
- `userpages`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=Y tx_skip_cpu_sync=N tx_reuse_desc=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `46.26 MiB/s`
- `userpages_nocache`
  `tx_align_128b=Y tx_use_cyclic=N tx_use_sram=N tx_use_user_pages=Y tx_cache_user_pages=N tx_skip_cpu_sync=N tx_reuse_desc=N tx_user_pages_min_bytes=262144 tx_min_buf_count=4`
  `46.24 MiB/s`
- `dmactrl` A/B with `out_count=1`
  kernel default `46.11 MiB/s`
  `0x80000110` `46.12 MiB/s`

Practical takeaways:

- The dominant improvement in this workload is still 128-bit descriptor alignment.
- Raising the minimum internal TX buffer count from `1` to `4` has only a small effect on the saturated `out_count=32` case.
- On the current `#5` boot, the rebuilt branch's direct user-pages DMA path improves the aligned path from `45.70 MiB/s` to `45.77 MiB/s`; disabling the page-map cache is slightly worse on this rerun.
- On the newer cached user-pages tuning knobs, `tx_reuse_desc` is still the best of the user-pages variants at `45.80 MiB/s`, while `tx_skip_cpu_sync` remains effectively neutral.
- The rebuilt branch module reaches about `68%` higher throughput than its own unaligned baseline on this saturated stream.
- SRAM, cyclic, and direct user-pages modes are all in the same band on this host; on the latest module rerun `userpages_reuse` is fractionally ahead, but the spread is still well under `1 MiB/s`.
- Once the rebuilt `kernel_2712.img` containing the updated built-in DMA driver is booted, the old unaligned baseline penalty mostly disappears: recent boot-captured `baseline` runs are already in the `44.90-45.48 MiB/s` range, very close to `aligned`, `sram`, and `userpages`.

### PWM sysfs update throughput

Command shape:

```sh
rp1_pio_pwm_sysfs_bench /sys/class/pwm/pwmchip0 10000000 0.25
```

Mode summary using the rebuilt branch `pwm-pio-rp1.ko` on the latest `#5`
boot on April 2, 2026:

- `baseline`
  `latest_level_wins=0 restart_on_reconfig=0`
  `83392.2 updates/s`
- `latest-only`
  `latest_level_wins=1 restart_on_reconfig=0`
  `48689.1 updates/s`
- `restart-only`
  `latest_level_wins=0 restart_on_reconfig=1`
  `84306.1 updates/s`
- `optimized`
  `latest_level_wins=1 restart_on_reconfig=1`
  `45096.3 updates/s`

Practical takeaways:

- On the current branch-built PWM driver, `latest_level_wins` reduces measured sysfs update throughput on this host.
- `restart_on_reconfig` is roughly neutral in this benchmark.
- The combined `optimized` setting is still much slower than the baseline because the `latest_level_wins` effect dominates.

### Mailbox control-path A/B

Command:

```sh
tools/pio/rp1_pio_mailbox_ab.sh installed /home/michael/linux-codex 20000 1000 /dev/pio0
```

Observed result on the latest `#5` boot:

- `installed` modules:
  `86901.8 calls/s`, `p50=11426 ns`, `p95=11555 ns`, `p99=11722 ns`
- rebuilt branch modules from `/home/michael/linux-codex`:
  `86450.7 calls/s`, `p50=11482 ns`, `p95=11574 ns`, `p99=11760 ns`

Practical takeaway:

- On this ioctl-heavy control-path benchmark, the mailbox/firmware delta is now within noise on `totem1`; the latest rerun is slightly slower than installed, so there is no stable control-path win to claim from the current branch state.

### Reload caveat on `totem1`

On April 2, 2026 the Pi intermittently failed RP1 stack reloads while benchmarking:

- `/dev/pio0` sometimes disappeared after repeated `rp1_pio` reloads.
- `rp1-pio` probe occasionally failed with `-ETIMEDOUT` or `failed to contact RP1 firmware`.
- Concurrent DMA/mailbox benchmark runs also produced `No PIO state machines are
  available` until the other holder released `/dev/pio0`.
- Because of that, the most reliable sampling method on this host was:
  1. reload the RP1 stack,
  2. wait for `/dev/pio0`,
  3. run one benchmark mode,
  4. repeat from a clean stack for the next mode.

The mode helpers in this tree therefore prefer live parameter updates where possible and reserve full module reloads for mailbox A/B tests or explicit forced-reload runs.
