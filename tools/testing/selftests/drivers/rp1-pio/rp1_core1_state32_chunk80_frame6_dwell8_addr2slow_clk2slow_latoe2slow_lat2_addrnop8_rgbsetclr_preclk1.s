/*
 * Single large expanded chunk, PWM6, 64x64.
 *
 * The host publishes up to 80 consecutive row-plane records in one SRAM chunk:
 *   slab_index = bitplane * 32 + row_pair
 *   record = 64 u32 RGB masks
 *
 * This is a stepping stone toward an autonomous RP1 prefetcher: the scanner
 * owns address/plane iteration within a large SRAM-resident chunk.
 */
.equ STATUS_MAGIC,        0x43483638 /* CH68 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000a000
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_CHUNK_STREAM, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 8
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
