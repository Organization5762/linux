.cpu cortex-m3
.thumb
.syntax unified

/*
 * One-shot core0 trampoline for the RP1 firmware function at 0x20000730.
 *
 * The host patches 0x20000730 with a B.W to this payload. Firmware reaches
 * the function naturally; this code restores the original handler word, emits
 * SEV to wake core1, then resumes the original handler. No PIO state machine,
 * FIFO, or PIO ioctl is used to trigger this path.
 */

.equ HOOK_ADDR,   0x20000730
.equ HOOK_ORIG,   0xf47f2908
.equ HOOK_RETURN, 0x20000731

.section .text
.align 2
.thumb_func
.globl _entry
_entry:
    push {r0, r1, r6, r7}

    adr r6, count
    ldr r7, [r6]
    add r7, #1
    str r7, [r6]

    sev

    ldr r6, =HOOK_ADDR
    ldr r7, =HOOK_ORIG
    str r7, [r6]

    pop {r0, r1, r6, r7}
    ldr r6, =HOOK_RETURN
    bx r6

.align 4
count:
    .word 0
