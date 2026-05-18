/*
 * Ordered-CLK addrsetupnop4 candidate that forces OE-high into copied shift
 * words so the row-tail state is blanked after the final pixel word.
 */
.equ STATUS_MAGIC,        0x53374634 /* S7F4 */
.equ DWELL_ITERS,         480
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_COPY11,          1
.equ USE_LOW_PREFETCH4,   1
.equ USE_CLK_IN_OUT_R5,   1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_ROW_ADDR_SETUP_NOP4, 1
.equ USE_COPY_FORCE_OE,   1

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
