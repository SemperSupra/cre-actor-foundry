/* Original elementary stock virt RAM test. */
.section .text
.global _start
_start:
    ldr x2, =scratch
    mov x6, #8192
    ldr x8, =0x9e3779b97f4a7c15
    mov x12, #2
pass:
    mov x9, #0
fill:
    eor x10, x8, x9
    str x10, [x2, x9, lsl #3]
    add x9, x9, #1
    cmp x9, x6
    b.lo fill
    mov x9, #0
verify:
    ldr x10, [x2, x9, lsl #3]
    eor x11, x8, x9
.if NEGATIVE
    eor x11, x11, #1
.endif
    cmp x10, x11
    b.ne fail
    add x9, x9, #1
    cmp x9, x6
    b.lo verify
    mvn x8, x8
    subs x12, x12, #1
    b.ne pass
    adr x1, passed
    b console
fail:
    adr x1, failed
console:
    ldr x0, =0x09000000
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
passed: .asciz "PASS: ARM64 RAM patterns 16384\n"
failed: .asciz "FAIL: ARM64 RAM patterns\n"
.ltorg
.section .bss
.balign 4096
scratch: .skip 65536
