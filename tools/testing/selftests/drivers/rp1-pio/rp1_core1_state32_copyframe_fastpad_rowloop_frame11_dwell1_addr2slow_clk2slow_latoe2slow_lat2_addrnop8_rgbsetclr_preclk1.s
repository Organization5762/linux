/*
 * Pre-expanded state32 dynamic-frame probe: copy one complete state32 frame
 * from shared SRAM to DSRAM once per frame, then scan it across all planes.
 */
.equ STATUS_MAGIC,        0x53365340 /* S6S@ */
.equ DWELL_ITERS,         1
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_RECOPY_EACH_FRAME, 1
.equ USE_COPY11,          1
.equ USE_ROW_REGCOUNT_RGB_SETCLR, 1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
