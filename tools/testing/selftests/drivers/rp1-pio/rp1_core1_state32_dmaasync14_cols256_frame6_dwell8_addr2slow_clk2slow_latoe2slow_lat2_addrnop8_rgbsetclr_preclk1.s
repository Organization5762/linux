/*
 * RP1 DMA slab-cache scanner, PWM6, 256x64, async double-buffered 14-record
 * DMA chunks with a partial final chunk.
 *
 * The data buffers reuse the low payload area after core1 has copied itself
 * into local ISRAM.  The second 14 KiB buffer ends at the control tail:
 *   buffer0: 0x20009000..0x2000c7ff
 *   buffer1: 0x2000b800..0x2000efff
 *   control: 0x2000f000..0x2000f00f
 */
.equ STATUS_MAGIC,        0x44413134 /* DA14 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000f000
.equ DMA_CHUNK_DATA_BASE, 0x20009000
.equ DMA_CHUNK_ALT_DATA_BASE, 0x2000b800
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_ASYNC_CHUNK_STREAM, 1
.equ USE_STATE32_DMA_ASYNC_PARTIAL_FINAL_CHUNK, 1
.equ USE_STATE32_DMA_ASYNC_REPEAT_ON_UNDERRUN, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 8
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ ROW_WORDS,           256
.equ DMA_CHUNK_RECORDS,   14
.equ USE_ROW_WORD_LOOP,   1
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
