/*
 * RP1 DMA slab-cache scanner, PWM6, 256x64, 16-record DMA chunks.
 *
 * This halves the DMA setup count versus the initial 8-record version:
 * 12 DMA pulls per full PWM6 schedule instead of 24.
 */
.equ STATUS_MAGIC,        0x444d3136 /* DM16 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000b800
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_CHUNK_STREAM, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 8
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ ROW_WORDS,           256
.equ DMA_CHUNK_RECORDS,   16
.equ USE_ROW_WORD_LOOP,   1
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
