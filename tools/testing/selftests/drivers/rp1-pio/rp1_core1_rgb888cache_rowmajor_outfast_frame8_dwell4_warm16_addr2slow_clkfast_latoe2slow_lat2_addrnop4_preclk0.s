/*
 * RGB888 row-major PWM probe tuned for Pi5/RP1 RIO.
 *
 * This variant avoids the conservative RGB set/clear shifter. It expands each
 * row/plane into full RIO_OUT words, then forces the whole GPIO bundle high/low
 * with direct output writes while keeping only a small address-stage guard.
 */
.equ STATUS_MAGIC,        0x52385246 /* R8RF */
.equ PLANE_COUNT,         8
.equ RGB888_DWELL_BASE,   4
.equ RGB888_SOURCE_WARMUP_WORDS, 16
.equ SHARED_RGB888_BASE,  0x2000bf00
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_RGB888_ROW_MAJOR_EXPAND_CACHE, 1
.equ USE_RGB888_ROW_MAJOR_OUT, 1
.equ USE_RGB888_WEIGHTED_DWELL, 1
.equ USE_CLK_IN_OUT_R5,   1
.equ USE_ROW_ADDR_STAGE_NOP4, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x43
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
