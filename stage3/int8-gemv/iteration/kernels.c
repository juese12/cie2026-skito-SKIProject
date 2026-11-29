#include <klib.h>
#include "kernels.h"

void gemv_dot4_direct(int32_t *y, const int8_t *w, const int8_t *x,
                      size_t m, size_t k) {
    if (!m)
        return;
    const size_t tail = k & 7u;
    if (!tail) {
        gemv_dot4_blocks(y, w, x, m, k);
        return;
    }
    if (k < 8) {
        gemv_scalar(y, w, x, m, k);
        return;
    }

    gemv_dot4_blocks(y, w, x, m, k);
    const size_t full = k - tail;
    if (tail == 1) {
        const int32_t value = x[full];
        for (size_t r = 0; r < m; ++r)
            y[r] += (int32_t)w[r*k + full] * value;
        return;
    }
    for (size_t r = 0; r < m; ++r) {
        const int8_t *row = w + r*k + full;
        int32_t sum = y[r];
        for (size_t c = 0; c < tail; ++c)
            sum += (int32_t)row[c] * x[full + c];
        y[r] = sum;
    }
}

size_t gemv_pack_weights(int8_t *packed, const int8_t *w, size_t m, size_t k) {
    const size_t padded = (k + 7u) & ~(size_t)7;
    for (size_t r = 0; r < m; ++r) {
        memcpy(packed, w, k);
        memset(packed + k, 0, padded - k);
        packed += padded;
        w += k;
    }
    return padded;
}

const int8_t *gemv_prepare_vector(int8_t *scratch, const int8_t *x, size_t k) {
    const size_t padded = (k + 7u) & ~(size_t)7;
    if (padded == k)
        return x;
    memcpy(scratch, x, k);
    memset(scratch + k, 0, padded - k);
    return scratch;
}
