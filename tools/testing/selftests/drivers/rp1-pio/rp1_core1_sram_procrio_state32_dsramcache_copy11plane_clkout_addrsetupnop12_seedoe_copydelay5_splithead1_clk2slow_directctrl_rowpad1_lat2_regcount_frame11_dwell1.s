/*
 * Splithead1 rowpad1/addrsetup12 probe with the CLK pad left at the all-slow
 * 2 mA setting. This tests whether slow-slew CLK can reduce coupled address
 * chatter while preserving the fast row-body layout.
 */
.equ STATUS_MAGIC,        0x53374e6e /* S7Nn splithead1 clk2slow directctrl rowpad1 addrsetup12 */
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
.equ PAD_CTRL,            0x42
.equ PAD_CTRL_CLK,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
