/* Original educational CPU/RAM/serial smoke test for stock QEMU virt. */
.section .text
.global _start
_start:
    ldr x2, =scratch
    mov x3, #0x1234
    add x3, x3, #0x111
    str x3, [x2]
    ldr x4, [x2]
    mov x5, #0x1345
    cmp x4, x5
    b.ne fail
    adr x1, passed
    b console
fail:
    adr x1, failed
console:
    ldr x0, =0x09000000
    /* PL011, standard 8-bit UART enable. */
    str wzr, [x0, #0x30]
    mov w2, #13
    str w2, [x0, #0x24]
    mov w2, #1
    str w2, [x0, #0x28]
    mov w2, #0x60
    str w2, [x0, #0x2c]
    mov w2, #0x301
    str w2, [x0, #0x30]
next:
    ldrb w3, [x1], #1
    cbz w3, done
wait_tx:
    ldr w4, [x0, #0x18]
    tbnz w4, #5, wait_tx
    str w3, [x0]
    b next
done:
    wfe
    b done
passed: .asciz "PASS: ARM64 CPU RAM console\n"
failed: .asciz "FAIL: ARM64 CPU RAM console\n"
.ltorg
.section .bss
.balign 8
scratch: .skip 8
