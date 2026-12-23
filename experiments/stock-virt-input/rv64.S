/* Original elementary stock virt fixed serial receive test. */
.option norelax
.section .text
.global _start
_start:
    li a0, 0x10000000
    li t0, 3
    sb t0, 3(a0)
    sb zero, 1(a0)
    li t0, 1
    sb t0, 2(a0)
    la a1, ready
    jal ra, puts
    la s1, fixture
    li s2, 8
    li s3, 0
rx:
    lbu t2, 5(a0)
    andi t2, t2, 1
    beqz t2, rx
    lbu t1, 0(a0)
    lbu t3, 0(s1)
    xor t4, t1, t3
    or s3, s3, t4
    addi s1, s1, 1
    addi s2, s2, -1
    bnez s2, rx
    bnez s3, fail
    la a1, passed
    j result
fail:
    la a1, failed
result:
    jal ra, puts
done:
    wfi
    j done
puts:
    lbu t1, 0(a1)
    addi a1, a1, 1
    beqz t1, returns
tx:
    lbu t2, 5(a0)
    andi t2, t2, 0x20
    beqz t2, tx
    sb t1, 0(a0)
    j puts
returns:
    ret
ready: .asciz "READY\n"
passed: .asciz "PASS\n"
failed: .asciz "FAIL\n"
fixture: .ascii "abc123!\n"
