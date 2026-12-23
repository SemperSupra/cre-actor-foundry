/* Original elementary stock virt fixed serial receive test. */
.section .text
.global _start
_start:
    ldr x0, =0x09000000
    str wzr, [x0, #0x30]
    mov w2, #13
    str w2, [x0, #0x24]
    mov w2, #1
    str w2, [x0, #0x28]
    mov w2, #0x70
    str w2, [x0, #0x2c]
    mov w2, #0x301
    str w2, [x0, #0x30]
    adr x1, ready
    bl puts
    adr x6, fixture
    mov x7, #8
    mov x8, #0
rx:
    ldr w4, [x0, #0x18]
    tbnz w4, #4, rx
    ldr w3, [x0]
    and w3, w3, #0xff
    ldrb w5, [x6], #1
    cmp w3, w5
    cset w9, ne
    orr w8, w8, w9
    subs x7, x7, #1
    b.ne rx
    cbnz x8, fail
    adr x1, passed
    b result
fail:
    adr x1, failed
result:
    bl puts
done:
    wfe
    b done
puts:
    ldrb w3, [x1], #1
    cbz w3, returns
tx:
    ldr w4, [x0, #0x18]
    tbnz w4, #5, tx
    str w3, [x0]
    b puts
returns:
    ret
ready: .asciz "READY\n"
passed: .asciz "PASS\n"
failed: .asciz "FAIL\n"
fixture: .ascii "abc123!\n"
.ltorg
