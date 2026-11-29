#ifndef GEMV_ITERATION_KERNELS_H
#define GEMV_ITERATION_KERNELS_H

#include "../gemv.h"

/* Complete eight-column blocks only. The source row stride remains K. */
void gemv_dot4_blocks(int32_t *y, const int8_t *w, const int8_t *x,
                      size_t m, size_t k);
/* Read native row-major inputs. Any final 1..7 columns are reduced in scalar. */
void gemv_dot4_direct(int32_t *y, const int8_t *w, const int8_t *x,
                      size_t m, size_t k);

/* The caller owns both buffers. Required capacities are M*round_up(K,8)
 * and round_up(K,8), respectively. A vector whose length is a multiple of
 * eight is borrowed directly; its address only needs byte alignment. */
size_t gemv_pack_weights(int8_t *packed, const int8_t *w, size_t m, size_t k);
const int8_t *gemv_prepare_vector(int8_t *scratch, const int8_t *x, size_t k);

#endif
