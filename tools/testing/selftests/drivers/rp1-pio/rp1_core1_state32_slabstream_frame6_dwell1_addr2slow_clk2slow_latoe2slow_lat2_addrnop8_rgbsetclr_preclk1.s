/*
 * Single-slab STATE32 PWM6 scanner.
 *
 * Shared SRAM at SHARED_SLAB_BASE contains an eight-slot row-pair slab ring.
 * The host can publish up to eight row-pair slabs ahead, but never overwrites a
 * slot until core_seq has advanced past that slot.
 */
.equ STATUS_MAGIC,        0x53384c42 /* S8LB */
.equ PLANE_COUNT,         11
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000a000
.equ SLAB_SLOT_STRIDE,    2832
.equ SLAB_RING_MASK,      7
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_SLAB_STREAM, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 1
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
