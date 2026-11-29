    .text
    .option push
    .option norvc
    .globl gemv_iter_measure
    .type gemv_iter_measure,@function
gemv_iter_measure:
    addi sp,sp,-32
    sd ra,0(sp)
    sd s0,8(sp)
    mv t0,a0
    mv a0,a1
    .globl gemv_iter_pre_guard
gemv_iter_pre_guard:
    csrwi vstart,0
    .globl gemv_iter_start_read
gemv_iter_start_read:
    csrr s0,mcycle
    .globl gemv_iter_start_guard
gemv_iter_start_guard:
    csrwi vstart,0
    jalr t0
    .globl gemv_iter_end_guard
gemv_iter_end_guard:
    csrwi vstart,0
    .globl gemv_iter_end_read
gemv_iter_end_read:
    csrr t0,mcycle
    sub a0,t0,s0
    ld s0,8(sp)
    ld ra,0(sp)
    addi sp,sp,32
    ret
    .size gemv_iter_measure,.-gemv_iter_measure
    .option pop
