/*
 * RGB888 expansion-only probe.  It expands plane 8 once, dumps the first cache
 * words to RGB888_DEBUG_BASE, then halts before shifting any row data.
 */
.equ STATUS_MAGIC,        0x52383848 /* R88H */
.equ PLANE_COUNT,         8
.equ RGB888_DWELL_BASE,   2
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ RECOPY_EACH_PLANE,   1
.equ USE_RGB888_EXPAND_CACHE, 1
.equ USE_RGB888_DEBUG_DUMP, 1
.equ USE_RGB888_DEBUG_SOURCE_DUMP, 1
.equ USE_HALT_AFTER_PLANE_COPY, 1
.equ USE_RGB888_WEIGHTED_DWELL, 1
.equ USE_RGB_ONLY_CACHE,  1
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
