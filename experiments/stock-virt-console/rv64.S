/* Original elementary stock virt serial output fixture. */
.option norelax
.section .text
.global _start
_start:
    li a0, 0x10000000
    li t0, 3
    sb t0, 3(a0)
    sb zero, 1(a0)
    li s0, COUNT
line_loop:
    la a1, line
    jal ra, puts
    addi s0, s0, -1
    bnez s0, line_loop
    la a1, finish
    jal ra, puts
done:
    wfi
    j done
puts:
    lbu t1, 0(a1)
    addi a1, a1, 1
    beqz t1, return
wait_tx:
    lbu t2, 5(a0)
    andi t2, t2, 0x20
    beqz t2, wait_tx
    sb t1, 0(a0)
    j puts
return:
    ret
line: .asciz "0123456789abcdef\n"
finish: .asciz "DONE\n"
