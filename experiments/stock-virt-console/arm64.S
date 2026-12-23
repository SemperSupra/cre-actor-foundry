/* Original elementary stock virt serial output fixture. */
.section .text
.global _start
_start:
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
    mov x6, #COUNT
line_loop:
    adr x1, line
    bl puts
    subs x6, x6, #1
    b.ne line_loop
    adr x1, finish
    bl puts
done:
    wfe
    b done
puts:
    ldrb w3, [x1], #1
    cbz w3, return
wait_tx:
    ldr w4, [x0, #0x18]
    tbnz w4, #5, wait_tx
    str w3, [x0]
    b puts
return:
    ret
line: .asciz "0123456789abcdef\n"
finish: .asciz "DONE\n"
.ltorg
