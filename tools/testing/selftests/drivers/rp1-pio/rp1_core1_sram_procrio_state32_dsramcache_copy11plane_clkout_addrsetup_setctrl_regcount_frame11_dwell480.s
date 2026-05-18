/*
 * STATE32 control experiment that keeps the copy11 ordered-CLK scan path but
 * routes LAT and OE transitions through explicit SET/CLR operations instead of
 * deriving them from the final shifted pixel word in r11.
 */
.equ STATUS_MAGIC,        0x53374330 /* S7C0 */
.equ DWELL_ITERS,         480
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_COPY11,          1
.equ USE_LOW_PREFETCH4,   1
.equ USE_CLK_IN_OUT_R5,   1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_LAT_SETCLR,      1
.equ USE_OE_SETCLR,       1
.equ USE_LAT_LOW_GUARD,   1

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
