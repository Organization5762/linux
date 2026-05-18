/*
 * Direct RIO32 waveform scanner, PWM6, 256x64, async double-buffered 6-record
 * DMA chunks. The kernel packer emits row-major RIO_OUT words:
 *   256 pixels * (clk low, clk high) + (lat high, lat low) = 514 words/record.
 */
.equ STATUS_MAGIC,        0x52363136 /* R616 */
.equ PLANE_COUNT,         6
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000f800
.equ DMA_CHUNK_DATA_BASE, 0x20009000
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_ASYNC_CHUNK_STREAM, 1
.equ USE_STATE32_ROW_MAJOR_RECORDS, 1
.equ USE_DIRECT_RIO_WORDS, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 16
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ LAT_PULSE_NOPS,      2
.equ ROW_WORDS,           514
.equ DMA_CHUNK_RECORDS,   6
.equ USE_ROW_WORD_LOOP,   1
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
