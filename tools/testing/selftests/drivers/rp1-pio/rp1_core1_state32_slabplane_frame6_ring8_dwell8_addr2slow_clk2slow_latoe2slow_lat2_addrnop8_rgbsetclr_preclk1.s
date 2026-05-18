/*
 * Eight-slot row-plane slab cache, PWM6, 64x64.
 *
 * Each slot contains one row-pair and one bitplane:
 *   descriptor: slab_index = bitplane * 32 + row_pair
 *   data: 64 u32 GPIO RGB masks
 *
 * The scanner derives row address and dwell from slab_index, so scan order is
 * deterministic in the RP1 worker rather than encoded as a row-pair batch.
 */
.equ STATUS_MAGIC,        0x53503638 /* SP68 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000c000
.equ SLAB_SLOT_STRIDE,    272
.equ SLAB_RING_MASK,      7
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_SLAB_PLANE_STREAM, 1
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
