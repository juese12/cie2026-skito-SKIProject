#include <am.h>
#include <klib.h>
#include "kernels.h"

enum { RVV, LEGACY, DIRECT, PACKED, METHODS };
enum { PACK, PREPARE_X, COMPUTE, SINGLE, BATCH2, BATCH4, BATCH8, METRICS };
enum { WIDTH = 8, SHOTS = 8, GUARD = 16, FULL_WARMS = 1, FULL_REPS = 3 };
enum { OBSERVATIONS = FULL_WARMS + FULL_REPS, CASES = 2 };
enum { W_CAPACITY = GEMV_MAX_M * GEMV_MAX_K };

typedef struct {
    size_t m, k, kp, calls;
    int8_t *w;
    int8_t *x[SHOTS];
    int32_t y[SHOTS][GEMV_MAX_M + 2];
    int32_t expected[SHOTS][GEMV_MAX_M];
    int8_t fixture_w[W_CAPACITY] __attribute__((aligned(64)));
    int8_t fixture_x[GEMV_MAX_K] __attribute__((aligned(64)));
    int8_t packed_w[W_CAPACITY + 2*GUARD] __attribute__((aligned(64)));
    int8_t padded_x[GEMV_MAX_K + 2*GUARD] __attribute__((aligned(64)));
} Bench;

typedef void (*Task)(Bench *);
extern uintptr_t gemv_iter_measure(Task task, Bench *b);
extern const volatile uint8_t gemv_params[8];
static Bench bench;
static int8_t raw_w[W_CAPACITY + 2*GUARD + 1] __attribute__((aligned(64)));
static int8_t raw_x[SHOTS][GEMV_MAX_K + 2*GUARD + 1] __attribute__((aligned(64)));
static int8_t saved_w[W_CAPACITY];
static int8_t saved_x[SHOTS][GEMV_MAX_K];
static uintptr_t cycles[CASES][METRICS][METHODS][OBSERVATIONS];
static int32_t results[CASES][2][GEMV_MAX_M];
static uint32_t state, case_seed[CASES];
static unsigned directed_count;
static const unsigned shapes[CASES][2] = {{16,64},{17,65}};
static const unsigned calls_per_metric[METRICS] = {1,1,1,1,2,4,8};
static const char *const metrics[METRICS] = {"pack","x","compute","single","n2","n4","n8"};
static const char *const methods[METHODS] = {"rvv","legacy","direct","packed"};
static const unsigned directed[][2] = {
    {0,0},{0,17},{1,0},{4,0},{1,1},{3,7},{3,8},{4,9},{5,15},
    {7,16},{5,17},{8,31},{17,33},{2,65},{4,255},{4,256},{32,256},
};

static uint32_t next_input(void) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

static int fail(const char *what, unsigned method, unsigned metric) {
    printf("gemv FAIL iter=%s method=%u metric=%u m=%u k=%u\n",
           what, method, metric, (unsigned)bench.m, (unsigned)bench.k);
    return 1;
}

static int differs(const void *a, const void *b, size_t size) {
    /* The bundled klib memcmp decrements the length before its first test. */
    return size && memcmp(a, b, size);
}

static void input_case(size_t m, size_t k, unsigned shots, unsigned pattern, unsigned offset) {
    Bench *b = &bench;
    b->m = m;
    b->k = k;
    b->kp = (k + 7u) & ~(size_t)7;
    b->w = raw_w + offset;
    memset(b->w - GUARD, 0xa5, GUARD);
    memset(b->w + m*k, 0xa5, GUARD);
    for (size_t i = 0; i < m*k; ++i)
        b->w[i] = pattern == 1 ? -128 : (int8_t)next_input();
    memcpy(saved_w, b->w, m*k);
    for (unsigned i = 0; i < shots; ++i) {
        b->x[i] = raw_x[i] + offset;
        memset(b->x[i] - GUARD, 0xa5, GUARD);
        memset(b->x[i] + k, 0xa5, GUARD);
        for (size_t c = 0; c < k; ++c)
            b->x[i][c] = pattern == 1 ? 127 : (int8_t)next_input();
        memcpy(saved_x[i], b->x[i], k);
        gemv_oracle(b->expected[i], b->w, b->x[i], m, k);
    }
    gemv_pack(b->fixture_w, b->fixture_x, b->w, b->x[0], m, k);
}

static void reset_guards(Bench *b, unsigned n) {
    for (unsigned i = 0; i < n; ++i)
        for (size_t r = 0; r <= b->m+1; ++r)
            b->y[i][r] = 0x5a6bc7d8;
    memset(b->packed_w, 0xa5, GUARD);
    memset(b->packed_w + GUARD + b->m*b->kp, 0xa5, GUARD);
    memset(b->padded_x, 0xa5, GUARD);
    memset(b->padded_x + GUARD + b->kp, 0xa5, GUARD);
}

static int input_and_guards_ok(const Bench *b, unsigned n) {
    if (differs(saved_w, b->w, b->m*b->k))
        return 0;
    for (unsigned i = 0; i < n; ++i)
        if (differs(saved_x[i], b->x[i], b->k))
            return 0;
    for (int j = 0; j < GUARD; ++j) {
        if ((uint8_t)b->w[j-GUARD] != 0xa5 || (uint8_t)b->w[b->m*b->k+j] != 0xa5)
            return 0;
        for (unsigned i = 0; i < n; ++i)
            if ((uint8_t)b->x[i][j-GUARD] != 0xa5 || (uint8_t)b->x[i][b->k+j] != 0xa5)
                return 0;
    }
    return 1;
}

static int output_ok(const Bench *b, unsigned n) {
    uintptr_t vstart, vcsr;
    asm volatile("csrr %0,vstart; csrr %1,vcsr" : "=r"(vstart), "=r"(vcsr));
    if (vstart || vcsr)
        return 0;
    for (unsigned i = 0; i < n; ++i) {
        if (b->y[i][0] != 0x5a6bc7d8 || b->y[i][b->m+1] != 0x5a6bc7d8 ||
            differs(b->y[i]+1, b->expected[i], b->m*sizeof(int32_t)))
            return 0;
    }
    return 1;
}

static int pack_guards_ok(const Bench *b) {
    for (size_t i = 0; i < GUARD; ++i)
        if ((uint8_t)b->packed_w[i] != 0xa5 || (uint8_t)b->padded_x[i] != 0xa5 ||
            (uint8_t)b->packed_w[GUARD+b->m*b->kp+i] != 0xa5 ||
            (uint8_t)b->padded_x[GUARD+b->kp+i] != 0xa5)
            return 0;
    return 1;
}

static void pack_legacy(Bench *b) {
    gemv_pack(b->packed_w+GUARD, b->padded_x+GUARD, b->w, b->x[0], b->m, b->k);
}

static void prepare_weights(Bench *b) {
    gemv_pack_weights(b->packed_w+GUARD, b->w, b->m, b->k);
}

static void prepare_x(Bench *b) {
    gemv_prepare_vector(b->padded_x+GUARD, b->x[0], b->k);
}

static void compute_rvv(Bench *b) {
    gemv_rvv(b->y[0]+1, b->w, b->x[0], b->m, b->k);
}

static void compute_legacy(Bench *b) {
    gemv_dot4(b->y[0]+1, b->fixture_w, b->fixture_x, b->m, b->kp);
}

static void compute_direct(Bench *b) {
    gemv_dot4_direct(b->y[0]+1, b->w, b->x[0], b->m, b->k);
}

static void compute_packed(Bench *b) {
    gemv_dot4_blocks(b->y[0]+1, b->fixture_w, b->fixture_x, b->m, b->kp);
}

static void call_rvv(Bench *b) {
    for (size_t i = 0; i < b->calls; ++i)
        gemv_rvv(b->y[i]+1, b->w, b->x[i], b->m, b->k);
}

static void call_legacy(Bench *b) {
    gemv_dot4_e2e(b->y[0]+1, b->w, b->x[0], b->m, b->k);
}

static void call_direct(Bench *b) {
    for (size_t i = 0; i < b->calls; ++i)
        gemv_dot4_direct(b->y[i]+1, b->w, b->x[i], b->m, b->k);
}

static void call_packed(Bench *b) {
    prepare_weights(b);
    for (size_t i = 0; i < b->calls; ++i) {
        const int8_t *x = b->x[i];
        if (b->kp != b->k)
            x = gemv_prepare_vector(b->padded_x+GUARD, x, b->k);
        gemv_dot4_blocks(b->y[i]+1, b->packed_w+GUARD, x, b->m, b->kp);
    }
}

static Task task_for(unsigned metric, unsigned method, const Bench *b) {
    static const Task compute[] = {compute_rvv,compute_legacy,compute_direct,compute_packed};
    static const Task whole[] = {call_rvv,call_legacy,call_direct,call_packed};
    if (metric == PACK)
        return method == LEGACY ? pack_legacy : method == PACKED ? prepare_weights : NULL;
    if (metric == PREPARE_X)
        return method == PACKED && b->k != b->kp ? prepare_x : NULL;
    if (metric == COMPUTE)
        return compute[method];
    return metric > SINGLE && method == LEGACY ? NULL : whole[method];
}

static int check_task(const Bench *b, unsigned metric, unsigned method) {
    if (!pack_guards_ok(b))
        return 0;
    if (metric >= COMPUTE)
        return output_ok(b, b->calls);
    if (metric == PACK && differs(b->packed_w+GUARD, b->fixture_w, b->m*b->kp))
        return 0;
    if ((metric == PREPARE_X || method == LEGACY) &&
        differs(b->padded_x+GUARD, b->fixture_x, b->kp))
        return 0;
    return 1;
}

static int functional(unsigned profile) {
    Bench *b = &bench;
    const size_t count = profile == 2 ? sizeof(directed)/sizeof(directed[0]) : 12;
    for (size_t i = 0; i < count; ++i) {
        input_case(directed[i][0], directed[i][1], 1, i%3==0, GUARD+1);
        b->calls = 1;
        for (unsigned method = RVV; method <= PACKED; ++method) {
            reset_guards(b, 1);
            task_for(SINGLE, method, b)(b);
            if (!check_task(b, SINGLE, method))
                return fail("directed", method, SINGLE);
        }
        if (!input_and_guards_ok(b, 1))
            return fail("input", 0, SINGLE);
        ++directed_count;
    }
    return 0;
}

static int measure_case(unsigned index, unsigned first, unsigned warm, unsigned reps, unsigned maximum) {
    Bench *b = &bench;
    const unsigned shots = maximum == BATCH8 ? SHOTS : 2;
    input_case(shapes[index][0], shapes[index][1], shots, 0, GUARD);
    memcpy(results[index][0], b->expected[0], b->m*sizeof(int32_t));
    memcpy(results[index][1], b->expected[shots-1], b->m*sizeof(int32_t));
    for (unsigned metric = 0; metric <= maximum; ++metric) {
        b->calls = calls_per_metric[metric];
        for (unsigned repetition = 0; repetition < warm+reps; ++repetition) {
            for (unsigned slot = 0; slot < METHODS; ++slot) {
                const unsigned method = (first + repetition + slot)%METHODS;
                Task task = task_for(metric, method, b);
                if (!task)
                    continue;
                reset_guards(b, b->calls);
                cycles[index][metric][method][repetition] = gemv_iter_measure(task, b);
                if (!cycles[index][metric][method][repetition] || !check_task(b, metric, method))
                    return fail("sample", method, metric);
            }
        }
    }
    if (!input_and_guards_ok(b, shots))
        return fail("input", 0, 0);
    return 0;
}

static void print_rows(const int32_t *y, unsigned m) {
    for (unsigned r = 0; r < m; ++r)
        printf("%s%d", r ? "," : "", y[r]);
}

int main(void) {
    const unsigned profile = gemv_params[1], first = gemv_params[2];
    const uint32_t seed = (uint32_t)gemv_params[4] | ((uint32_t)gemv_params[5]<<8) |
                          ((uint32_t)gemv_params[6]<<16) | ((uint32_t)gemv_params[7]<<24);
    if (gemv_params[0] != 1 || (profile != 1 && profile != 2) || first >= METHODS ||
        gemv_params[3] || !seed)
        return fail("parameters", 0, 0);
    uintptr_t vs = 0x600;
    asm volatile("csrs mstatus,%0; csrwi vstart,0; csrwi vcsr,0" :: "r"(vs) : "memory");
    state = seed;
    if (functional(profile))
        return 1;
    const unsigned warm = profile == 2 ? FULL_WARMS : 0;
    const unsigned reps = profile == 2 ? FULL_REPS : 1;
    const unsigned maximum = profile == 2 ? BATCH8 : BATCH2;
    for (unsigned c = 0; c < CASES; ++c) {
        case_seed[c] = seed ^ (0x13579bdfu * (c+1));
        if (!case_seed[c])
            case_seed[c] = 1;
        state = case_seed[c];
        if (measure_case(c, first, warm, reps, maximum))
            return 1;
    }
    printf("iter meta profile=%u first=%u seed=%08x warm=%u reps=%u directed=%u\n",
           profile, first, seed, warm, reps, directed_count);
    for (unsigned c = 0; c < CASES; ++c) {
        printf("iter case=%u m=%u k=%u data=%08x y0=", c, shapes[c][0], shapes[c][1], case_seed[c]);
        print_rows(results[c][0], shapes[c][0]);
        printf(" ylast=");
        print_rows(results[c][1], shapes[c][0]);
        printf("\n");
        for (unsigned metric = 0; metric <= maximum; ++metric)
            for (unsigned method = 0; method < METHODS; ++method) {
                if (!cycles[c][metric][method][0])
                    continue;
                printf("iter seq case=%u metric=%s method=%s cycles=", c, metrics[metric], methods[method]);
                for (unsigned r = 0; r < warm+reps; ++r)
                    printf("%s%lu", r ? "," : "", cycles[c][metric][method][r]);
                printf("\n");
            }
    }
    printf("gemv PASS profile=%u iteration=1 outputs_and_guards=1\n", profile);
    return 0;
}
