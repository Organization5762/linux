/*
 * Constant red CLK-only row probe with two high-hold and two low-hold NOPs,
 * retuned close to 300 Hz.
 */
.equ STATUS_MAGIC,        0x52365368 /* R6Sh */
.equ DWELL_ITERS,         214
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_RGB6_EXPAND_CACHE, 1
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_REGCOUNT_RGB_SETCLR, 1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_CONST_RGB_CLKONLY, 1
.equ CONST_RGB_BITS,      ((1 << 5) | (1 << 12))
.equ CONST_RGB_CLK_HIGH_NOP2, 1
.equ CONST_RGB_CLK_LOW_NOP2, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
