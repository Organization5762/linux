/*
 * Splithead1 clkfast/directctrl rowpad1+addrsetup12 probe that clears all RGB
 * pins throughout the blanked LAT/OE control tail. This isolates whether the
 * remaining boundary chatter is partly driven by reusing the last shifted pixel
 * residue during latch/blanking rather than by row-loop cadence itself.
 */
.equ STATUS_MAGIC,        0x53375079 /* S7Py splithead1 clkfast directctrl rowpad1 addrsetup12 ctrlrgbblank */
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
.equ USE_CTRL_RGB_BLANK,  1
.equ USE_ROW_REGCOUNT_R7, 1
.equ USE_ROW_LOOP_ENTRY_PAD1, 1
.equ USE_ROW_ADDR_SETUP_BEFORE_FIRST_CLK, 1
.equ USE_ROW_ADDR_SETUP_NOP4, 1
.equ USE_ROW_ADDR_SETUP_NOP8, 1
.equ PAD_CTRL,            0x42
.equ PAD_CTRL_CLK,        0x56

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
