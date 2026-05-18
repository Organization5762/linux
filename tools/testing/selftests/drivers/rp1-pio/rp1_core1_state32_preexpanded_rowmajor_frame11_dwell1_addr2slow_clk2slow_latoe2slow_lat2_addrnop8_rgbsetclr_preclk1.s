/*
 * Naive pre-expanded STATE32 PWM11 scanner.
 *
 * Source at SHARED_STATE32_BASE is row-major:
 *   row 0, planes 0..10, 64 words each; then row 1, ...
 * Each word contains only RGB bits. The scanner owns address, OE, LAT and CLK.
 */
.equ STATUS_MAGIC,        0x53313252 /* S12R */
.equ PLANE_COUNT,         11
.equ DWELL_ITERS,         1
.equ SHARED_STATE32_BASE, 0x2000c000
.equ STATE32_BASE,        0x10002000
.equ USE_STATE32_PREEXPANDED_ROW_MAJOR, 1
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
