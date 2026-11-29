# Invoked from the parent GEMV source directory.
NAME = cie2026-int8-gemv-iteration
DST_DIR = $(CURDIR)/iteration/build/obj
BINARY = $(CURDIR)/iteration/build/$(NAME)-$(ARCH)
SRCS = params.S oracle.c gemv_scalar.c pack.c gemv_rvv.S gemv_vdot.S \
       iteration/bench.c iteration/kernels.c iteration/dot4_blocks.S iteration/measure.S
MARCH ?= rv64gcv_zba
CFLAGS += -fno-tree-vectorize -fno-tree-slp-vectorize
include $(AM_HOME)/Makefile.app
