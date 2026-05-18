# RP1 HUB75 Shared SRAM Layout Notes

This note is the offline contract for choosing RP1 shared-SRAM offsets for the
Pi 5 HUB75 core1 scanners. Validate new candidates with
`./rp1_sram_layout_check.py` before running hardware.

The checker is intentionally a known-issue gate, not just a byte-range
calculator. The first lines to read are `pipeline_check=OK` or
`pipeline_check=ISSUES`, followed by named issue IDs with evidence and
guidance.

## Sources Audited

| Source | SRAM assumptions |
| --- | --- |
| `rp1_core1_launch_mem.c` | Loads the launcher at `0x20007000`, clears launch count at `0x20007020`, loads payload at `0x20008000`, clears/polls status at `0x200080f0`, temporarily edits the feature table at `0x20005928`, and uses firmware shmem `0x2000ff00..0x2000ffff`. |
| `rp1_hub75_run_candidate.sh` | Defaults to status `0x80f0`, counter `0x80f4`, control `0x80f8`, seed offset `0xc000`, and seed stride variants from `2048` to `24576`. |
| `rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s` | Copies hot text from shared SRAM to local ISRAM `0x10000000` before the scanner loop; uses local DSRAM `0x10002000`; defaults row/cache/debug slots at `0x200080d0..0x200080eb`; defaults worker status/counter/control at `0x200080f0..0x200080fb`; defaults DMA source/status/count slots at `SHARED_SLAB_BASE + 0..0x0f`. |
| DMA wrappers | `async8` uses 8-record chunks: `8 * 256 * 4 = 0x2000` bytes each. `async16` uses 16-record chunks: `0x4000` bytes each. `dmachunk24` uses one 24-record chunk: `0x6000` bytes. |

## Phase Model

| Phase | Hard unsafe ranges | Conditional / reusable ranges |
| --- | --- | --- |
| Before launch | `0x20000000..0x20005fff`, `0x20007000..0x20007fff`, `0x20008000..payload_end`, `0x2000ff00..0x2000ffff` | `0x20006000..0x20006fff` remains experimental and should not hold frame/DMA buffers. |
| During launch/callback | Same as before launch, plus active feature-table patch at `0x20005928..0x20005937` and firmware mailbox traffic at `0x2000ff00..0x2000ffff` | Do not write DMA buffers into payload or launch pages before the payload has branched to ISRAM. |
| After branch to ISRAM | Firmware low state and firmware shmem remain hard reserved. Worker status/counter/control slots are hard reserved wherever the wrapper places them. | Payload load SRAM can be reused only after the copy and branch. Launch page can be reused only if no relaunch/callback is expected while scanning. |
| Active scan | Firmware low state, firmware shmem, worker slots, row-cache/debug slots, DMA source/status/count slots, and DMA buffers are hard reserved | Payload/launch reuse is layout-specific; the checker models it explicitly. |

## Recent Layout Results

| Layout | Result | Reason |
| --- | --- | --- |
| `async8-current` | Passes with assumed payload `<= 0x3000` | Control at `0x2000b800`; buffers `0x2000b810..0x2000d80f` and `0x2000d810..0x2000f80f` avoid firmware shmem and active worker slots. |
| `failed-async16-6000-a000-b800` | Fails | `0x2000a000..0x2000dfff` overlaps `0x2000b800..0x2000f7ff`; control at `0x20006000` is only a warning but still unproven. |
| `failed-async16-6000-a000-e800` | Fails | Second 16 KiB buffer leaves the SRAM window and crosses firmware shmem. |
| `failed-async16-6000-a000-f000` | Fails | Second 16 KiB buffer leaves the SRAM window and crosses firmware shmem. |
| `dmachunk24-9000-f000` | Passes as a single-buffer post-branch layout | One `0x6000` byte buffer at `0x20009000..0x2000efff`, control at `0x2000f000..0x2000f00f`. |
| `proposed-safe-async16-after-branch` | Passes with staging caveats | Buffer A `0x20007000..0x2000afff`, buffer B `0x2000bf00..0x2000feff`, control `0x2000b800..0x2000b80f`, status/counter/control moved to `0x2000b820..0x2000b82b`. Requires no DMA writes until after the ISRAM branch and no relaunch while the scan owns the launch page. |

## Known Issue IDs

| Issue ID | Meaning |
| --- | --- |
| `ACTIVE_SCAN_RANGE_COLLISION` | Two active-scan SRAM ranges overlap. This catches the `0xa000` + `0xb800` async16 failure. |
| `ACTIVE_SCAN_STATUS_COLLISION` | A DMA buffer overlaps worker status, counter, control, row-cache, debug, or DMA source/status slots. |
| `FIRMWARE_FEATURE_TABLE_OVERWRITE` | A range overlaps the observed firmware feature table at `0x20005928..0x20005937`. |
| `FIRMWARE_LOW_STATE_OVERWRITE` | A range overlaps `0x20000000..0x20005fff`, where firmware/vector/feature-table state lives. |
| `FIRMWARE_SHMEM_OVERWRITE` | A range overlaps firmware mailbox `0x2000ff00..0x2000ffff`. This catches the `0xe800`/`0xf000` async16 tail failures. |
| `LAUNCH_PAGE_REUSE_REQUIRES_NO_RELAUNCH` | A buffer reuses `0x20007000..0x20007fff`; safe only after branch to ISRAM and only if no relaunch/callback can occur. |
| `LOW_SRAM_UNPROVEN` | A range uses `0x20006000..0x20006fff`; this is warning-only until a focused probe proves it safe. |
| `PAYLOAD_OVERWRITES_FIRMWARE_SHMEM` | Payload itself reaches the firmware shmem page. |
| `PRE_ISRAM_DMA_OVERWRITE` | DMA/control writes are modeled before branch to ISRAM and overlap firmware, launcher, or payload memory. |
| `SRAM_RANGE_OUT_OF_BOUNDS` | A range leaves the `0x20000000..0x2000ffff` shared SRAM window. |

Example:

```sh
./rp1_sram_layout_check.py \
  --asm rp1_core1_state32_dmaasync16_wait_cols256_frame6_dwell8_addr2slow_clk2slow_latoe2slow_lat2_addrnop8_rgbsetclr_preclk1.s \
  --payload-size 0x6000 \
  --preset async8-current \
  --name asm-async16-wait
```

That current wrapper reports `pipeline_check=ISSUES` because its
`DMA_CHUNK_DATA_BASE=0x20000000` puts active DMA buffers in firmware low SRAM.

## Saleae Structure Expectations

For the 4-panel, 256x64, PWM6/STATE32 path:

| Signal structure | Expected behavior |
| --- | --- |
| CLK per LAT | Exactly `256` CLK rising edges between LAT pulses. |
| Row-major cadence | For row-major `row, plane` records, address stays on the same row for six planes, then advances to the next row: `0,0,0,0,0,0,1,1,...`. |
| OE/LAT relation | LAT should occur while OE is blank/high; OE should go active/low only for dwell and return blank/high before the next shift/latch boundary. |
| Shift interval | During the 256 RGB shift clocks, address, LAT, and OE should not change; only RGB and CLK should move. |
| Boundary checks | Ignore the first and last partial LAT interval in captures, then fail on bad clock count, LAT while unblanked, missing OE active period, address/control edges during shift, or wrong row cadence. |
