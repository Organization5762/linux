/*
 * PWM8 ElectroDragon P0 visual path on the accepted E4 unroll8/preclk1
 * timing shape. This matches hzeller/rpi-rgb-led-matrix "regular" P0 pins.
 */
.equ STATUS_MAGIC,        0x45385030 /* E8P0 */
.equ STATUS_ADDR,         0x2000f000
.equ FRAME_COUNTER,       0x2000f004
.equ CTRL_ADDR,           0x2000f008
.equ LEGACY_STATUS_ADDR,  0x200080f0
.equ USE_STATE32_DMA_ROUND_ROBIN_CH01, 1
.equ DMA_ROUND_ROBIN_CHANNELS, 2
.equ PLANE_COUNT,         8
.equ DWELL_ITERS,         1
.equ SHARED_SLAB_BASE,    0x2000b800
.equ STATE32_BASE,        0x10002000
.equ DMA_PIPE_SLOT0_BASE, 0x20009000
.equ DMA_PIPE_SLOT1_BASE, 0x2000a000
.equ DMA_PIPE_SLOT2_BASE, 0x2000c000
.equ DMA_PIPE_SLOT3_BASE, 0x2000d000
.equ USE_DSRAM_CACHE,     1
.equ USE_STATE32_DMA_PIPELINE4_CHUNK_STREAM, 1
.equ USE_STATE32_ROW_MAJOR_RECORDS, 1
.equ USE_PLANECOUNT_WEIGHTED_DWELL, 1
.equ WEIGHTED_DWELL_BASE, 8
.equ USE_RGB_ONLY_CACHE,  1
.equ USE_ROW_ADDR_STAGE_NOP8, 1
.equ USE_PRECLK_SETUP_NOP1, 1
.equ LAT_PULSE_NOPS,      2
.equ ROW_WORDS,           256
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

.include "rp1_core1_sram_procrio_state32_isram_tailfast_unroll16_frame11_dwell28.s"
