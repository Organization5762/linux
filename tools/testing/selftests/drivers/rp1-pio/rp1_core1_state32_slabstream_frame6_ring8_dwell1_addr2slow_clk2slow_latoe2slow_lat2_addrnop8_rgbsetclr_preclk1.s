/*
 * Eight-slot expanded row-pair slab ring, PWM6, 64x64.
 *
 * This keeps the ring above the copied payload at 0xc000 while using the same
 * corrected slab copy path as the PWM11 experiment.
 */
.equ STATUS_MAGIC,        0x53365288 /* S6R. */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000c000
.equ SLAB_SLOT_STRIDE,    1552
.equ SLAB_RING_MASK,      7
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_SLAB_STREAM, 1
.equ USE_SLAB_INTERNAL_ROW_COUNTER, 1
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
