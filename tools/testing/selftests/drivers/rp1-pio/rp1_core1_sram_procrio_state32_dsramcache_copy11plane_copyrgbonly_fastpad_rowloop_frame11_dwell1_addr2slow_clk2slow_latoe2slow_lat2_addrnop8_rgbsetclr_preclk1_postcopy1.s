/*
 * STATE32 copy11 per-plane DSRAM copy with the fast rowloop/preclk1 waveform,
 * but the copied shift cache is masked to RGB-only words so row address and OE
 * stay owned by the explicit row prologue/epilogue.
 */
.equ STATUS_MAGIC,                 0x53365353 /* S6SS */
.equ DWELL_ITERS,                  1
.equ STATE32_BASE,                 0x10002000
.equ USE_DSRAM_CACHE,              1
.equ RECOPY_EACH_PLANE,            1
.equ USE_COPY11,                   1
.equ USE_COPY_RGB_ONLY,            1
.equ POST_PLANE_COPY_NOPS,         1
.equ USE_ROW_REGCOUNT_RGB_SETCLR,  1
.equ USE_ROW_ADDR_STAGE_NOP8,      1
.equ USE_PRECLK_SETUP_NOP1,        1
.equ LAT_PULSE_NOPS,               2
.equ PAD_CTRL_CLK,                 0x42
.equ PAD_CTRL_LAT,                 0x42
.equ PAD_CTRL_OE,                  0x42
.equ PAD_CTRL_ADDR,                0x42
.equ PAD_CTRL_RGB,                 0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
