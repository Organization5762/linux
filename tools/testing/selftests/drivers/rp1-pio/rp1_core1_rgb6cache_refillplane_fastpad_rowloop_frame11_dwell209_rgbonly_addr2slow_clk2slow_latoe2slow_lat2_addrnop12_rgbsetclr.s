/*
 * Same widened addrnop12 RGB6 rowloop as the dwell213 guard probe, but lower
 * dwell by four ticks so the extra row-boundary guard is roughly budget-neutral
 * against the 1200 FPS target.
 */
.equ STATUS_MAGIC,        0x5236536d /* R6Sm */
.equ DWELL_ITERS,         209
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_RGB6_EXPAND_CACHE, 1
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_REGCOUNT_RGB_SETCLR, 1
.equ USE_ROW_ADDR_STAGE_NOP4, 1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
