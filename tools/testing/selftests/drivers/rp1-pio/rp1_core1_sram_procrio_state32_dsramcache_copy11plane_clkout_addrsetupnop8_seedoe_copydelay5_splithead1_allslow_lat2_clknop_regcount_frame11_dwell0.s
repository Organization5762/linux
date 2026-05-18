/*
 * Preferred all-slow splithead1 waveform with dwell removed. This tests whether
 * the one-iteration OE-active dwell is still buying signal margin after the
 * row-boundary fixes, or whether it can be reclaimed for speed.
 */
.equ STATUS_MAGIC,        0x53374e61 /* S7Na all slow splithead1 dwell0 */
.equ DWELL_ITERS,         0
.equ LAT_PULSE_NOPS,      2
.equ COPY11_STORE_DELAY_NOPS, 5
.equ COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS, 1
.equ COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT, 1
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_COPY11,          1
.equ USE_LOW_PREFETCH4,   1
.equ USE_CLK_IN_OUT_R5,   1
.equ USE_CLK_OUT_NOP,     1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_ROW_ADDR_SETUP_NOP8, 1
.equ PAD_CTRL,            0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
