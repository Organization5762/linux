/*
 * Minimal row-major timing probe.
 *
 * This emits constant red with no shared source buffer. It is only for Logic
 * validation of row-major address/LAT/OE ordering.
 */
.equ STATUS_MAGIC,        0x52384352 /* R8CR */
.equ PLANE_COUNT,         8
.equ RGB888_DWELL_BASE,   4
.equ RGB888_CONST_BITS,   (PIN_R1 | PIN_R2)
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_RGB888_ROW_MAJOR_CONST, 1
.equ USE_RGB888_WEIGHTED_DWELL, 1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
