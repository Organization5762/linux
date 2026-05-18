.cpu cortex-m3
.thumb
.syntax unified

/*
 * One-shot core0 trampoline for the RP1 firmware GET_VERSION path at
 * 0x20007710.  This is reached by a common firmware mailbox request, so the
 * host can launch core1 without using /dev/pio0, PIO ioctls, or PIO feature
 * operations.
 */

.equ HOOK_ADDR,   0x20007710
.equ HOOK_ORIG,   0x0914f04f
.equ HOOK_RETURN, 0x20007715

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
