/*
 * PWM11 hzeller "regular" visual path for two populated parallel chains.
 *
 * This variant keeps the regular P0/P1 timing profile but prefetches the first
 * next-frame DMA chunks while the final current-frame chunks are still being
 * scanned. It targets the once-per-frame OE-blank outlier without changing the
 * normal row tail.
 */
.equ STATUS_MAGIC,        0x52385032 /* R8P2 */
.equ STATUS_ADDR,         0x2000f000
.equ FRAME_COUNTER,       0x2000f004
.equ CTRL_ADDR,           0x2000f008
.equ LEGACY_STATUS_ADDR,  0x200080f0
.equ USE_STATE32_DMA_ROUND_ROBIN_CH01, 1
.equ DMA_ROUND_ROBIN_CHANNELS, 2
.equ PLANE_COUNT,         11
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000b800
.equ STATE32_BASE,        0x10002000
.equ DMA_PIPE_SLOT0_BASE, 0x20009000
.equ DMA_PIPE_SLOT1_BASE, 0x2000a000
.equ DMA_PIPE_SLOT2_BASE, 0x2000c000
.equ DMA_PIPE_SLOT3_BASE, 0x2000d000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_PIPELINE4_CHUNK_STREAM, 1
.equ USE_STATE32_DMA_PIPELINE_WRAP_PREFETCH, 1
.equ USE_STATE32_ROW_MAJOR_RECORDS, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 6
.equ USE_RUNTIME_DWELL_SHIFT_LIMIT, 1
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_OE_ACTIVE_DURING_SHIFT, 1
.equ USE_OE_SETCLR,        1
.equ USE_LAT_SETCLR,       1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ ROW_WORDS,           128
.equ DMA_CHUNK_RECORDS,   4
.equ USE_ROW_WORD_LOOP_UNROLL8, 1
.equ PAD_CTRL_CLK,        0x42
.equ PAD_CTRL_LAT,        0x42
.equ PAD_CTRL_OE,         0x42
.equ PAD_CTRL_ADDR,       0x42
.equ PAD_CTRL_RGB,        0x42

.equ GPIO_CLK,            17
.equ GPIO_LAT,            4
.equ GPIO_OE,             18
.equ USE_LEGACY_OE_SYNC,  0
.equ GPIO_A,              22
.equ GPIO_B,              23
.equ GPIO_C,              24
.equ GPIO_D,              25
.equ GPIO_E,              15
.equ GPIO_R1,             11
.equ GPIO_G1,             27
.equ GPIO_B1,             7
.equ GPIO_R2,             8
.equ GPIO_G2,             9
.equ GPIO_B2,             10
.equ USE_P1_RGB,          1
.equ GPIO_P1_R1,          12
.equ GPIO_P1_G1,          5
.equ GPIO_P1_B1,          6
.equ GPIO_P1_R2,          19
.equ GPIO_P1_G2,          13
.equ GPIO_P1_B2,          20

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
