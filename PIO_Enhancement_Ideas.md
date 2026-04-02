# PIO Enhancement Ideas

## Current baseline

- The current Raspberry Pi kernel fork already gives PIO the two "heavy" RP1 DMA channels and caps those channels at burst length 8.
- That is implemented in `arch/arm64/boot/dts/broadcom/rp1.dtsi`, `arch/arm64/boot/dts/broadcom/bcm2712-rpi.dtsi`, `drivers/dma/dw-axi-dmac/dw-axi-dmac-platform.c`, and `drivers/misc/rp1-pio.c`.
- The issue and PR history suggests this gets practical throughput from about 10 MB/s up to about 27 MB/s for the benchmarked workloads.
- A temporary TX FIFO threshold tweak was reverted later, so the stable improvement is the heavy-channel plus burst-8 path, not a more aggressive FIFO setting.

## Burst-16 experiment

- There is no clean runtime knob for burst 16.
- `rp1-pio` asks the DMA engine for the maximum burst the selected DMA channel advertises.
- In the current tree, the heavy RP1 DMA channels advertise 8, not 16.
- A quick experiment would be to change:
  - `arch/arm64/boot/dts/broadcom/rp1.dtsi`
  - `snps,axi-max-burst-len = <8 8 4 4 4 4 4 4>;`
  - to:
  - `snps,axi-max-burst-len = <16 16 4 4 4 4 4 4>;`
- That would make `rp1-pio` request 16 automatically.
- This should be treated as an experiment, not a supported setting. The PR discussion explicitly backed away from 16 to 8.

## Shared SRAM

### What exists already

- RP1 SRAM is described in DT:
  - `arch/arm64/boot/dts/broadcom/rp1.dtsi`
  - `sram: sram@400000`
  - base `0x40400000`
  - size `0x10000`
- The DMA engine issue discussion suggested that moving buffers into shared SRAM is the path to materially higher throughput than the current system-RAM approach.

### What the current `rp1-pio` path does

- `rp1-pio` currently allocates DMA bounce buffers with `dma_alloc_coherent`.
- Those buffers are queued with `dmaengine_prep_slave_sg`.
- User transfers still copy:
  - user memory -> bounce buffer -> DMA -> PIO
  - or DMA -> bounce buffer -> user memory
- There is no `memory-region`, `gen_pool`, or `mmio-sram` plumbing in `drivers/misc/rp1-pio.c` today.

### How hard would SRAM access be?

- Kernel client only: medium.
  - The exported kernel API already has a useful hook:
  - `rp1_pio_sm_xfer_data(..., dma_addr_t dma_addr, ...)`
  - If a kernel client owned DMA-addressable SRAM buffers, it could bypass part of the current bounce-buffer path.
  - The missing work is allocating/owning SRAM through the DT SRAM pool and making sure the DMA address handed to the DMA engine is correct for RP1 access.
- General `rp1-pio` driver support: medium-high.
  - Add DT plumbing from `rp1-pio` to the SRAM pool.
  - Add allocation/free logic for SRAM-backed transfer buffers.
  - Decide whether SRAM is private to one SM, one direction, or shared.
  - Handle capacity limits carefully because RP1 SRAM is only 64 KiB and some of that is already used for firmware shared memory.
- Userspace `piolib` support: high.
  - The UAPI only passes pointers and sizes today.
  - There is no buffer object, no handle, no `mmap`, and no zero-copy ownership model.
  - To make SRAM useful from userspace, the driver would probably need a new API for:
    - allocate DMA/SRAM-backed ring
    - map it into userspace
    - queue/start/stop transfer
    - report producer/consumer positions

### Practical conclusion on SRAM

- SRAM is possible, but it is not a small patch.
- It is most realistic first for an in-kernel client or a specialized kernel-only path.
- It is much less attractive if the goal is to keep the current synchronous userspace `xfer_data` API.

## Cyclic DMA

### What exists already

- The DW AXI DMA driver already advertises and implements cyclic DMA support:
  - `DMA_CYCLIC` is set in `drivers/dma/dw-axi-dmac/dw-axi-dmac-platform.c`
  - `device_prep_dma_cyclic = dw_axi_dma_chan_prep_cyclic`
- So the DMA engine layer is not the blocker.

### What the current `rp1-pio` path does

- `rp1-pio` currently uses `dmaengine_prep_slave_sg` for each submitted chunk.
- It keeps only a small software queue of bounce buffers:
  - `DMA_BOUNCE_BUFFER_COUNT = 4`
  - `DMA_BOUNCE_BUFFER_SIZE = 0x1000`
- User paths are synchronous and semaphore-driven.

### How hard would cyclic DMA be?

- Kernel client only: medium.
  - The DMA driver already supports cyclic descriptors.
  - `rp1-pio` would need a new mode that prepares a long-lived ring instead of submitting one SG transfer per chunk.
  - Add period callbacks or completion notifications.
  - Add explicit start/stop/drain semantics.
  - Track write/read positions in the ring.
- General `rp1-pio` driver support: medium.
  - This is a meaningful refactor, but it is still closer to the current design than SRAM is.
  - Much of the existing DMA configuration code can stay.
  - The main change is replacing per-transfer submit/wait logic with ring lifecycle management.
- Userspace `piolib` support: medium-high.
  - The current ioctl model is not ring-oriented.
  - A useful cyclic API would probably need:
    - ring allocation
    - `mmap`
    - kick/start
    - pause/stop
    - head/tail or completed-period reporting

### Practical conclusion on cyclic DMA

- Cyclic DMA looks easier than SRAM from the current codebase.
- The DMA engine already has the capability; `rp1-pio` just is not using it.
- If the goal is to improve sustained streaming without redesigning the whole memory story, cyclic DMA is the most plausible next step.

## Suggested priority

1. Keep the stable heavy-channel burst-8 baseline.
2. If experimenting, try burst-16 as a local-only DT hack and validate data integrity carefully.
3. For a real next enhancement, prototype cyclic DMA in `rp1-pio`.
4. If that is still not enough, prototype a kernel-only SRAM-backed ring.
5. Only after that consider a new userspace zero-copy API for mapped rings.

## Rough effort estimate

- Burst-16 experiment: low.
- Cyclic DMA in `rp1-pio` for kernel clients first: medium.
- Cyclic DMA plus a clean userspace ring API: medium-high.
- SRAM-backed buffers for kernel clients: medium-high.
- SRAM-backed zero-copy userspace API: high.

## Key conclusion

- Based on the current approach, cyclic DMA is the easier next move.
- Shared SRAM is probably the higher ceiling, but it requires a more structural redesign of buffer ownership and API shape.

## Measured results on `totem1` (2026-04-01)

- Test host: Raspberry Pi 5 at `michael@totem1.local`
- DTB state: burst-16 experiment active
  - live `snps,axi-max-burst-len = <0x10 0x10 0x04 0x04 0x04 0x04 0x04 0x04>`
- Benchmark tool:
  - `tools/pio/rp1_pio_dma_bench.c`
- Benchmark shape:
  - one `out x, N` instruction consuming TX FIFO data every cycle
  - repeated `pio_sm_xfer_data(..., PIO_DIR_TO_SM, ...)`

### Baseline before cyclic-kernel reboot

- Running kernel: `6.12.75+rpt-rpi-2712`
- With `xfer_size=65532`, `buf_count=1`, `out_count=32`, `freq=200 MHz`:
  - about `26.9 MiB/s` to `27.4 MiB/s`
  - about `28.2 MB/s` to `28.8 MB/s`

### After booting the cyclic-DMA test kernel

- Running kernel: `6.12.79-v8-16k+`
- Same benchmark settings as above:
  - about `27.0 MiB/s` to `27.4 MiB/s`
  - about `28.3 MB/s` to `28.7 MB/s`
- Conclusion:
  - the cyclic-DMA kernel by itself did not materially improve the original `65532`-byte benchmark.

### Bigger `xfer_size` is the real immediate lever

- On the cyclic-DMA test kernel, changing only `xfer_size` to `131072` with the same benchmark shape raises throughput to:
  - about `45.1 MiB/s`
  - about `47.3 MB/s`
- Larger `xfer_size` values (`262144`, `524288`, `1048576`) stayed near the same plateau:
  - about `45.1 MiB/s`
  - about `47.2 MB/s` to `47.3 MB/s`
- Practical interpretation:
  - reducing the number of DMA submissions per transfer matters much more than the current cyclic-DMA patch.

### Cyclic vs forced fallback on the same kernel

- The benchmark was extended so `data_bytes` can deliberately force the driver off the cyclic path.
- For `xfer_size=131072`, `buf_count=1`, `out_count=32`, `freq=200 MHz`:
  - cyclic-eligible (`data_bytes=4194304`): about `45.1 MiB/s` / `47.3 MB/s`
  - forced fallback (`data_bytes=4194300`): about `44.4 MiB/s` / `46.6 MB/s`
- For `xfer_size=65532`, cyclic-eligible and forced-fallback are both about `27.0 MiB/s` / `28.3 MB/s`
- Conclusion:
  - the current cyclic path only adds a small improvement.
  - the big gain comes from using a larger configured transfer chunk.

### Current recommendation from measurement

1. Keep the benchmark program.
2. Treat `xfer_size >= 131072` as a useful workaround on unpatched kernels.
3. On patched kernels, prefer the driver-side 16-byte descriptor alignment fix so userspace does not need to change `xfer_size`.
4. Treat the current cyclic-DMA patch as experimental and lower priority than the descriptor-alignment fix.
5. If more bandwidth is still needed after that, the next serious lever is SRAM-backed buffering.

## 32-bit PIO vs 128-bit DMA memory width

### What is really happening

- The PIO FIFO is 32-bit wide, so the device side of the DMA transfer is always 4 bytes per beat.
- The RP1 DW AXI DMA can still fetch 128-bit words from memory on the memory side at the same time.
- The key logic is in `drivers/dma/dw-axi-dmac/dw-axi-dmac-platform.c`:
  - `mem_width = __ffs(data_width | mem_addr | len);`
- That means the memory side only stays at 128 bits when both:
  - the source DMA address is 16-byte aligned
  - the descriptor length is 16-byte aligned
- The bounce buffers are page aligned already, so the practical problem was the descriptor length.

### Why `65532` was bad

- `65532` bytes is only 4-byte aligned, not 16-byte aligned.
- So a `65532`-byte DMA descriptor forced the memory side down to 32-bit width, even though the hardware can do 128-bit reads.
- That is why the old benchmark jumped when `xfer_size` changed to `131072`.
  - `131072` is 16-byte aligned, so the memory side could use the wide path.

### Implemented driver-side fix

- `drivers/misc/rp1-pio.c` now shapes TX DMA descriptors internally so they prefer 16-byte-aligned lengths.
- Example:
  - a user-configured chunk size of `65532` is internally emitted as mostly `65520`-byte DMA descriptors, with only a short tail descriptor at the end of the full transfer.
- This keeps:
  - PIO FIFO writes at 32 bits
  - DMA memory fetches at 128 bits for nearly all of the transfer
- Userspace does not need to change its configured `xfer_size` just to unlock the wider memory path.

### Measured effect of the alignment fix

- Before the fix, on the original benchmark shape:
  - `xfer_size=65532`, `buf_count=1`, `out_count=32`, `200 MHz`
  - about `27 MiB/s` / `28 MB/s`
- After the fix, on the same benchmark shape:
  - about `44.9 MiB/s` / `47.1 MB/s`
- This was measured live on `totem1` after replacing the running `rp1-pio` module.

### Practical takeaway

1. Yes, the 32-bit PIO vs 128-bit DMA-memory mismatch can be handled.
2. The right place to handle it is descriptor sizing, not changing the PIO FIFO width.
3. The immediate solution is to keep TX DMA descriptor lengths 16-byte aligned wherever possible.

## Runtime configuration

- `drivers/misc/rp1-pio.c` now exposes two module parameters:
  - `tx_align_128b`
  - `tx_use_cyclic`
- Recommended default:
  - `tx_align_128b=1`
  - `tx_use_cyclic=0`
- Baseline comparison mode:
  - `tx_align_128b=0`
  - `tx_use_cyclic=0`
- Cyclic experiment mode:
  - `tx_align_128b=1`
  - `tx_use_cyclic=1`

### Installed on `totem1`

- Default module config:
  - `/etc/modprobe.d/rp1-pio-optimizations.conf`
- Installed helper commands:
  - `/usr/local/bin/rp1-pio-bench-mode`
  - `/usr/local/bin/rp1-pio-dma-bench`

### Example usage on `totem1`

- Benchmark the baseline mode:
  - `rp1-pio-bench-mode baseline`
- Benchmark the optimized default mode:
  - `rp1-pio-bench-mode optimized`
- Benchmark the cyclic experiment mode:
  - `rp1-pio-bench-mode cyclic`

### Current default vs baseline on `totem1`

- Baseline:
  - about `26.99 MiB/s` / `28.30 MB/s`
- Optimized default:
  - about `44.97 MiB/s` / `47.15 MB/s`

## `pwm-pio-rp1` latency / throughput optimization

### Problem in the original driver

- `drivers/pwm/pwm-pio-rp1.c` used `pio_sm_put_blocking()` for every duty-cycle update.
- The PIO PWM program only pulls a new duty value once per PWM period.
- If userspace updated `duty_cycle` faster than the PWM period, TX FIFO entries accumulated.
- Once the FIFO filled, each new write blocked until another full PWM period elapsed.
- Result:
  - poor duty-update throughput
  - multiple stale duty values queued ahead of the latest request
  - avoidable control-loop latency

### Implemented driver changes

- Added `latest_level_wins` module parameter:
  - default `1`
  - when enabled, duty updates flush queued TX values before pushing the newest level
  - this makes the next PWM period use the newest requested duty cycle instead of replaying stale ones
- Added `restart_on_reconfig` module parameter:
  - default `1`
  - when enabled, enable/period-change paths reinitialize the PIO SM after disabling it
  - this makes period and enable transitions deterministic instead of resuming mid-cycle
- Made resolution per-device instead of global:
  - `resolution_ns` in `struct pwm_pio_rp1`
- Joined the SM FIFOs for TX:
  - `sm_config_set_fifo_join(..., PIO_FIFO_JOIN_TX)`
- Added bypass handling for static output cases:
  - `0%` duty now forces the pin inactive with the SM stopped
  - `100%` duty now forces the pin active with the SM stopped
- Tracked actual SM runtime separately from logical PWM enable:
  - `sm_enabled`
- Propagated PIO call failures instead of ignoring them
- Set `chip->atomic = false`
  - the driver uses a mutex and firmware-backed PIO operations, so it should not advertise atomic PWM operations

### Benchmark method on `totem1`

- Overlay:
  - `dtoverlay pwm-pio gpio=4`
- Benchmark path:
  - standard PWM sysfs interface
  - repeatedly write alternating duty-cycle values while PWM period is `10 ms`
- Benchmark tool:
  - `tools/pwm/rp1_pio_pwm_sysfs_bench.c`
- Mode switch helper:
  - `tools/pwm/rp1_pio_pwm_mode.sh`

### Measured results on `totem1`

- Benchmark command shape:
  - period `10000000 ns`
  - duration `2 s`
- Baseline mode:
  - `latest_level_wins=0`
  - `restart_on_reconfig=0`
  - about `104 updates/s`
- `latest-only` mode:
  - `latest_level_wins=1`
  - `restart_on_reconfig=0`
  - about `21k updates/s`
- `restart-only` mode:
  - `latest_level_wins=0`
  - `restart_on_reconfig=1`
  - about `105 updates/s`
- Optimized mode:
  - `latest_level_wins=1`
  - `restart_on_reconfig=1`
  - measured between about `29k` and `54k updates/s` in repeated runs

### Interpretation

1. The dominant throughput win is `latest_level_wins`.
2. `restart_on_reconfig` is not the throughput lever for duty-only updates.
3. `restart_on_reconfig` is still useful because it makes enable and period changes deterministic.
4. The optimized default should therefore be:
   - `latest_level_wins=1`
   - `restart_on_reconfig=1`

### Installed on `totem1`

- Default module config:
  - `/etc/modprobe.d/pwm-pio-rp1-optimizations.conf`
- Helper tools:
  - `/usr/local/bin/rp1-pio-pwm-mode`
  - `/usr/local/bin/rp1-pio-pwm-bench`

### Example usage on `totem1`

- Baseline:
  - `rp1-pio-pwm-mode baseline 4`
  - `sudo rp1-pio-pwm-bench /sys/class/pwm/pwmchip0 10000000 2`
- Optimized:
  - `rp1-pio-pwm-mode optimized 4`
  - `sudo rp1-pio-pwm-bench /sys/class/pwm/pwmchip0 10000000 2`

## RP1 PIO TX SRAM heuristic fix

### Problem found on `totem1`

- The current `rp1-pio` experimental module defaults to:
  - `tx_align_128b=1`
  - `tx_use_cyclic=0`
  - `tx_use_sram=1`
- The intended meaning of `tx_use_sram` was “prefer SRAM when the configured ring fits”.
- The actual code was more aggressive:
  - it would use RP1 SRAM even when the requested TX ring did not fit
  - it silently shrank each TX slot to the per-buffer share of SRAM
  - this increased the number of DMA segments and wait points sharply

### Measured effect on the standard DMA benchmark

- Benchmark command shape:
  - `/usr/local/bin/rp1-pio-dma-bench 200000000 32 65532 1 1 4194304`
- Results on `totem1` after a clean reboot:
  - coherent ring, no cyclic:
    - `tx_use_sram=N`
    - `tx_use_cyclic=N`
    - about `45.35 MiB/s` / `47.55 MB/s`
  - SRAM forced, no cyclic:
    - `tx_use_sram=Y`
    - `tx_use_cyclic=N`
    - about `23.11 MiB/s` / `24.23 MB/s`
  - SRAM forced, cyclic:
    - `tx_use_sram=Y`
    - `tx_use_cyclic=Y`
    - about `45.29 MiB/s` / `47.49 MB/s`
  - coherent ring, cyclic:
    - `tx_use_sram=N`
    - `tx_use_cyclic=Y`
    - about `45.60 MiB/s` / `47.81 MB/s`

### Interpretation

1. Unconditional SRAM use is a regression for large `xfer_size` values like `65532`.
2. Cyclic DMA does not materially improve the standard benchmark by itself.
3. The real fix is to avoid shrinking the configured TX ring into SRAM.
4. Until the patched module is rebuilt, the safest default on `totem1` is:
   - `tx_align_128b=1`
   - `tx_use_cyclic=0`
   - `tx_use_sram=0`

### Kernel-side fix

- `drivers/misc/rp1-pio.c` now only selects SRAM for TX when SRAM can preserve the requested per-slot ring shape.
- For SG mode that means the SRAM slot must satisfy `buf_size`.
- For cyclic mode that means the SRAM slot must satisfy the page-rounded `alloc_buf_size`.
- If SRAM cannot do that, the driver now falls back to the coherent ring automatically.

### Installed config on `totem1`

- `/etc/modprobe.d/rp1-pio-optimizations.conf` now contains:
  - `options rp1_pio tx_align_128b=1 tx_use_cyclic=0 tx_use_sram=0`

## RP1 PIO direct user-pages TX path

### New experimental path

- `drivers/misc/rp1-pio.c` now has an experimental TX path that:
  - DMA-submits directly from pinned userspace pages for large TX transfers
  - skips the `copy_from_user()` bounce-buffer path entirely
  - can cache the pinned/mapped SG table when the same userspace buffer is reused repeatedly
- New module parameters:
  - `tx_use_user_pages`
  - `tx_cache_user_pages`
  - `tx_user_pages_min_bytes`

### Why this helps

- The standard benchmark reuses the same 4 MiB userspace buffer over and over.
- That means the old path paid for:
  - `copy_from_user()` into coherent bounce buffers
  - repeated SG descriptor setup
- The new direct path removes the copy.
- The cached variant also avoids repeated pin/map churn when the same buffer is reused.

### Measured results on `totem1`

- Benchmark shape:
  - `200000000 32 65532 1 1 4194304`
- Clean-boot baseline:
  - `baseline`
  - about `27.50 MiB/s` / `28.83 MB/s`
- Best installed mode after reboot:
  - `userpages`
  - `tx_align_128b=Y`
  - `tx_use_cyclic=N`
  - `tx_use_sram=N`
  - `tx_use_user_pages=Y`
  - `tx_cache_user_pages=Y`
  - `tx_min_buf_count=4`
  - about `46.29 MiB/s` / `48.54 MB/s`

### A/B numbers from the rebuilt experimental module

- Large transfer, saturated FIFO:
  - `optimized`, `data_bytes=4194304`, `out_count=32`
  - about `44.39 MiB/s` / `46.55 MB/s`
  - `userpages_nocache`
  - about `45.23 MiB/s` / `47.42 MB/s`
  - `userpages`
  - about `45.40 MiB/s` / `47.61 MB/s`
- Large transfer, fast-drain FIFO:
  - `optimized`, `data_bytes=4194304`, `out_count=1`
  - about `43.87 MiB/s` / `46.00 MB/s`
  - `userpages_nocache`
  - about `45.08 MiB/s` / `47.27 MB/s`
  - `userpages`
  - about `45.21 MiB/s` / `47.41 MB/s`
- Smaller transfer, saturated FIFO:
  - `optimized`, `data_bytes=262144`, `out_count=32`
  - about `43.39 MiB/s` / `45.50 MB/s`
  - `userpages_nocache`
  - about `44.93 MiB/s` / `47.12 MB/s`
  - `userpages`
  - about `44.93 MiB/s` / `47.12 MB/s`
- Smaller transfer, fast-drain FIFO:
  - `optimized`, `data_bytes=262144`, `out_count=1`
  - about `43.72 MiB/s` / `45.84 MB/s`
  - `userpages_nocache`
  - about `43.94 MiB/s` / `46.07 MB/s`
  - `userpages`
  - about `44.59 MiB/s` / `46.75 MB/s`

### Interpretation

1. The direct user-pages path is consistently better than the pure bounce-buffer path for the benchmarked userspace TX workload.
2. The cached user-pages map is a small but real additional win when the same userspace buffer is reused, especially on smaller transfers and fast-draining programs.
3. Cyclic DMA and forced SRAM still are not the winning defaults for this workload.
4. The best current default on `totem1` is:
   - `tx_align_128b=1`
   - `tx_use_cyclic=0`
   - `tx_use_sram=0`
   - `tx_use_user_pages=1`
   - `tx_cache_user_pages=1`
   - `tx_min_buf_count=4`

### Installed on `totem1`

- Default module config:
  - `/etc/modprobe.d/rp1-pio-optimizations.conf`
  - `options rp1_pio tx_align_128b=1 tx_use_cyclic=0 tx_use_sram=0 tx_use_user_pages=1 tx_cache_user_pages=1 tx_min_buf_count=4`
- Updated helper:
  - `/usr/local/bin/rp1-pio-bench-mode`
- Module backups:
  - `/lib/modules/6.12.79-v8-16k+/kernel/drivers/misc/rp1-pio.ko.xz.bak-20260402-013051`
  - `/lib/modules/6.12.79-v8-16k+/kernel/drivers/misc/rp1-pio.ko.bak-20260402-013151`

## 2026-04-02 follow-up experiments

### DW AXI DMA runtime burst overrides

- Added two runtime knobs to `drivers/dma/dw-axi-dmac/dw-axi-dmac-platform.c`:
  - `mem_burst_len`
  - `arwlen_override`
- Added matching support to `/usr/local/bin/rp1-pio-bench-mode`.

### Measured effect

- Standard benchmark shape:
  - `/usr/local/bin/rp1-pio-bench-mode userpages 200000000 32 65532 1 1 4194304`
- `mem_burst_len` sweep:
  - `16`, `32`, `64`, `128`, `256`, `512`, `1024`
  - all landed at about `46.38-46.40 MiB/s` / `48.62-48.65 MB/s`
- `arwlen_override` sweep with `mem_burst_len=16`:
  - `16` stayed at about `46.36 MiB/s` / `48.61 MB/s`
  - `32`, `64`, `128` all regressed slightly to about `45.90 MiB/s` / `48.13 MB/s`
  - `256` collapsed badly to about `14.82 MiB/s` / `15.54 MB/s`

### Conclusion

1. The memory-side burst size is not the remaining bottleneck.
2. Overriding AXI burst length above the DT limit does not help here, and can fail badly.
3. The correct runtime defaults remain:
   - `mem_burst_len=16`
   - `arwlen_override=0`

### DT-only heavy-channel experiments

- Tried changing RP1 DMA DT settings to:
  - `snps,priority = <7 6 0 1 2 3 4 5>`
  - `snps,axi-max-burst-len = <32 32 4 4 4 4 4 4>`
- Verified live DT loaded those values.
- Result on the standard benchmark:
  - still about `46.35 MiB/s` / `48.60 MB/s`
- Restored DTBs to:
  - `snps,priority = <0 1 2 3 4 5 6 7>`
  - `snps,axi-max-burst-len = <16 16 4 4 4 4 4 4>`

### TX CPU-sync experiment

- Added experimental module parameter:
  - `tx_skip_cpu_sync`
- Intended effect:
  - skip post-transfer `dma_sync_*_for_cpu()` for cached `DMA_TO_DEVICE` TX maps
- Result:
  - no meaningful change on the 4 MiB benchmark
  - no reliable improvement on smaller transfers either
- Left disabled by default.

### TX descriptor reuse experiment

- Added experimental module parameter:
  - `tx_reuse_desc`
- Added DW AXI DMA `descriptor_reuse = true`.
- Added reusable cached userspace TX descriptors in `rp1_pio`.
- Initial result was falsely huge because reusable LLIs were being resubmitted without restoring `CH_CTL_H_LLI_VALID`.
- Fixed the driver by rearming `LLI_VALID` on reusable descriptors before restart.

### Measured effect after the rearm fix

- Standard 4 MiB benchmark:
  - `userpages`
    - about `46.29 MiB/s` / `48.54 MB/s`
  - `userpages_reuse`
    - about `46.35 MiB/s` / `48.60 MB/s`
  - `userpages_reuse_nosync`
    - about `46.35 MiB/s` / `48.60 MB/s`
- Smaller `64 KiB` transfer benchmark with forced user-pages path:
  - `userpages`
    - about `45.56 MiB/s` / `47.77 MB/s`
  - `userpages_reuse`
    - about `45.26 MiB/s` / `47.46 MB/s`
  - `userpages_reuse_nosync`
    - about `45.09 MiB/s` / `47.28 MB/s`

### Conclusion

1. Reusable descriptors are now functionally correct.
2. They do not materially improve the steady-state 4 MiB path.
3. They are slightly worse on smaller transfers in this benchmark.
4. Keep `tx_reuse_desc=0` and `tx_skip_cpu_sync=0` as the defaults.

### Current best measured setup on `totem1`

- Live DT restored to:
  - `snps,priority = <0 1 2 3 4 5 6 7>`
  - `snps,axi-max-burst-len = <16 16 4 4 4 4 4 4>`
- Runtime/module settings:
  - `tx_align_128b=1`
  - `tx_use_cyclic=0`
  - `tx_use_sram=0`
  - `tx_use_user_pages=1`
  - `tx_cache_user_pages=1`
  - `tx_skip_cpu_sync=0`
  - `tx_reuse_desc=0`
  - `tx_min_buf_count=4`
  - `mem_burst_len=16`
  - `arwlen_override=0`
- Standard benchmark:
  - about `46.35 MiB/s` / `48.60 MB/s`

## Small-transfer TX MMIO fast path

### New path

- `drivers/misc/rp1-pio.c` now stores the host-visible RP1 MMIO base.
- Added a tiny-transfer TX fast path that:
  - checks TX FIFO fill level via `PIO_SM_FIFO_STATE`
  - directly writes up to 8 queued 32-bit words into the TX FIFO with `iowrite32_rep`
  - falls back to the existing DMA path if the FIFO does not have enough free space
- New module parameters:
  - `tx_use_mmio`
  - `tx_mmio_max_words`

### Why this helps

- For very small writes the dominant cost is not bus bandwidth.
- It is:
  - DMA descriptor preparation
  - submit/issue/wait overhead
  - internal buffer management
- If the transfer fits in the currently free TX FIFO space, a direct MMIO write is cheaper.

### Measured effect on `totem1`

- Benchmark shape:
  - `/usr/local/bin/rp1-pio-bench-mode optimized 200000000 32 65532 1 1 <data_bytes>`
- Results:
  - `data_bytes=4`
    - `tx_use_mmio=0`: about `0.144 MB/s`
    - `tx_use_mmio=1`: about `0.321 MB/s`
    - roughly `2.23x` faster
  - `data_bytes=16`
    - `tx_use_mmio=0`: about `0.594 MB/s`
    - `tx_use_mmio=1`: about `1.275 MB/s`
    - roughly `2.15x` faster
  - `data_bytes=32`
    - `tx_use_mmio=0`: about `1.150 MB/s`
    - `tx_use_mmio=1`: about `2.529 MB/s`
    - roughly `2.20x` faster
  - `data_bytes=64`
    - no win expected because the default MMIO cap is 8 words / 32 bytes
    - measured about `2.327 MB/s` with MMIO off
    - measured about `2.260 MB/s` with MMIO on

### Large-transfer sanity check

- Standard large benchmark:
  - `userpages`, `data_bytes=4194304`
  - `tx_use_mmio=0`: about `45.89 MiB/s` / `48.12 MB/s`
  - `tx_use_mmio=1`: about `45.87 MiB/s` / `48.10 MB/s`
- Conclusion:
  - the MMIO fast path does not materially change the large DMA throughput path

### Practical default

- Keep:
  - `tx_use_mmio=1`
  - `tx_mmio_max_words=8`
- Rationale:
  - measurable latency/throughput win for tiny writes
  - effectively no downside on the large streaming case because the path naturally falls back to DMA

## Multi-round MMIO TX and lower user-pages threshold

### MMIO extension

- Extended the MMIO fast path so one call can span multiple FIFO refills instead of only one 8-word window.
- Hard-capped the MMIO path at 32 total words per transfer, with runtime tuning via:
  - `tx_mmio_max_words`

### Measured effect of `tx_mmio_max_words`

- Benchmark shape:
  - `/usr/local/bin/rp1-pio-bench-mode optimized 200000000 32 65532 1 1 <data_bytes>`
- Results:
  - `data_bytes=32`
    - MMIO off: about `1.19 MB/s`
    - `tx_mmio_max_words=8`: about `2.56 MB/s`
    - `tx_mmio_max_words=16`: about `2.56 MB/s`
    - `tx_mmio_max_words=32`: about `2.70 MB/s`
  - `data_bytes=64`
    - MMIO off: about `2.26 MB/s`
    - `tx_mmio_max_words=8`: about `2.26 MB/s`
    - `tx_mmio_max_words=16`: about `2.63 MB/s`
    - `tx_mmio_max_words=32`: about `2.64 MB/s`
  - `data_bytes=128`
    - MMIO off: about `4.50 MB/s`
    - `tx_mmio_max_words=8`: about `4.37 MB/s`
    - `tx_mmio_max_words=16`: about `4.51 MB/s`
    - `tx_mmio_max_words=32`: about `2.66 MB/s`

### Conclusion for MMIO sizing

1. `tx_mmio_max_words=16` is the best practical default.
2. It keeps the 32-byte win and extends the benefit to 64-byte writes.
3. `tx_mmio_max_words=32` is too aggressive because it hurts 128-byte transfers badly.

### User-pages threshold retuning

- Re-ran medium-size benchmarks with the MMIO path already enabled and `tx_mmio_max_words=16`.
- Tested:
  - `tx_user_pages_min_bytes=262144`
  - `65536`
  - `16384`
  - `4096`

### Representative results

- `data_bytes=16384`
  - `262144`: about `44.50 MB/s`
  - `65536`: about `44.46 MB/s`
  - `16384`: about `44.63 MB/s`
  - `4096`: about `44.57 MB/s`
- `data_bytes=65536`
  - `262144`: about `47.04 MB/s`
  - `65536`: about `47.14 MB/s`
  - `16384`: about `47.16 MB/s`
  - `4096`: about `47.16 MB/s`

### Conclusion for user-pages threshold

1. Lowering the threshold helps a little once the MMIO path handles the very small writes.
2. `tx_user_pages_min_bytes=16384` is a reasonable default point:
   - slightly better than the old `262144` default on the tested 16 KiB to 64 KiB range
   - without pushing the direct userspace DMA path all the way down to every 4 KiB transfer

### Updated best-known mixed config

- Recommended runtime settings:
  - `tx_align_128b=1`
  - `tx_use_cyclic=0`
  - `tx_use_sram=0`
  - `tx_use_user_pages=1`
  - `tx_cache_user_pages=1`
  - `tx_user_pages_min_bytes=16384`
  - `tx_skip_cpu_sync=0`
  - `tx_reuse_desc=0`
  - `tx_use_mmio=1`
  - `tx_mmio_max_words=16`
  - `tx_min_buf_count=4`
  - `mem_burst_len=16`
  - `arwlen_override=0`

### Validation on `totem1`

- Small-transfer representative run:
  - `data_bytes=64`
  - about `2.63 MB/s`
- Standard large-transfer run:
  - `data_bytes=4194304`
  - about `45.81 MiB/s` / `48.04 MB/s`

## Batched tiny-transfer TX ioctl

### What changed

- Added a new userspace vector TX ioctl in `rp1-pio`:
  - `PIO_IOC_SM_XFER_DATA32V`
- It is optimized for fragmented TX workloads:
  - very small total batches go through the existing MMIO fast path
  - larger fragmented batches are coalesced directly into the driver's TX bounce ring and sent with one DMA submission path instead of one syscall per fragment
- Kept the existing scalar API unchanged:
  - `PIO_IOC_SM_XFER_DATA32`

### Why this matters

- The remaining weak spot after the earlier DMA and MMIO work was no longer the saturated 4 MiB stream path.
- It was the per-fragment syscall and transfer setup overhead for many tiny writes.
- The new vector ioctl attacks that overhead directly without disturbing the already-good large streaming path.

### Measured effect on `totem1` on April 2, 2026

Command:

```sh
/usr/local/bin/rp1-pio-xfer-batch-bench 32 16 1.0 200000000 32 65532 1
/usr/local/bin/rp1-pio-xfer-batch-bench 8 32 1.0 200000000 32 65532 1
```

Results:

- `32`-byte fragments, `16` fragments per logical call:
  - scalar `PIO_IOC_SM_XFER_DATA32`: about `1.096 MiB/s`
  - batched `PIO_IOC_SM_XFER_DATA32V`: about `11.486 MiB/s`
  - roughly `10.5x` faster
- `8`-byte fragments, `32` fragments per logical call:
  - scalar: about `0.272 MiB/s`
  - batched: about `5.807 MiB/s`
  - roughly `21.3x` faster

### Large-transfer sanity check after the batch change

Command:

```sh
/usr/local/bin/rp1-pio-bench-mode baseline 200000000 32 65532 1 1 4194304
/usr/local/bin/rp1-pio-bench-mode optimized 200000000 32 65532 1 1 4194304
```

Results:

- `baseline`: about `44.944 MiB/s` / `47.127 MB/s`
- `optimized`: about `46.020 MiB/s` / `48.256 MB/s`

### Practical conclusion

1. The batch ioctl is now the real next-step optimization for fragmented TX workloads.
2. The large contiguous streaming path remains in the same `~48 MB/s` class.
3. The best-known default runtime config on `totem1` remains:
   - `tx_align_128b=1`
   - `tx_use_cyclic=0`
   - `tx_use_sram=0`
   - `tx_use_user_pages=1`
   - `tx_cache_user_pages=1`
   - `tx_user_pages_min_bytes=16384`
   - `tx_skip_cpu_sync=0`
   - `tx_reuse_desc=0`
   - `tx_use_mmio=1`
   - `tx_mmio_max_words=16`
   - `tx_min_buf_count=4`

## Follow-up experiments on April 2, 2026

### 1. Direct user-pages DMA for batched vector TX

- Added:
  - `tx_use_user_pages_vec`
- Goal:
  - let `PIO_IOC_SM_XFER_DATA32V` DMA medium/large fragmented batches directly from pinned userspace pages instead of always copying them into the bounce ring

### Measured effect

- `frag_bytes=4096`, `frags_per_call=32`
  - `tx_use_user_pages_vec=N`: batch about `45.177 MiB/s`
  - `tx_use_user_pages_vec=Y`: batch about `45.180 MiB/s`
- `frag_bytes=16384`, `frags_per_call=8`
  - `tx_use_user_pages_vec=N`: batch about `45.177 MiB/s`
  - `tx_use_user_pages_vec=Y`: batch about `45.307 MiB/s`

### Conclusion

- This path is essentially neutral on `totem1`.
- The existing batched bounce-ring path was already close enough to the ceiling that direct vector DMA only moved the result by noise-level amounts.

### 2. Larger MMIO allowance for batched vector TX

- Added:
  - `tx_batch_mmio_max_words`
- Goal:
  - keep the batched vector path on MMIO longer, without changing the scalar MMIO threshold that was already tuned for the single-transfer path

### Measured effect

- Tested `tx_batch_mmio_max_words=16`, `128`, and `256`
- Representative results:
  - `frag_bytes=8`, `frags_per_call=32`
    - about `7.52-7.53 MiB/s`
  - `frag_bytes=32`, `frags_per_call=16`
    - about `13.06-13.08 MiB/s`
  - `frag_bytes=64`, `frags_per_call=16`
    - about `20.27-20.72 MiB/s`

### Conclusion

- On `totem1`, the larger batched-MMIO window is also basically neutral.
- Repeated FIFO-state polling cancels out any benefit from avoiding DMA setup on these batch sizes.

### 3. Multi-entry cached user-pages map set for the scalar API

- Added:
  - a `32`-entry cached user-pages DMA map set for repeated scalar transfers
  - `tx_user_pages_cache_min_bytes`, default `4096`
- Goal:
  - stop the scalar API from thrashing the single cached mapping slot when userspace cycles among a fixed set of buffers

### Measured effect

- A/B on `totem1`:
  - `tx_user_pages_cache_min_bytes=1048576`:
    effectively disables new cache population for `4 KiB` and `16 KiB` tests
  - `tx_user_pages_cache_min_bytes=4096`:
    enables the new cache population path

- Results:
  - `frag_bytes=4096`, `frags_per_call=32`
    - cache-min `1048576`: scalar about `34.794 MiB/s`
    - cache-min `4096`: scalar about `35.299 MiB/s`
    - about `1.5%` faster
  - `frag_bytes=16384`, `frags_per_call=8`
    - cache-min `1048576`: scalar about `42.585 MiB/s`
    - cache-min `4096`: scalar about `42.518 MiB/s`
    - effectively neutral

### Large-transfer sanity check

- Standard optimized run remained:
  - about `45.81 MiB/s` / `48.03 MB/s`

### Practical conclusion

1. The only measurable gain from this round was the small scalar `4 KiB` reuse win from the multi-entry cached map set.
2. The direct vector user-pages path and larger batched-MMIO window are now available as experimental knobs, but neither is a meaningful lever on this host.
3. The overall throughput ceiling is still the same `~48 MB/s` class for long contiguous transfers.

## Streaming TX experiments on April 2, 2026

### 1. FD-bound streaming `write` / `writev`

- Added an experimental fd-bound TX stream mode in `rp1-pio` so one open `/dev/pio0` file can bind to one TX SM and queue data through `write` / `writev`, with `fsync` used as the flush point.
- Goal:
  - amortize DMA waits across many small writes without forcing userspace to build `PIO_IOC_SM_XFER_DATA32V` vectors itself.

### Measured effect on `totem1`

- `32`-byte fragments, `16` fragments per logical call, `buf_count=4`
  - scalar ioctl: about `1.12 MiB/s`
  - batched ioctl: about `11.69 MiB/s`
  - streaming `writev`: about `10.79 MiB/s`
- `8`-byte fragments, `32` fragments per logical call, `buf_count=4`
  - scalar ioctl: about `0.28 MiB/s`
  - batched ioctl: about `5.87 MiB/s`
  - streaming `writev`: about `5.39 MiB/s`
- Single-fragment case (`frags_per_call=1`)
  - streaming `writev` was only effectively tied with the batched path, not materially better.

### Conclusion

- The streamed `writev` path is viable, but it did not outperform the existing `PIO_IOC_SM_XFER_DATA32V` batch ioctl on this host.
- Increasing the configured ring depth from `4` to `8` or `16` did not change that conclusion.

### 2. Zero-copy mapped TX ring

- Added an experimental mapped-ring control path:
  - query ring geometry
  - `mmap` the coherent TX ring
  - commit filled slots back to the driver without `copy_from_user`
- Goal:
  - remove the kernel copy entirely for repeated small/batched TX.

### Measured effect on `totem1`

- This path did not land cleanly on the RP1 DMA path in the current kernel:
  - multi-fragment commits hit DMA submission failures
  - single-fragment commits that did complete were dramatically slower than the existing batch path

### Practical conclusion

1. The current best stable path for fragmented TX on this machine remains the batched ioctl.
2. The fd-bound streamed-write path is not worth enabling by default; it is more of a usability interface than a performance win.
3. The zero-copy mapped-ring idea needs deeper surgery or should be treated as a dead end on this exact host/DMA stack.
4. After testing, `totem1` was restored to the last known-good module (`rp1-pio.ko.bak-20260402-031358`), and the stable benchmark numbers came back:
   - fragmented batch TX: about `13.45 MiB/s` for `32B x 16`
   - large streaming TX: about `45.81 MiB/s` / `48.04 MB/s`

## Streamed-write crossover fix on April 2, 2026

### Problem

- The fd-bound streamed `writev` path was still borrowing the large batched-MMIO window (`tx_batch_mmio_max_words`) instead of the smaller scalar-MMIO window (`tx_mmio_max_words`).
- That meant streamed writes of `256-512` bytes were often pushed through the repeated FIFO-state/MMIO path instead of the faster queued DMA path.

### Code change

- Changed `rp1_pio_file_write_iter()` in `rp1-pio.c` so the stream write path uses `tx_mmio_max_words` as its MMIO crossover, not the larger batched-MMIO limit.
- This keeps tiny streamed writes on MMIO, but moves the `256B` and `512B` class calls back to DMA automatically.

### Measured effect on `totem1`

With:

- `tx_use_mmio=Y`
- `tx_batch_mmio_max_words=128`
- `tx_stream_use_cyclic=N`
- `tx_stream_cyclic_period_bytes=0`

Results from `rp1_pio_stream_write_bench`:

- `32`-byte fragments, `16` fragments per streamed call (`512B` total)
  - batch ioctl: about `12.27 MiB/s`
  - streamed `writev`: about `18.58 MiB/s`
- `8`-byte fragments, `32` fragments per streamed call (`256B` total)
  - batch ioctl: about `7.52 MiB/s`
  - streamed `writev`: about `12.14 MiB/s`

Single-fragment check:

- `32B x 1`
  - batch ioctl: about `1.55 MiB/s`
  - streamed `writev`: about `1.40 MiB/s`

### Practical conclusion

1. The streamed-write path is now the best stable path for repeated `256-512` byte framed writes.
2. The batch ioctl still wins or ties for the tiniest single-fragment calls.
3. The cyclic-stream experiment remains off; it still is not stable enough to keep enabled.

## Blind MMIO FIFO push on April 2, 2026

### Problem

- The previous MMIO fast path still spent a large amount of time asking RP1 firmware for FIFO fill level before each write chunk.
- That mailbox round-trip dominated the `8B-512B` output cases, which is why setting `tx_mmio_max_words=128` without any other change was actively bad.

### Code change

- Added `tx_mmio_blind` to `rp1-pio.c`.
- When enabled, the MMIO TX path skips the FIFO-level query entirely and pushes words straight into the FIFO with `iowrite32_rep()`.
- This is intentionally experimental:
  - it assumes the state machine is actively consuming TX words
  - if the SM stalls, a caller can block behind the FIFO instead of getting a quick `-EAGAIN`

### Measured effect on `totem1`

Using:

- `tx_use_mmio=Y`
- `tx_mmio_max_words=128`
- `tx_batch_mmio_max_words=128`

With the old queried-MMIO path (`tx_mmio_blind=N`):

- `32B x 16`
  - batch ioctl: about `2.60 MiB/s`
  - streamed `writev`: about `19.90 MiB/s`
- `8B x 32`
  - batch ioctl: about `2.57 MiB/s`
  - streamed `writev`: about `10.96 MiB/s`

With blind MMIO (`tx_mmio_blind=Y`):

- `32B x 16`
  - scalar ioctl: about `46.73 MiB/s`
  - batch ioctl: about `125.64 MiB/s`
  - streamed `writev`: about `121.43 MiB/s`
- `8B x 32`
  - scalar ioctl: about `15.07 MiB/s`
  - batch ioctl: about `91.00 MiB/s`
  - streamed `writev`: about `89.08 MiB/s`
- Large streamed calls were effectively unchanged:
  - `4096B x 64`
    - batch ioctl: about `45.20 MiB/s`
    - streamed `writev`: about `45.52 MiB/s`

### Practical conclusion

1. On this machine, blind MMIO is the first change that materially breaks through the small-write latency ceiling.
2. The best-known profile is now:
   - `tx_mmio_blind=Y`
   - `tx_mmio_max_words=128`
   - `tx_batch_mmio_max_words=128`
   - plus the existing aligned/user-pages DMA settings for larger transfers.
3. This should be treated as a performance mode, not a universally safe default, because it trades bounded fallback behavior for raw FIFO push speed.

## Heap-backed blind MMIO staging on April 2, 2026

### Problem

- The first blind-MMIO implementation was still capped by stack-backed staging buffers.
- That meant the fast path topped out at about `512B-1KiB` calls even though direct FIFO writes were clearly beating the DMA path.

### Code change

- Moved MMIO staging from fixed stack arrays to a per-client heap-backed buffer in `rp1-pio.c`.
- Increased the MMIO staging ceiling in stages:
  - first to `4 KiB`
  - then to `16 KiB`
  - finally to `64 KiB` (`16384` words)
- Updated the mode helper so `optimized` now sets:
  - `tx_mmio_blind=Y`
  - `tx_mmio_max_words=16384`
  - `tx_batch_mmio_max_words=16384`
  - `tx_user_pages_min_bytes=65537`

### Measured effect on `totem1`

With blind MMIO and a `4 KiB` ceiling (`1024` words):

- `32B x 128` (`4 KiB` total)
  - batch ioctl: about `141.06 MiB/s`
  - streamed `writev`: about `141.18 MiB/s`

With blind MMIO and an `8 KiB` ceiling (`2048` words):

- `32B x 256` (`8 KiB` total)
  - batch ioctl: about `139.05 MiB/s`
  - streamed `writev`: about `140.47 MiB/s`

With blind MMIO and a `64 KiB` ceiling (`16384` words):

- `4096B x 16` (`64 KiB` total)
  - scalar ioctl: about `152.43 MiB/s`
  - batch ioctl: about `150.85 MiB/s`
  - streamed `writev`: about `150.90 MiB/s`
- `32B x 1024` (`32 KiB` total)
  - batch ioctl: about `138.58 MiB/s`
  - streamed `writev`: about `136.69 MiB/s`
- `32B x 512` (`16 KiB` total)
  - batch ioctl: about `139.01 MiB/s`
  - streamed `writev`: about `137.03 MiB/s`

The large multi-megabyte DMA stream stayed flat:

- standard `rp1_pio_dma_bench` run remained about `45.84 MiB/s / 48.07 MB/s`

### Practical conclusion

1. For this box, the fastest known output path is now blind MMIO for any TX call up to roughly `64 KiB`.
2. Direct user-pages DMA should now start above the MMIO ceiling, not at `16 KiB`, which is why the optimized user-pages threshold moved to `65537`.
3. The system now has two distinct best paths:
   - `<=64 KiB` framed writes: blind MMIO, around `139-151 MiB/s`
   - large bulk streams: aligned user-pages DMA, around `46 MiB/s`

## Chunked large MMIO on April 2, 2026

### Problem

- Even after the MMIO ceiling was raised to `64 KiB`, any single request larger than that still fell back to DMA.
- That preserved the old `~46 MiB/s` ceiling for the classic `4 MiB` bulk benchmark, despite the fact that `64 KiB` blind-MMIO requests were already running around `151 MiB/s`.

### Code change

- Added `tx_mmio_large` to `rp1-pio.c`.
- When enabled together with `tx_mmio_blind`, oversized TX requests are now broken into staging-buffer-sized MMIO chunks instead of falling back to DMA.
- Applied that to:
  - scalar `PIO_IOC_SM_XFER_DATA32`
  - batched vector MMIO
  - fd-bound `write()` / `writev()` streaming path
- Updated the optimized helper/profile to enable:
  - `tx_mmio_large=Y`

### Measured effect on `totem1`

Classic bulk benchmark (`rp1_pio_dma_bench`, `out_count=32`, `xfer_size=65532`, `data_bytes=4194304`):

- baseline:
  - about `44.77 MiB/s` / `46.94 MB/s`
- optimized with chunked large MMIO:
  - about `151.34 MiB/s` / `158.69 MB/s`

Large streamed write benchmark:

- `4096B x 1024` (`4 MiB` total)
  - scalar ioctl: about `152.27 MiB/s`
  - streamed `writev`: about `150.33 MiB/s`

### Practical conclusion

1. The old DMA bulk ceiling is gone on this host for output workloads that can tolerate aggressive blind MMIO.
2. The best-known output profile is now essentially “MMIO first, almost always”:
   - `tx_mmio_blind=Y`
   - `tx_mmio_large=Y`
   - `tx_mmio_max_words=16384`
   - `tx_batch_mmio_max_words=16384`
3. DMA is no longer the preferred path for long host-to-PIO output on this box; it is now mostly a fallback path.

### Extra sweep

- Tried increasing the internal MMIO chunk ceiling beyond `64 KiB` to `256 KiB`.
- On this host that did not improve either:
  - classic `4 MiB` bulk throughput, or
  - `4 MiB` streamed `writev` throughput.
- The optimized recommendation therefore stays at `16384` words (`64 KiB`) rather than the larger staging buffer.

## Cached mapped-user MMIO on April 2, 2026

### Problem

- After the blind-MMIO large path landed, contiguous userspace TX still did one extra copy:
  - `user -> kernel MMIO staging buffer -> FIFO`
- That was especially visible on contiguous `writev` / contiguous batched-ioctl cases around `16-64 KiB`, where the driver was already saturating the FIFO path but still paying `copy_from_user` into the staging buffer every call.

### Code change

- Added an experimental contiguous-user TX path in `rp1-pio.c`:
  - `tx_mmio_user_pages`
  - `tx_mmio_user_pages_min_bytes`
- For large contiguous TX buffers, the driver now:
  - reuses the existing cached pinned-user-pages map,
  - creates a contiguous kernel virtual mapping of those pages once,
  - feeds blind MMIO directly from that mapping instead of restaging the data.
- Applied that to:
  - scalar `PIO_IOC_SM_XFER_DATA32`
  - contiguous batched `PIO_IOC_SM_XFER_DATA32V`
  - contiguous fd-bound `write()` / `writev()`

### Measured effect on `totem1`

With:

- `tx_mmio_user_pages=Y`
- `tx_mmio_user_pages_min_bytes=16384`
- existing blind-MMIO profile still enabled:
  - `tx_mmio_blind=Y`
  - `tx_mmio_large=Y`
  - `tx_mmio_max_words=16384`
  - `tx_batch_mmio_max_words=16384`

Measured A/Bs:

- standard `rp1_pio_dma_bench` (`4 MiB`, `out_count=32`, `xfer_size=65532`)
  - mapped-user MMIO off: about `151.45 MiB/s`
  - mapped-user MMIO on: about `151.88-151.97 MiB/s`
- streamed `writev`, `4092B x 16` (`65472` bytes total)
  - off: about `150.90 MiB/s`
  - on: about `152.50 MiB/s`
- streamed `writev`, `32B x 1024` (`32 KiB` total)
  - off: about `137.57 MiB/s`
  - on: about `144.77 MiB/s`
- streamed `writev`, `32B x 512` (`16 KiB` total)
  - off: about `137.81 MiB/s`
  - on: about `146.02 MiB/s`

### Practical conclusion

1. The best-known profile on this host now includes cached mapped-user MMIO.
2. The useful crossover for this path is `16 KiB`, not `32 KiB` or `64 KiB`.
3. The win is largest on contiguous `writev` / contiguous batched TX in the `16-64 KiB` range, where it removes the remaining staging copy.

## Direct userspace FIFO mmap on April 2, 2026

### Problem

- Even after the blind-MMIO and mapped-user-MMIO work, the host still paid one syscall and one driver path selection per output call unless userspace stayed inside a single very large write.
- That penalty was still visible on the small-fragment end:
  - `4B x 32`
  - `32B x 16`
  - other low-latency framed outputs

### Code change

- Added a new UAPI query:
  - `PIO_IOC_SM_GET_FIFO_MAP_INFO`
- Added a new `rp1-pio` mmap mode:
  - `mmap(..., offset = returned mmap_offset)` maps the PIO register page that contains the TX/RX FIFO ports.
- Userspace can now:
  - claim an SM,
  - query the FIFO mapping,
  - `mmap()` the page,
  - write directly to the TX FIFO register with zero data-path syscalls.

This is a performance-oriented interface for this dedicated box, not a general-purpose safety-first API.

### Measured effect on `totem1`

Using the updated `rp1_pio_stream_write_bench` with:

```sh
sudo RP1_PIO_RUN_FIFO_MAP=1 /usr/local/bin/rp1-pio-bench-mode optimized \
    ./rp1_pio_stream_write_bench ...
```

Measured results:

- `4B x 32`
  - batch ioctl: about `70.94 MiB/s`
  - streamed `writev`: about `57.24 MiB/s`
  - direct FIFO mmap: about `152.50 MiB/s`
- `32B x 16`
  - batch ioctl: about `128.16 MiB/s`
  - streamed `writev`: about `118.29 MiB/s`
  - direct FIFO mmap: about `152.47 MiB/s`
- `32B x 512`
  - batch ioctl: about `146.74 MiB/s`
  - streamed `writev`: about `146.03 MiB/s`
  - direct FIFO mmap: about `152.50 MiB/s`
- `4092B x 16`
  - batch ioctl: about `152.49 MiB/s`
  - streamed `writev`: about `152.51 MiB/s`
  - direct FIFO mmap: about `152.49 MiB/s`

### Practical conclusion

1. Direct userspace FIFO mmap is now the best-known low-latency host-to-PIO output path on this box.
2. It removes essentially all syscall/data-path overhead and immediately reaches the same `~152.5 MiB/s` ceiling even for tiny framed outputs.
3. For large contiguous writes it does not beat the best existing blind-MMIO path; it simply reaches the same ceiling with a simpler userspace hot path.

## Write-combined FIFO mmap experiment on April 2, 2026

### Goal

- Try a write-combined userspace FIFO mapping to see whether looser CPU memory attributes can push the direct FIFO path past the stable `~152.5 MiB/s` ceiling.

### Code change

- Added a second FIFO mmap offset in the `PIO_IOC_SM_GET_FIFO_MAP_INFO` response for a write-combined mapping.
- Added benchmark support to compare:
  - normal direct FIFO mmap
  - write-combined direct FIFO mmap
- Added an experimental kernel-side sync hook:
  - `tx_sync_mmio_read_flush`
  - performs an MMIO read before `TX_SYNC` drain in case posted host writes need a readback to become visible.

### Result

- The write-combined mapping produced impossible headline rates, even after:
  - userspace store barriers per batch, and
  - the kernel-side sync readback experiment.
- Representative numbers were still in the `~0.8-5.5 GiB/s` range, which is not physically credible for this single-SM benchmark and means the mapping is not self-synchronizing in a way the current benchmark / sync path can trust.

### Practical conclusion

1. The write-combined FIFO mmap path is not a valid stable optimization in the current design.
2. The best stable host-to-PIO path remains:
   - normal direct FIFO mmap for tiny framed outputs
   - blind-MMIO / mapped-user-MMIO for the existing generic write paths
3. Do not treat the write-combined numbers as real throughput.

## Stream-write coalescing experiment on April 2, 2026

### Goal

- Improve the remaining small-write stream path without requiring application-side batching.
- Attack the real limiter for tiny `write()` / `writev()` calls: syscall rate.

### Code change

- Added a new module parameter in `rp1-pio`:
  - `tx_stream_coalesce_bytes`
- For fd-bound stream writes only, the driver now buffers sub-threshold writes in a per-client kernel buffer.
- Buffered bytes are flushed when:
  - the pending buffer reaches the threshold on a later call,
  - the next write would overflow the buffer,
  - `fsync()` / `PIO_IOC_SM_TX_SYNC` is called, or
  - the stream is torn down.

### Best found setting

- `tx_stream_coalesce_bytes=4096`

This is the best latency/throughput balance I found in quick testing. Larger values did not materially improve the already-batched paths, while `4096` helped the worst tiny-stream cases without regressing the large path.

### Measured results

With the current MMIO-heavy profile and `tx_sync_mmio_read_flush=N`:

- `writev 4B x 1`
  - baseline: about `5.31 MiB/s`
  - coalesce `4096`: about `6.46 MiB/s`
  - improvement: about `+21.6%`
- `writev 32B x 1`
  - baseline: about `34.44 MiB/s`
  - coalesce `4096`: about `40.00 MiB/s`
  - improvement: about `+16.1%`
- `writev 128B x 1`
  - baseline: about `84.72 MiB/s`
  - coalesce `4096`: about `91.51 MiB/s`
  - improvement: about `+8.0%`

For already-batched stream writes:

- `writev 32B x 16`
  - baseline: about `133.11 MiB/s`
  - coalesce `4096`: about `134.53 MiB/s`
- `writev 8B x 32`
  - baseline: about `103.11 MiB/s`
  - coalesce `4096`: about `109.40 MiB/s`
- `writev 4B x 32`
  - baseline: about `75.73 MiB/s`
  - coalesce `4096`: about `82.97 MiB/s`
- `writev 4092B x 16`
  - baseline: about `151.69 MiB/s`
  - coalesce `4096`: about `151.67 MiB/s`

### Practical conclusion

1. This is a real win for tiny stream writes.
2. It does not change the large-transfer ceiling; it mainly lifts the syscall-limited small-fragment regime.
3. It is safe to leave disabled in code by default and enable in runtime config when the box is dedicated to high-rate output.

## Ioctl-write coalescing experiment on April 2, 2026

### Goal

- Improve the remaining small-call scalar and `count=1` vector ioctl paths.
- Reuse the same basic idea as stream-write coalescing, but only where one syscall is still carrying very little payload.

### Code change

- Added a new module parameter in `rp1-pio`:
  - `tx_ioctl_coalesce_bytes`
- For TX ioctls that ultimately go through `PIO_IOC_SM_XFER_DATA32`, the driver can now buffer sub-threshold writes in a per-client kernel buffer and flush them on:
  - threshold reach,
  - capacity overflow,
  - `TX_SYNC`, or
  - client close.
- I also tried applying this to multi-fragment vector ioctls, but that regressed the already-batched path, so the final implementation only keeps the single-buffer case.

### Best found setting

- `tx_ioctl_coalesce_bytes=4096`

### Measured results

With the current MMIO-heavy profile and `tx_stream_coalesce_bytes=4096` already enabled:

- `scalar 4B x 1`
  - baseline: about `9.48 MiB/s`
  - coalesce `4096`: about `12.06 MiB/s`
  - improvement: about `+27.2%`
- `scalar 32B x 1`
  - baseline: about `53.98 MiB/s`
  - coalesce `4096`: about `62.71 MiB/s`
  - improvement: about `+16.2%`
- `scalar 128B x 1`
  - baseline: about `108.80 MiB/s`
  - coalesce `4096`: about `115.44 MiB/s`
  - improvement: about `+6.1%`

The same win shows up for the `batch` benchmark when `frags_per_call=1`, because that path falls back to the same single-buffer ioctl:

- `batch 4B x 1`
  - baseline: about `8.23 MiB/s`
  - coalesce `4096`: about `10.01 MiB/s`
- `batch 32B x 1`
  - baseline: about `48.79 MiB/s`
  - coalesce `4096`: about `55.27 MiB/s`
- `batch 128B x 1`
  - baseline: about `103.06 MiB/s`
  - coalesce `4096`: about `108.78 MiB/s`

For already-batched vector calls, throughput stayed effectively flat:

- `batch 32B x 16`
  - baseline: about `139.59 MiB/s`
  - coalesce `4096`: about `139.34 MiB/s`
- `batch 4B x 32`
  - baseline: about `90.51 MiB/s`
  - coalesce `4096`: about `94.58 MiB/s`

### Practical conclusion

1. This is a real win for tiny scalar and `count=1` vector ioctls.
2. It does not change the big `~152 MiB/s` framed-output ceiling.
3. The useful setting is `4096`; larger thresholds did not improve the already-batched cases.

## TX slot-floor experiment on April 2, 2026

### Goal

- Keep the DMA path from fragmenting into small descriptors when userspace
  configures a small `xfer_size`.
- Do it without forcing userspace to know the best RP1-facing slot size.

### Kernel change

- Added `tx_slot_floor_bytes` to `drivers/misc/rp1-pio.c`.
- The driver now rounds each TX DMA slot up to at least that size internally,
  while keeping the existing API and transfer calls unchanged.
- This only matters on DMA-backed paths. The blind-MMIO fast path ignores it.

### Measured effect on `totem1`

- Test path:
  - DMA-only `align` mode
  - `tx_use_mmio=0`
  - `tx_slot_floor_bytes=0` vs `262144`
- For `out_count=1`, `xfer_size=65532`, `buf_count=4`:
  - `0`: about `45.62 MiB/s`
  - `262144`: about `45.89 MiB/s`
  - result: small gain, roughly `+0.6%`
- For `out_count=1`, `xfer_size=4096`, `buf_count=4`:
  - `0`: about `42.44 MiB/s`
  - `262144`: about `45.89 MiB/s`
  - result: meaningful gain, about `+8.1%`
- For `out_count=32`, `xfer_size=4096`, `buf_count=4`:
  - `0`: about `42.02 MiB/s`
  - `262144`: about `45.92 MiB/s`
  - result: meaningful gain, about `+9.3%`

### Practical conclusion

1. `tx_slot_floor_bytes=262144` is worth keeping as an experimental fast-path
   setting for DMA fallback cases, especially when userspace configures small
   transfer chunks.
2. It is not the main reason the current `optimized` profile reaches
   `~151 MiB/s`; that comes from the blind-MMIO output path.
3. On this box, it is reasonable to include `tx_slot_floor_bytes=262144` in the
   fast profile because the memory cost is acceptable and the knob is harmless
   on the MMIO-dominant path while improving DMA fallback behavior.

## Stream-ring zero-copy submit experiment on April 2, 2026

### Goal

- Make the existing `mmap` stream-ring API (`SM_SET_STREAM` +
  `SM_GET_STREAM_INFO` + `SM_STREAM_COMMIT`) a real fast path instead of a
  convenience API.
- Remove the redundant copy in the non-cyclic commit path.

### Kernel change

- `rp1_pio_sm_stream_commit_user()` now:
  - skips the old self-copy path for mapped ring slots
  - prefers synchronous MMIO directly from the mapped internal TX slot when the
    stream queue is idle
  - falls back to the queued DMA submission path only when needed to preserve
    ordering with already in-flight DMA work
- This keeps the ring semantics intact while making the common `mmap` stream
  path zero-copy in the fast profile.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - `RP1_PIO_RUN_MMAP=1`
  - benchmark tool `rp1_pio_stream_write_bench`

- Before loading the rebuilt current module, the installed module on the box
  measured roughly:
  - `4092B x 16`
    - `writev`: about `89.20 MiB/s`
    - `mmap`: about `88.28 MiB/s`
  - `32B x 16`
    - `writev`: about `63.29 MiB/s`
    - `mmap`: about `64.12 MiB/s`

- After loading the rebuilt current module with the zero-copy stream-submit
  path:
  - `4092B x 16`
    - `batch`: about `150.95 MiB/s`
    - `writev`: about `150.87 MiB/s`
    - `mmap`: about `150.14 MiB/s`
  - `32B x 16`
    - `batch`: about `129.30 MiB/s`
    - `writev`: about `119.36 MiB/s`
    - `mmap`: about `128.84 MiB/s`

### Practical conclusion

1. The stream-ring API is now a serious fast path; it no longer lags far behind
   the other optimized TX interfaces.
2. In the fast profile, `mmap` stream output is now effectively tied with the
   best existing batch/writev paths for framed output.
3. This is a real architectural improvement because it upgrades the kernel-owned
   ring path instead of only adding another specialized ioctl.

## Small-vector batch fast path on April 2, 2026

### Goal

- Reduce `PIO_IOC_SM_XFER_DATA32V` overhead for the common small-batch cases.
- Avoid `kvmalloc/kvfree` on every call when the vector count is modest.

### Kernel change

- `rp1_pio_sm_xfer_data32v_user()` now uses a small on-stack vector array for
  counts up to `64`, and only falls back to `kvmalloc()` for larger batches.
- This leaves the existing transfer logic intact and only trims per-call setup
  cost on the hot path.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - benchmark tool `rp1_pio_stream_write_bench`
  - compare immediate pre-patch module backup vs rebuilt current module
- For `32B x 16`:
  - previous module: about `129.29 MiB/s`
  - current module: about `130.86 MiB/s`
  - result: about `+1.2%`

### Practical conclusion

1. This is a small but real latency/throughput win for the vector ioctl path.
2. It does not change the bulk ceiling, but it is cheap enough to keep.
3. The `writev` path still does not benefit from cached pinned-user MMIO in this
   profile; lowering `tx_mmio_user_pages_min_bytes` to match the tiny-frame case
   did not beat the plain optimized configuration.

## Contiguous `writev` MMIO fast path on April 2, 2026

### Goal

- Reduce the remaining gap between `writev` and the already-optimized
  `batch`/`mmap` paths for small framed output.
- Reuse the existing flat-user-buffer MMIO helper when a fragmented `iovec`
  payload is actually contiguous in userspace.

### Kernel change

- `rp1_pio_file_write_iter()` now tries `rp1_pio_sm_tx_user_mmio()` for
  contiguous user-backed iterators after the cached-user-pages MMIO attempt.
- That lets contiguous `writev` payloads go through the flat `copy_from_user`
  MMIO path instead of always paying the more general `copy_from_iter` chunking
  path.

### Helper change

- `rp1_pio_bench_mode.sh` now explicitly resets:
  - `tx_stream_use_cyclic=0`
  - `tx_stream_cyclic_period_bytes=0`
- That prevents benchmarks from inheriting stale cyclic-stream settings from
  earlier experiments.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - benchmark tool `rp1_pio_stream_write_bench`
  - compare the installed pre-patch module vs rebuilt current module
- For `32B x 16`:
  - previous module: about `118.72 MiB/s`
  - current module: about `122.62 MiB/s`
  - result: about `+3.3%`
- For `4B x 32`:
  - previous module: about `57.65 MiB/s`
  - current module: about `63.93 MiB/s`
  - result: about `+10.9%`
- The paired `batch` numbers stayed essentially flat, which is what we want:
  - `32B x 16`: about `130.80 -> 130.74 MiB/s`
  - `4B x 32`: about `78.65 -> 78.69 MiB/s`

### Practical conclusion

1. This is a targeted `writev` win, not a generic throughput change.
2. It is worth keeping because it improves the plain streaming syscall path
   without regressing the already-fast `batch` and `mmap` interfaces.
3. The cyclic stream-ring path is still not fit for use; even after fixing one
   accounting issue it continued to time out under simple `4096 x 16` tests, so
   it remains disabled.

## Non-contiguous `writev` vector fast path on April 2, 2026

### Goal

- Speed up genuinely fragmented `writev` traffic, not just the easy case where
  the `iovec` entries point into one contiguous userspace buffer.
- Route non-contiguous user-backed iterators through the same vector MMIO /
  direct-DMA submission path already used by `PIO_IOC_SM_XFER_DATA32V`.

### Kernel change

- `rp1_pio_file_write_iter()` now preserves the original `total_bytes` value,
  keeps the existing contiguous-buffer fast path, and then tries
  `rp1_pio_sm_tx_user_vec()` when the iterator is user-backed and expands to
  more than one fragment.
- This avoids dropping fragmented `writev` into the generic `copy_from_iter()`
  chunking path first.
- While testing this, I hit and fixed a correctness bug: the contiguous-iterator
  probe zeros its output length when the iterator is not contiguous, so the new
  path must use a separate `contig_bytes` variable instead of reusing
  `total_bytes`.

### Benchmark change

- `rp1_pio_stream_write_bench` now accepts `RP1_PIO_FRAG_STRIDE`.
- With `RP1_PIO_FRAG_STRIDE > frag_bytes`, the benchmark spaces fragments apart
  in memory so `writev` is truly non-contiguous while preserving the same
  logical payload size per call.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - compare pre-patch module backup vs rebuilt current module
  - benchmark tool `rp1_pio_stream_write_bench` with
    `RP1_PIO_FRAG_STRIDE=64`
- For `32B x 256`:
  - previous module: about `43.32 MiB/s`
  - current module: about `128.13 MiB/s`
  - result: about `+196%`
- For `4B x 1024`:
  - previous module: about `40.79 MiB/s`
  - current module: about `62.17 MiB/s`
  - result: about `+52%`
- Contiguous `writev` stayed flat:
  - `32B x 256`, `RP1_PIO_FRAG_STRIDE=32`: about `143.64 MiB/s`

### Practical conclusion

1. The new fast path is worth keeping, but only for real fragmented `writev`
   traffic.
2. It does not change the contiguous ceiling because the contiguous path was
   already good.
3. `RP1_PIO_FRAG_STRIDE` is useful for future benchmarking because the old tool
   could only prove contiguous `writev`, which hid this entire class of wins.

## Reusable vector scratch on April 2, 2026

### Goal

- Remove repeated `kvmalloc/kvfree` churn from large vector submissions.
- Reuse storage for both:
  - `PIO_IOC_SM_XFER_DATA32V`
  - fragmented `write_iter`

### Kernel change

- `rp1_pio_client` now carries a reusable `xfer_vecs` buffer protected by
  `vec_lock`.
- Small vectors still use on-stack storage.
- Large vectors now borrow the per-client scratch buffer instead of allocating
  and freeing a temporary array on every call.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - compare the previous installed module vs rebuilt current module
  - benchmark tool `rp1_pio_stream_write_bench`
- For non-contiguous `4B x 1024` (`RP1_PIO_FRAG_STRIDE=64`):
  - previous module: about `61.37 MiB/s`
  - current module: about `62.22 MiB/s`
  - result: about `+1.4%`
- For non-contiguous `32B x 256`:
  - previous module: about `128.06 MiB/s`
  - current module: about `128.08 MiB/s`
  - result: effectively flat
- For contiguous `32B x 256`:
  - previous module: about `141.81 MiB/s`
  - current module: about `143.64 MiB/s`
  - result: small positive movement, roughly `+1.3%`

### Practical conclusion

1. The scratch cache is cheap enough to keep.
2. It is not a headline win by itself, but it trims setup overhead and does not
   regress the hot paths I tested.

## Adaptive dense-iovec coalescing on April 2, 2026

### Goal

- Keep the existing `4 KiB` stream coalesce behavior for ordinary writes.
- Give extremely dense fragmented `writev` calls a larger pending window,
  because those calls benefit more from one coalesced copy than from rewalking
  hundreds or thousands of fragments on every syscall.

### Kernel change

- `rp1_pio_file_write_iter()` now uses `rp1_pio_stream_coalesce_threshold()`.
- For ordinary writes it keeps using `tx_stream_coalesce_bytes`.
- For `iovec` streams with at least `256` fragments, it raises the effective
  coalesce threshold to `8 KiB`.

### Measured effect on `totem1`

- Test path:
  - `optimized` mode
  - compare the scratch-cache module vs the new adaptive-coalesce module
  - benchmark tool `rp1_pio_stream_write_bench`
- For non-contiguous `4B x 1024` (`RP1_PIO_FRAG_STRIDE=64`):
  - previous module: about `62.24 MiB/s`
  - current module: about `93.21 MiB/s`
  - result: about `+49.7%`
- For contiguous `32B x 16`:
  - previous module: about `122.76 MiB/s`
  - current module: about `122.42 MiB/s`
  - result: effectively flat for this box
- For contiguous `32B x 256`:
  - previous module: about `143.44 MiB/s`
  - current module: about `143.58 MiB/s`
  - result: flat
- For non-contiguous `32B x 256`:
  - previous module: about `128.08 MiB/s`
  - current module: about `128.03 MiB/s`
  - result: flat

### Practical conclusion

1. This is the real win from this round.
2. It materially improves the pathological “many tiny fragments per syscall”
   case without globally increasing the coalesce threshold.
3. The adaptive rule is narrow enough that it did not show meaningful regressions
   in the ordinary framed-output cases I rechecked.

## Ablation summary on April 2, 2026

### Scope

- Goal: quantify how much of the measured throughput comes from each major
  kernel-side change instead of relying on historical anecdotes.
- Test host: `totem1`
- Benchmarks:
  - `rp1_pio_dma_bench` for DMA-only attribution
  - `rp1_pio_stream_write_bench` for contiguous and fragmented stream writes

### DMA-only path

- Small DMA chunk case, `xfer_size=4096`, `buf_count=1`, MMIO disabled:
  - baseline (`tx_align_128b=0`, `tx_slot_floor_bytes=0`): `42.22 MiB/s`
  - align only: `42.22 MiB/s`
  - align + slot floor (`262144`): `45.84 MiB/s`
- Misaligned DMA chunk case, `xfer_size=65532`, `buf_count=1`, MMIO disabled:
  - baseline: `45.27 MiB/s`
  - align only: `45.61 MiB/s`
  - align + slot floor: `45.83 MiB/s`

### Contiguous stream path

- Medium contiguous stream, `32B x 256`, `frag_stride=32`:
  - DMA fallback (`tx_use_mmio=0`): `43.33 MiB/s`
  - checked MMIO (`blind=0`): `2.58 MiB/s`
  - blind MMIO (`blind=1`, `large=0`): `143.45 MiB/s`
  - blind MMIO + large (`blind=1`, `large=1`): `143.61 MiB/s`
- Large contiguous stream, `65532B x 2`, `frag_stride=65532`:
  - DMA fallback: `45.41 MiB/s`
  - checked MMIO (`blind=0`, `large=0`): `45.40 MiB/s`
  - blind MMIO (`blind=1`, `large=0`): `45.40 MiB/s`
  - blind MMIO + large (`blind=1`, `large=1`): `151.23 MiB/s`

### Fragmented stream path

- Moderate fragmented stream, `32B x 256`, `frag_stride=64`:
  - generic blind-MMIO path (`tx_stream_use_vec=0`): `140.47 MiB/s`
  - routed vector path, vector MMIO disabled: `38.46 MiB/s`
  - routed vector path + vector MMIO: `128.12 MiB/s`
- Dense tiny fragmented stream, `4B x 1024`, `frag_stride=64`:
  - generic blind-MMIO path (`tx_stream_use_vec=0`): `93.76 MiB/s`
  - routed vector path, vector MMIO disabled: `28.11 MiB/s`
  - routed vector path + vector MMIO: `62.19 MiB/s`
  - routed vector path + vector MMIO + dense-iovec coalescing: `93.37 MiB/s`
- Larger fragmented stream, `4096B x 32`, `frag_stride=8192`:
  - route off: `150.73 MiB/s`
  - route on: `150.82 MiB/s`

### Final conclusions

1. The final `~143 MiB/s` class result is primarily the blind MMIO path, not
   the DMA path.
2. `tx_mmio_large` is only a big lever once a single contiguous call exceeds
   the `64 KiB` MMIO window.
3. Under the current blind-MMIO implementation, `tx_stream_use_vec` is no
   longer a net win on the fragmented cases I tested. It is now disabled by
   default and the optimized modprobe config on `totem1` explicitly sets
   `tx_stream_use_vec=0`.
4. The adaptive dense-iovec coalescer remains useful as a path-local recovery
   mechanism, but with `tx_stream_use_vec=0` the generic fragmented write path
   is already as fast or faster on the tested workloads.
