    .text
    .option push
    .option norvc

    .macro dot dest, src
    .4byte (0x0200200b | (8 << 20) | (\src << 15) | (\dest << 7))
    .endm

    # A four-row group shares each x load. v16..v19 and v20..v23
    # hold separate block results until a single switch to e32.
    .macro load_dot rows, d0, d1, d2, d3
    vle8.v v8,(t4)
    vle8.v v9,(t0)
    dot \d0,9
    addi t0,t0,8
    .if \rows == 4
    vle8.v v10,(t1)
    dot \d1,10
    vle8.v v11,(t2)
    dot \d2,11
    vle8.v v12,(t3)
    dot \d3,12
    addi t1,t1,8
    addi t2,t2,8
    addi t3,t3,8
    .endif
    addi t4,t4,8
    .endm

    .macro accumulate rows, d0, d1, d2, d3
    vadd.vv v24,v24,\d0
    .if \rows == 4
    vadd.vv v25,v25,\d1
    vadd.vv v26,v26,\d2
    vadd.vv v27,v27,\d3
    .endif
    .endm

    .macro row_group rows
    mv t0,a1
    .if \rows == 4
    add t1,t0,a4
    add t2,t1,a4
    add t3,t2,a4
    .endif
    mv t4,a2
    andi t5,a4,-8
    vsetivli zero,1,e32,m1,tu,mu
    vmv.v.i v24,0
    .if \rows == 4
    vmv.v.i v25,0
    vmv.v.i v26,0
    vmv.v.i v27,0
    .endif
    beqz t5,.Lstore\@
    li t6,16
    bltu t5,t6,.Lsingle\@
.Lpair\@:
    vsetivli zero,8,e8,m1,tu,mu
    load_dot \rows,16,17,18,19
    load_dot \rows,20,21,22,23
    vsetivli zero,1,e32,m1,tu,mu
    accumulate \rows,v16,v17,v18,v19
    accumulate \rows,v20,v21,v22,v23
    addi t5,t5,-16
    bgeu t5,t6,.Lpair\@
    beqz t5,.Lstore\@
.Lsingle\@:
    vsetivli zero,8,e8,m1,tu,mu
    load_dot \rows,16,17,18,19
    vsetivli zero,1,e32,m1,tu,mu
    accumulate \rows,v16,v17,v18,v19
.Lstore\@:
    vse32.v v24,(a0)
    .if \rows == 4
    addi a5,a0,4
    vse32.v v25,(a5)
    addi a5,a0,8
    vse32.v v26,(a5)
    addi a5,a0,12
    vse32.v v27,(a5)
    slli a5,a4,2
    add a1,a1,a5
    .else
    add a1,a1,a4
    .endif
    addi a0,a0,4*\rows
    addi a3,a3,-\rows
    .endm

    .globl gemv_dot4_blocks
    .type gemv_dot4_blocks,@function
gemv_dot4_blocks:
    li a6,4
.Lgroup:
    bltu a3,a6,.Ltail
    row_group 4
    j .Lgroup
.Ltail:
    beqz a3,.Lreturn
    row_group 1
    j .Ltail
.Lreturn:
    vsetivli zero,8,e8,m1,tu,mu
    ret
    .size gemv_dot4_blocks,.-gemv_dot4_blocks
    .option pop
