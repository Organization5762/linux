/*
 * Benchmark: RP1 DMA host-to-SRAM refill only, no GPIO scan.
 */
.equ STATUS_MAGIC,        0x444f3132 /* DO12 */
.equ PLANE_COUNT,         6
.equ SHARED_SLAB_BASE,    0x2000b800
.equ STATE32_BASE,        0x10002000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_ONLY_CHUNK_LOOP, 1
.equ ROW_WORDS,           256
.equ DMA_CHUNK_RECORDS,   12

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
