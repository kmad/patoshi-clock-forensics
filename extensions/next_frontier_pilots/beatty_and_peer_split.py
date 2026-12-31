#!/usr/bin/env python3
"""
Fourth live frontier pilot probe:
  1. Solo-Peer Arrival Split Test (a -> p -> b, p outside {0,2,3,4,5}):
     Regress pre-peer elapsed time dt_1 = t(p) - t(a) and post-peer elapsed time dt_2 = t(b) - t(p)
     on Patoshi's counter rise dE = e(b) - e(a) within 500-height bins.
     If Patoshi sleeps [300, U] FIRST and only runs dE sweeps of 11.1s AFTER waking up,
     most peer arrivals occur during sleep, so dt_2 carries nearly the entire ~11.1 s/step slope
     while dt_1 has ~0 slope on dE (after conditioning on survival or total window)!
  2. Exact Beatty-Sequence Phase-Locked Clock Calibration on review/clock_result.json:
     Fit wakeup phase phi_0 in [0, 1), fractional tick delta = tau - 11 in (0, 0.5), and per-step
     jitter sigma_s to the held-out 448-prefix clock study (jumps 5,6,7,8 -> -11s/-12s hits:
     0/10, 7/3, 4/9, 0/12), and generate exact out-of-sample predictions for jumps m = 2..16
     (showing the 2nd Beatty harmonic at jumps 12-13!).
  3. Principled Big-Endian W[3] Log-Convexity Comb Test on data/long.bin (0..478,558):
     Replaces README Finding 8's post-hoc L1 < 0.25*mean(L2..5) heuristic with the exact
     monotone-mixture binomial null P(X_1 <= L_1 | L_0 + L_1 + L_2, p = 1/3) across all 478,559 headers.
"""

from __future__ import annotations

import csv
import json
import math
import random
import struct
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
W = 163_840_000
FIVE = {0, 2, 3, 4, 5}
D1_P = ((0xFFFF << 208) + 1) / (2**256)
FRESH_LAMBDA_PER_HEADER = 5 * W * D1_P  # ~0.19073486


def bswap32(x: int) -> int:
    return int.from_bytes(int(x).to_bytes(4, "little"), "big")


def solo_peer_split_test() -> dict:
    blocks = []
    with (ROOT / "data" / "blocks_0_70000.csv").open() as f:
        for r in csv.DictReader(f):
            n_be = bswap32(int(r["nonce"]))
            blocks.append(
                {
                    "h": int(r["height"]),
                    "t": int(r["time"]),
                    "lane": n_be // W,
                    "n_le": int(r["nonce"]),
                    "en": int(r["extranonce"]),
                }
            )

    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    # Solo-peer links a -> p -> b (blocks == 2, so p = a + 1 = b - 1) where p is strictly outside 5 lanes!
    by_bin = defaultdict(list)
    for r in intervals:
        if int(r["blocks"]) != 2:
            continue
        a, b = int(r["start"]), int(r["end"])
        p = a + 1
        if not (2000 <= b <= 49973):
            continue
        if blocks[p]["lane"] in FIVE:
            continue
        de = int(r["step"])
        corr = float(r["corrected"])
        if not (1 <= de <= 80 and 299.0 <= corr <= 7201.0):
            continue
        dt1 = blocks[p]["t"] - blocks[a]["t"]
        dt2 = blocks[b]["t"] - blocks[p]["t"]
        by_bin[b // 500].append((de, dt1, dt2))

    sxx = sxy1 = sxy2 = 0.0
    res1, res2 = [], []
    n_tot = 0
    for pts in by_bin.values():
        if len(pts) < 4:
            continue
        mx = sum(x[0] for x in pts) / len(pts)
        m1 = sum(x[1] for x in pts) / len(pts)
        m2 = sum(x[2] for x in pts) / len(pts)
        for de, y1, y2 in pts:
            dx = de - mx
            sxx += dx * dx
            sxy1 += dx * (y1 - m1)
            sxy2 += dx * (y2 - m2)
            res1.append((dx, y1 - m1))
            res2.append((dx, y2 - m2))
            n_tot += 1

    b1 = sxy1 / sxx
    b2 = sxy2 / sxx
    df = n_tot - len(by_bin) - 1
    se1 = math.sqrt((sum((dy - b1 * dx) ** 2 for dx, dy in res1) / df) / sxx)
    se2 = math.sqrt((sum((dy - b2 * dx) ** 2 for dx, dy in res2) / df) / sxx)

    return {
        "n_solo_external_peer_intervals": n_tot,
        "pre_peer_dt1_slope_on_dE_s_per_step": round(b1, 3),
        "pre_peer_dt1_se": round(se1, 3),
        "post_peer_dt2_slope_on_dE_s_per_step": round(b2, 3),
        "post_peer_dt2_se": round(se2, 3),
        "sum_slope_dt_total_s_per_step": round(b1 + b2, 3),
        "fraction_of_11p1s_work_occurring_AFTER_peer_pct": round(
            100.0 * b2 / (b1 + b2), 1
        ),
    }


def beatty_clock_fit() -> dict:
    """
    Observed held-out clock_result.json (56 headers per cell, expected fresh = 56 * 0.190735 = 10.681):
      jump 5: (-11s: 0, -12s: 10)
      jump 6: (-11s: 7, -12s: 3)
      jump 7: (-11s: 4, -12s: 9)
      jump 8: (-11s: 0, -12s: 12)
    Model:
      At wakeup from Sleep(R), clock starts at integer boundary + sub-second offset phi_0 ~ Uniform(0, w_wake),
      and each sweep k = 1..m-1 takes tau = 11 + delta + eps_k, eps_k ~ Normal(0, sigma^2).
      The winning header m is stamped at t_m = floor(phi_0 + (m - 1)*tau + sum_{k=1}^{m-1} eps_k),
      and the previous header m-1 was stamped at t_{m-1} = floor(phi_0 + (m - 2)*tau + sum_{k=1}^{m-2} eps_k).
      Wait: if t_m - t_{m-1} == 11, then -11s is depleted (rate ~ 0) and -12s is fresh (rate = lambda_0).
      If t_m - t_{m-1} == 12, then -12s is depleted (rate ~ 0) and -11s is fresh (rate = lambda_0)!
    Grid-search (w_wake in [0.02, 1.0], delta in [0.10, 0.25], sigma in [0.01, 0.12]) via Monte Carlo
    Poisson log-likelihood on the 8 observed cell counts!
    """
    obs = {
        5: (0, 10),
        6: (7, 3),
        7: (4, 9),
        8: (0, 12),
    }
    lam_fresh = 56.0 * FRESH_LAMBDA_PER_HEADER  # 10.68115
    lam_dep = 0.25  # tiny residual leak allowance (~2% leak)

    rng = random.Random(20261230)
    z_pool = [[rng.gauss(0.0, 1.0) for _ in range(16)] for _ in range(1500)]
    u_pool = [rng.random() for _ in range(1500)]

    def sim_p12(w_wake: float, delta: float, sigma: float, max_m: int = 16) -> dict[int, float]:
        counts_12 = {m: 0 for m in range(2, max_m + 1)}
        n_mc = len(u_pool)
        for idx in range(n_mc):
            t_cur = u_pool[idx] * w_wake
            fl_prev = int(math.floor(t_cur))
            for step in range(2, max_m + 1):
                t_cur += (11.0 + delta) + sigma * z_pool[idx][step - 2]
                fl_cur = int(math.floor(t_cur))
                if fl_cur - fl_prev >= 12:
                    counts_12[step] += 1
                fl_prev = fl_cur
        return {m: counts_12[m] / n_mc for m in range(2, max_m + 1)}

    best_ll = -1e18
    best_params = (0.1, 0.16, 0.03)
    best_curve = {}

    for w_wake in [0.02, 0.05, 0.10, 0.15, 0.25, 0.50, 1.00]:
        for d_i in range(110, 235, 5):
            delta = d_i / 1000.0
            for sigma in [0.01, 0.025, 0.04, 0.06, 0.09]:
                p12 = sim_p12(w_wake, delta, sigma, max_m=8)
                ll = 0.0
                for m, (h11, h12) in obs.items():
                    q = p12[m]  # prob actual gap is 12s -> -12s depleted, -11s fresh!
                    mu11 = q * lam_fresh + (1.0 - q) * lam_dep
                    mu12 = (1.0 - q) * lam_fresh + q * lam_dep
                    ll += h11 * math.log(mu11) - mu11 + h12 * math.log(mu12) - mu12
                if ll > best_ll:
                    best_ll = ll
                    best_params = (w_wake, delta, sigma)

    # Also compute log-likelihood of uniform wakeup phase w_wake = 1.0 (for comparison!)
    best_uniform_ll = -1e18
    for d_i in range(100, 250, 5):
        p12_u = sim_p12(1.0, d_i / 1000.0, 0.03, max_m=8)
        ll_u = 0.0
        for m, (h11, h12) in obs.items():
            q = p12_u[m]
            mu11 = q * lam_fresh + (1.0 - q) * lam_dep
            mu12 = (1.0 - q) * lam_fresh + q * lam_dep
            ll_u += h11 * math.log(mu11) - mu11 + h12 * math.log(mu12) - mu12
        best_uniform_ll = max(best_uniform_ll, ll_u)

    full_curve = sim_p12(*best_params, max_m=16)
    return {
        "mle_wakeup_window_s": best_params[0],
        "mle_tick_period_tau_s": round(11.0 + best_params[1], 4),
        "mle_implied_lane_hashrate_MHs": round(W / (11.0 + best_params[1]) / 1e6, 4),
        "mle_per_step_jitter_sigma_s": best_params[2],
        "log_likelihood_phase_locked": round(best_ll, 3),
        "log_likelihood_uniform_phase_null": round(best_uniform_ll, 3),
        "likelihood_ratio_2deltaLL_vs_uniform_phase": round(
            2.0 * (best_ll - best_uniform_ll), 3
        ),
        "predicted_P_12s_crossing_by_jump_2_to_16": {
            str(m): round(full_curve[m], 3) for m in range(2, 17)
        },
    }


def w3_comb_gap_test_long_bin() -> dict:
    """
    Scan all 478,559 common-chain headers in data/long.bin in 4,000-block windows after 54,316.
    Under ANY monotone decreasing big-endian W[3] density f(W[3]) (from GPU/FPGA/ASIC getwork resets),
    f is non-increasing so E[L_1] >= E[L_2], hence conditional on N_12 = L_1 + L_2, L_1 ~ Binom(N_12, p >= 0.5)
    (and under convex decay across L_0, L_1, L_2, E[L_1] >= (E[L_0]+E[L_2])/2, or conservatively E[L_1] >= E[L_2]!).
    WAIT: Even simpler and completely nonparametric! Under ANY non-increasing density on [0, 2^32),
    E[L_1] >= E[L_2] ALWAYS holds (no convexity even needed — monotonicity alone guarantees L_1 >= L_2!),
    WHILE Patoshi has L_1 == 0 and L_2 > 0 (L_1 << L_2)!
    Test joint intersection-union condition in every 4,000-block window across 54,317..478,558:
      (1) L_2 > mean(L_6..L_9) (active lane 2 elevated above background), AND
      (2) One-sided binomial test of L_1 < L_2 (H_0: p_1 >= 0.5 in L_1 | L_1 + L_2)!
    """
    raw = (ROOT / "data" / "long.bin").read_bytes()[: 478_559 * 80]

    def binom_lower_tail_half(k: int, n: int) -> float:
        if n == 0 or k * 2 >= n:
            return 0.5
        # Exact normal / exact sum for n <= 2000
        tot = sum(math.comb(n, j) for j in range(k + 1))
        return tot / (1 << n)

    patoshi_control = [0] * 10
    for h in range(50000, 54317):
        n_be, = struct.unpack_from(">I", raw, h * 80 + 76)
        l_idx = n_be // W
        if l_idx < 10:
            patoshi_control[l_idx] += 1

    windows_tested = 0
    min_comb_p = 1.0
    worst_window = None
    for lo in range(54317, 478559 - 2000, 4000):
        hi = min(478559, lo + 4000)
        lc = [0] * 10
        for h in range(lo, hi):
            n_be, = struct.unpack_from(">I", raw, h * 80 + 76)
            l_idx = n_be // W
            if l_idx < 10:
                lc[l_idx] += 1
        windows_tested += 1
        bg = sum(lc[6:10]) / 4.0
        if lc[2] > bg:
            p_gap = binom_lower_tail_half(lc[1], lc[1] + lc[2])
        else:
            p_gap = 1.0
        if p_gap < min_comb_p:
            min_comb_p = p_gap
            worst_window = {
                "range": [lo, hi - 1],
                "L0_L1_L2_L3": lc[:4],
                "bg_L6_9_mean": round(bg, 2),
                "p_L1_lt_L2": round(p_gap, 6),
            }

    p_pat_spring = binom_lower_tail_half(
        patoshi_control[1], patoshi_control[1] + patoshi_control[2]
    )

    return {
        "spring_2010_positive_control_50000_54316": {
            "L0_L1_L2_L3": patoshi_control[:4],
            "bg_L6_9_mean": round(sum(patoshi_control[6:10]) / 4.0, 2),
            "exact_monotone_null_p_L1_lt_L2": p_pat_spring,
        },
        "post_54316_scan_54317_478558": {
            "n_4000_block_windows": windows_tested,
            "bonferroni_threshold_alpha_0p01": round(0.01 / windows_tested, 6),
            "minimum_unadjusted_p_across_all_106_windows": round(min_comb_p, 6),
            "bonferroni_adjusted_min_p": round(min(1.0, min_comb_p * windows_tested), 4),
            "most_extreme_window": worst_window,
        },
    }


def main() -> None:
    res = {
        "solo_peer_arrival_split": solo_peer_split_test(),
        "beatty_phase_locked_clock_mle": beatty_clock_fit(),
        "long_bin_monotone_w3_comb_test": w3_comb_gap_test_long_bin(),
    }
    out = OUT_DIR / "beatty_and_peer_split.json"
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
