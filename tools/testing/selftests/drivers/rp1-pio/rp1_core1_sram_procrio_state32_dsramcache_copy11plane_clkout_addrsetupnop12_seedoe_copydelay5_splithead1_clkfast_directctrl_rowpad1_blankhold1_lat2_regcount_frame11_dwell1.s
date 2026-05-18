/*
 * Splithead1 clkfast/directctrl rowpad1+addrsetup12 probe with one extra hold
 * NOP after OE blanking before the next row starts. This tests whether pushing
 * next-row address work farther from the prior row tail reduces Logic-visible
 * victim chatter without changing the row-end CLK->LAT handoff.
 */
.equ STATUS_MAGIC,        0x53375073 /* S7Ps splithead1 clkfast directctrl rowpad1 addrsetup12 blankhold1 */
.equ DWELL_ITERS,         1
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
.equ USE_DIRECT_CTRL_TAIL_SELFLOAD, 1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_LOOP_ENTRY_PAD1, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_ROW_ADDR_SETUP_NOP4, 1
.equ USE_ROW_ADDR_SETUP_NOP8, 1
.equ OE_BLANK_HOLD_NOPS,  1
.equ PAD_CTRL,            0x42
.equ PAD_CTRL_CLK,        0x56

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
