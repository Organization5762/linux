/*
 * Same as oeenable1, but leaves two extra NOPs between OE enable and the dwell
 * period. This is the widest small settle probe that keeps the worker in the
 * same general speed class.
 */
.equ STATUS_MAGIC,        0x53375078 /* S7Px splithead1 clkfast directctrl rowpad1 addrsetup12 oeenable2 */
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
.equ OE_ENABLE_NOPS,      2
.equ PAD_CTRL,            0x42
.equ PAD_CTRL_CLK,        0x56

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
