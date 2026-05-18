/*
 * RP1 DMA slab-cache scanner, PWM6, 256x64, async double-buffered 16-record
 * DMA chunks. Visual-safe variant: wait at chunk boundaries.
 *
 * The larger chunk halves host-memory DMA launches per PWM6 schedule compared
 * with the 8-record version. Buffers are placed below the control block so two
 * 16 KiB buffers fit in RP1 SRAM.
 */
.equ STATUS_MAGIC,        0x44415736 /* DAW6 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000b800
.equ DMA_CHUNK_DATA_BASE, 0x20000000
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_ASYNC_CHUNK_STREAM, 1
.equ USE_STATE32_ROW_MAJOR_RECORDS, 1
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
