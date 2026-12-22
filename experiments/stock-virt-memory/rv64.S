/* Original elementary stock virt RAM test. */
.option norelax
.section .text
.global _start
_start:
    la s0, scratch
    li s1, 8192
    li s2, 0x9e3779b97f4a7c15
    li s3, 2
pass:
    li s4, 0
fill:
    xor t1, s2, s4
    slli t0, s4, 3
    add t0, s0, t0
    sd t1, 0(t0)
    addi s4, s4, 1
    bltu s4, s1, fill
    li s4, 0
verify:
    slli t0, s4, 3
    add t0, s0, t0
    ld t1, 0(t0)
    xor t2, s2, s4
.if NEGATIVE
    xori t2, t2, 1
.endif
    bne t1, t2, fail
    addi s4, s4, 1
    bltu s4, s1, verify
    not s2, s2
    addi s3, s3, -1
    bnez s3, pass
    la a1, passed
    j console
fail:
    la a1, failed
console:
    li a0, 0x10000000
    li t0, 3
    sb t0, 3(a0)
    sb zero, 1(a0)
next:
    lbu t1, 0(a1)
    addi a1, a1, 1
    beqz t1, done
wait_tx:
    lbu t2, 5(a0)
    andi t2, t2, 0x20
    beqz t2, wait_tx
    sb t1, 0(a0)
    j next
done:
    wfi
    j done
passed: .asciz "PASS: RV64 RAM patterns 16384\n"
failed: .asciz "FAIL: RV64 RAM patterns\n"
.section .bss
.balign 4096
scratch: .skip 65536
