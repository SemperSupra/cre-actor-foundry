/* Original educational CPU/RAM/serial smoke test for stock QEMU virt. */
.option norelax
.section .text
.global _start
_start:
    la t2, scratch
    li t3, 0x1234
    addi t3, t3, 0x111
    sd t3, 0(t2)
    ld t4, 0(t2)
    li t5, 0x1345
    bne t4, t5, fail
    la a1, passed
    j console
fail:
    la a1, failed
console:
    li a0, 0x10000000
    /* Standard 16550 UART, 8-bit mode, no interrupts. */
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
passed: .asciz "PASS: RV64 CPU RAM console\n"
failed: .asciz "FAIL: RV64 CPU RAM console\n"
.section .bss
.balign 8
scratch: .skip 8
