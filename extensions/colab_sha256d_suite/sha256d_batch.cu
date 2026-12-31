// Unified C++17 / CUDA SHA-256d batch header scanner for Patoshi 2009 D=1 experiments.
// - Compiles with `nvcc -O3 -arch=sm_75` (or `-arch=native`) on Colab GPU (T4/L4/A100).
// - Compiles with `clang++ -x c++ -std=c++17 -O3` on CPU for local parity unit tests.
// - Strictly resumable JSONL output keyed by task_id; flushes every record; raises (exit != 0)
//   on any CUDA, parse, or header validation error (zero stubs or silent fallbacks).

#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include <unordered_set>
#include <fstream>
#include <sstream>
#include <iostream>

#ifdef __CUDACC__
#include <cuda_runtime.h>
#define HD __host__ __device__ __forceinline__
#define CUDA_CHECK(call) do { \
    cudaError_t err = (call); \
    if (err != cudaSuccess) { \
        std::fprintf(stderr, "FATAL CUDA error at %s:%d: %s\n", __FILE__, __LINE__, cudaGetErrorString(err)); \
        std::exit(2); \
    } \
} while (0)
#else
#define HD inline
#endif

static constexpr uint32_t W_LANE = 163840000u;
static constexpr uint32_t MAX_HITS_PER_TASK = 64u;

#ifdef __CUDACC__
__constant__ uint32_t K_DEV[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};
#endif

static const uint32_t K_HOST[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};

HD uint32_t rotr32(uint32_t x, uint32_t n) {
    return (x >> n) | (x << (32u - n));
}
HD uint32_t bswap_u32(uint32_t x) {
    return ((x & 0x000000FFu) << 24) |
           ((x & 0x0000FF00u) << 8)  |
           ((x & 0x00FF0000u) >> 8)  |
           ((x & 0xFF000000u) >> 24);
}
HD uint32_t s0(uint32_t x) { return rotr32(x, 7) ^ rotr32(x, 18) ^ (x >> 3); }
HD uint32_t s1(uint32_t x) { return rotr32(x, 17) ^ rotr32(x, 19) ^ (x >> 10); }
HD uint32_t S0(uint32_t x) { return rotr32(x, 2) ^ rotr32(x, 13) ^ rotr32(x, 22); }
HD uint32_t S1(uint32_t x) { return rotr32(x, 6) ^ rotr32(x, 11) ^ rotr32(x, 25); }
HD uint32_t Ch(uint32_t x, uint32_t y, uint32_t z) { return (x & y) ^ (~x & z); }
HD uint32_t Maj(uint32_t x, uint32_t y, uint32_t z) { return (x & y) ^ (x & z) ^ (y & z); }

HD void sha256_block(uint32_t st[8], const uint32_t w_in[16], const uint32_t* K) {
    uint32_t w[16];
    #pragma unroll
    for (int i = 0; i < 16; ++i) w[i] = w_in[i];
    uint32_t a = st[0], b = st[1], c = st[2], d = st[3];
    uint32_t e = st[4], f = st[5], g = st[6], h = st[7];

    #pragma unroll
    for (int i = 0; i < 64; ++i) {
        uint32_t wi;
        if (i < 16) {
            wi = w[i];
        } else {
            wi = w[i & 15] + s0(w[(i + 1) & 15]) + w[(i + 9) & 15] + s1(w[(i + 14) & 15]);
            w[i & 15] = wi;
        }
        uint32_t t1 = h + S1(e) + Ch(e, f, g) + K[i] + wi;
        uint32_t t2 = S0(a) + Maj(a, b, c);
        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    st[0] += a; st[1] += b; st[2] += c; st[3] += d;
    st[4] += e; st[5] += f; st[6] += g; st[7] += h;
}

HD bool check_nonce_be_d1_fast(const uint32_t mid[8], uint32_t tail0, uint32_t tail1, uint32_t tail2,
                               uint32_t nonce_be, const uint32_t* K) {
    uint32_t st1[8];
    #pragma unroll
    for (int i = 0; i < 8; ++i) st1[i] = mid[i];
    uint32_t w1[16] = {
        tail0, tail1, tail2, nonce_be,
        0x80000000u, 0u, 0u, 0u,
        0u, 0u, 0u, 0u,
        0u, 0u, 0u, 640u
    };
    sha256_block(st1, w1, K);

    uint32_t st2[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
    };
    uint32_t w2[16] = {
        st1[0], st1[1], st1[2], st1[3],
        st1[4], st1[5], st1[6], st1[7],
        0x80000000u, 0u, 0u, 0u,
        0u, 0u, 0u, 256u
    };
    sha256_block(st2, w2, K);
    // Exact match to historical.c: y.b[3] == 0 (high 32 bits of LE uint256 hash are zero).
    // Python verifies full <= 0xFFFF << 208 target on returned candidates!
    return st2[7] == 0u;
}

#ifdef __CUDACC__
__global__ void scan_kernel(uint32_t m0, uint32_t m1, uint32_t m2, uint32_t m3,
                            uint32_t m4, uint32_t m5, uint32_t m6, uint32_t m7,
                            uint32_t t0, uint32_t t1, uint32_t t2,
                            int mode, uint32_t range_lo, uint32_t count,
                            uint32_t* out_hits, uint32_t* out_count) {
    uint32_t mid[8] = {m0, m1, m2, m3, m4, m5, m6, m7};
    uint32_t tid = blockIdx.x * blockDim.x + threadIdx.x;
    uint32_t stride = gridDim.x * blockDim.x;
    for (uint32_t idx = tid; idx < count; idx += stride) {
        uint32_t x = range_lo + idx;
        uint32_t n_be;
        if (mode == 0) {
            // BE_5LANES: map [0, 5*W) -> lanes {0, 2, 3, 4, 5}
            uint32_t slot = x / W_LANE;
            uint32_t rem = x % W_LANE;
            uint32_t lane = (slot == 0u) ? 0u : (slot + 1u);
            n_be = lane * W_LANE + rem;
        } else if (mode == 1) {
            // BE_5CONTIG: lanes {0, 1, 2, 3, 4} -> [0, 5*W) directly
            n_be = x;
        } else {
            // LE_RANGE: x is little-endian nNonce; W[3] is big-endian wire word = bswap32(x)
            n_be = bswap_u32(x);
        }
        if (check_nonce_be_d1_fast(mid, t0, t1, t2, n_be, K_DEV)) {
            uint32_t pos = atomicAdd(out_count, 1u);
            if (pos < MAX_HITS_PER_TASK) {
                out_hits[pos] = n_be;
            }
        }
    }
}
#endif

static void parse_hex76(const std::string& hex, uint8_t out[76]) {
    if (hex.size() != 152) {
        std::fprintf(stderr, "FATAL: bad prefix76 hex length %zu\n", hex.size());
        std::exit(3);
    }
    for (int i = 0; i < 76; ++i) {
        unsigned int byte = 0;
        if (std::sscanf(hex.c_str() + 2 * i, "%02x", &byte) != 1) {
            std::fprintf(stderr, "FATAL: invalid hex byte\n");
            std::exit(3);
        }
        out[i] = static_cast<uint8_t>(byte);
    }
}

static void compute_midstate(const uint8_t hdr76[76], uint32_t mid[8], uint32_t tail[3]) {
    uint32_t version = 0, bits = 0, stamp = 0;
    std::memcpy(&version, hdr76, 4);
    std::memcpy(&stamp, hdr76 + 68, 4);
    std::memcpy(&bits, hdr76 + 72, 4);
    if (version != 1u || bits != 0x1d00ffffu || stamp < 1231006505u || stamp >= 1262304000u) {
        std::fprintf(stderr, "FATAL: header invariant failed v=%u bits=0x%x t=%u\n", version, bits, stamp);
        std::exit(4);
    }
    uint32_t iv[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
    };
    uint32_t w0[16];
    for (int i = 0; i < 16; ++i) {
        const uint8_t* p = hdr76 + 4 * i;
        w0[i] = (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
    }
    sha256_block(iv, w0, K_HOST);
    for (int i = 0; i < 8; ++i) mid[i] = iv[i];
    for (int i = 0; i < 3; ++i) {
        const uint8_t* p = hdr76 + 64 + 4 * i;
        tail[i] = (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
    }
}

struct Task {
    std::string task_id;
    std::string exp;
    int pilot;
    int height;
    std::string cohort;
    std::string prefix_hex;
    std::string scan_mode;
    uint32_t range_lo;
    uint32_t range_hi;
};

static std::unordered_set<std::string> load_completed_ids(const std::string& out_path) {
    std::unordered_set<std::string> done;
    std::ifstream in(out_path);
    if (!in.is_open()) return done;
    std::vector<std::string> valid_lines;
    std::string line;
    bool had_corrupt = false;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        // Must end with '}' and contain "\"task_id\":\""
        auto pos = line.find("\"task_id\":\"");
        if (line.back() != '}' || pos == std::string::npos) {
            had_corrupt = true;
            continue;
        }
        auto start = pos + 11;
        auto end = line.find('"', start);
        if (end == std::string::npos) {
            had_corrupt = true;
            continue;
        }
        std::string tid = line.substr(start, end - start);
        if (done.insert(tid).second) {
            valid_lines.push_back(line);
        } else {
            had_corrupt = true; // dedup on resume
        }
    }
    in.close();
    if (had_corrupt) {
        std::string tmp = out_path + ".clean_tmp";
        std::ofstream out(tmp, std::ios::trunc);
        for (const auto& l : valid_lines) out << l << "\n";
        out.close();
        std::rename(tmp.c_str(), out_path.c_str());
    }
    return done;
}

int main(int argc, char** argv) {
    std::string plan_path, out_path, single_task_id;
    bool pilot_only = false;
    int limit_tasks = -1;

    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--plan" && i + 1 < argc) plan_path = argv[++i];
        else if (arg == "--out" && i + 1 < argc) out_path = argv[++i];
        else if (arg == "--pilot-only") pilot_only = true;
        else if (arg == "--task-id" && i + 1 < argc) single_task_id = argv[++i];
        else if (arg == "--limit" && i + 1 < argc) limit_tasks = std::atoi(argv[++i]);
        else {
            std::fprintf(stderr, "Unknown arg: %s\n", arg.c_str());
            return 2;
        }
    }
    if (plan_path.empty() || out_path.empty()) {
        std::fprintf(stderr, "Usage: %s --plan plan.csv --out out.jsonl [--pilot-only] [--task-id ID] [--limit N]\n", argv[0]);
        return 2;
    }

    std::ifstream pf(plan_path);
    if (!pf.is_open()) {
        std::fprintf(stderr, "FATAL: cannot open plan %s\n", plan_path.c_str());
        return 2;
    }
    std::string header_line;
    std::getline(pf, header_line);
    std::vector<Task> tasks;
    std::string row;
    while (std::getline(pf, row)) {
        if (row.empty()) continue;
        std::stringstream ss(row);
        std::string cols[8];
        for (int c = 0; c < 8; ++c) std::getline(ss, cols[c], ',');
        Task t;
        t.task_id = cols[0];
        t.exp = cols[1];
        t.pilot = std::atoi(cols[2].c_str());
        t.height = std::atoi(cols[3].c_str());
        t.cohort = cols[4];
        t.prefix_hex = cols[5];
        t.scan_mode = cols[6];
        t.range_lo = static_cast<uint32_t>(std::stoul(cols[7]));
        std::string c8;
        std::getline(ss, c8, ',');
        t.range_hi = static_cast<uint32_t>(std::stoul(c8));
        if (pilot_only && t.pilot != 1) continue;
        if (!single_task_id.empty() && t.task_id != single_task_id) continue;
        tasks.push_back(t);
    }

    auto done = load_completed_ids(out_path);
    std::FILE* out_fp = std::fopen(out_path.c_str(), "a");
    if (!out_fp) {
        std::fprintf(stderr, "FATAL: cannot open output %s\n", out_path.c_str());
        return 2;
    }

#ifdef __CUDACC__
    int dev_count = 0;
    CUDA_CHECK(cudaGetDeviceCount(&dev_count));
    if (dev_count <= 0) {
        std::fprintf(stderr, "FATAL: no CUDA device available!\n");
        return 2;
    }
    cudaDeviceProp prop;
    CUDA_CHECK(cudaGetDeviceProperties(&prop, 0));
    std::fprintf(stderr, "[sha256d_gpu] Device: %s (SMs=%d), tasks_selected=%zu, already_done=%zu\n",
                 prop.name, prop.multiProcessorCount, tasks.size(), done.size());
    uint32_t* d_hits = nullptr;
    uint32_t* d_cnt = nullptr;
    CUDA_CHECK(cudaMalloc(&d_hits, MAX_HITS_PER_TASK * sizeof(uint32_t)));
    CUDA_CHECK(cudaMalloc(&d_cnt, sizeof(uint32_t)));
    int blocks_grid = prop.multiProcessorCount * 32;
    int threads_block = 256;
#else
    std::fprintf(stderr, "[sha256d_cpu] Running CPU mode, tasks_selected=%zu, already_done=%zu\n",
                 tasks.size(), done.size());
#endif

    int ran = 0;
    for (const auto& t : tasks) {
        if (done.count(t.task_id)) continue;
        if (limit_tasks >= 0 && ran >= limit_tasks) break;

        uint8_t hdr76[76];
        parse_hex76(t.prefix_hex, hdr76);
        uint32_t mid[8], tail[3];
        compute_midstate(hdr76, mid, tail);

        int mode = -1;
        if (t.scan_mode == "BE_5LANES") mode = 0;
        else if (t.scan_mode == "BE_5CONTIG") mode = 1;
        else if (t.scan_mode == "LE_RANGE") mode = 2;
        else {
            std::fprintf(stderr, "FATAL: unknown scan_mode %s\n", t.scan_mode.c_str());
            return 3;
        }
        if (t.range_hi <= t.range_lo) {
            std::fprintf(stderr, "FATAL: empty range on %s\n", t.task_id.c_str());
            return 3;
        }
        uint32_t count = t.range_hi - t.range_lo;
        std::vector<uint32_t> hits;

#ifdef __CUDACC__
        uint32_t zero = 0;
        CUDA_CHECK(cudaMemcpy(d_cnt, &zero, sizeof(uint32_t), cudaMemcpyHostToDevice));
        scan_kernel<<<blocks_grid, threads_block>>>(
            mid[0], mid[1], mid[2], mid[3], mid[4], mid[5], mid[6], mid[7],
            tail[0], tail[1], tail[2], mode, t.range_lo, count, d_hits, d_cnt
        );
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaDeviceSynchronize());
        uint32_t h_cnt = 0;
        CUDA_CHECK(cudaMemcpy(&h_cnt, d_cnt, sizeof(uint32_t), cudaMemcpyDeviceToHost));
        if (h_cnt > MAX_HITS_PER_TASK) {
            std::fprintf(stderr, "FATAL: hit overflow %u on %s\n", h_cnt, t.task_id.c_str());
            return 5;
        }
        if (h_cnt > 0) {
            hits.resize(h_cnt);
            CUDA_CHECK(cudaMemcpy(hits.data(), d_hits, h_cnt * sizeof(uint32_t), cudaMemcpyDeviceToHost));
        }
#else
        for (uint32_t idx = 0; idx < count; ++idx) {
            uint32_t x = t.range_lo + idx;
            uint32_t n_be;
            if (mode == 0) {
                uint32_t slot = x / W_LANE;
                uint32_t rem = x % W_LANE;
                uint32_t lane = (slot == 0u) ? 0u : (slot + 1u);
                n_be = lane * W_LANE + rem;
            } else if (mode == 1) {
                n_be = x;
            } else {
                n_be = bswap_u32(x);
            }
            if (check_nonce_be_d1_fast(mid, tail[0], tail[1], tail[2], n_be, K_HOST)) {
                hits.push_back(n_be);
            }
        }
#endif

        std::fprintf(out_fp, "{\"task_id\":\"%s\",\"exp\":\"%s\",\"height\":%d,\"cohort\":\"%s\",\"scan_mode\":\"%s\",\"cand_n_be\":[",
                     t.task_id.c_str(), t.exp.c_str(), t.height, t.cohort.c_str(), t.scan_mode.c_str());
        for (size_t k = 0; k < hits.size(); ++k) {
            std::fprintf(out_fp, "%s%u", (k ? "," : ""), hits[k]);
        }
        std::fprintf(out_fp, "]}\n");
        std::fflush(out_fp);
        ++ran;
        if (ran % 50 == 0) {
            std::fprintf(stderr, "[progress] completed %d new tasks (latest=%s)\n", ran, t.task_id.c_str());
        }
    }

#ifdef __CUDACC__
    CUDA_CHECK(cudaFree(d_hits));
    CUDA_CHECK(cudaFree(d_cnt));
#endif
    std::fclose(out_fp);
    std::fprintf(stderr, "[done] newly_completed=%d\n", ran);
    return 0;
}
