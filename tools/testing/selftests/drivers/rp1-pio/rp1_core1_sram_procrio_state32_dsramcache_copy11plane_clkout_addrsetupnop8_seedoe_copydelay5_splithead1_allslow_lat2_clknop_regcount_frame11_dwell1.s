/*
 * All-slow copydelay5 probe with a split head loop: the first copy11 burst gets
 * one extra NOP, then the bulk copy runs without a per-burst threshold test.
 */
.equ STATUS_MAGIC,        0x53374e53 /* S7NS all slow splithead1 */
.equ PLANE_COUNT,         3
.equ DWELL_ITERS,         1
.equ LAT_PULSE_NOPS,      2
.equ COPY11_STORE_DELAY_NOPS, 5
.equ COPY11_SPLIT_HEAD_EXTRA_DELAY_NOPS, 1
.equ COPY11_SPLIT_HEAD_EXTRA_DELAY_COUNT, 1
.equ ROW_CACHE_SRC,       0x2000ff00
.equ ROW_CACHE_COUNT,     0x2000ff04
.equ ROW_CACHE_PLANE_COUNT, 0x2000ff08
.equ SHARED_STATE32_BASE, 0x20009000
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_PLANE_SRC_PTR,   1
.equ USE_COPY11,          1
.equ USE_LOW_PREFETCH4,   1
.equ USE_CLK_IN_OUT_R5,   1
.equ USE_CLK_OUT_NOP,     1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_ROW_ADDR_SETUP_NOP8, 1
.equ PAD_CTRL,            0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
