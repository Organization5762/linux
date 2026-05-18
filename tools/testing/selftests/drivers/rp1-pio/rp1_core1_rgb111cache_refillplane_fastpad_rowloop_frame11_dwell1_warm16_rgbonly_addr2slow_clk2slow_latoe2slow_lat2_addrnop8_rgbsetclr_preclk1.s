/*
 * True hzeller-style RGB11111111111 probe.
 *
 * Source at SHARED_RGB111_BASE is 3 words per column/row-pair:
 *   w0: upper R[10:0], upper G[10:0], upper B[9:0]
 *   w1: upper B[10], lower R[10:0], lower G[10:0], lower B[8:0]
 *   w2: lower B[10:9]
 */
.equ STATUS_MAGIC,        0x52313131 /* R111 */
.equ PLANE_COUNT,         11
.equ RGB111_DWELL_BASE,   1
.equ SHARED_RGB111_BASE,  0x2000a000
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_RGB111_EXPAND_CACHE, 1
.equ USE_RGB111_ROW_MAJOR_EXPAND_CACHE, 1
.equ USE_RGB111_WEIGHTED_DWELL, 1
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_REGCOUNT_RGB_SETCLR, 1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
