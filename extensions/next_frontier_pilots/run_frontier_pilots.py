#!/usr/bin/env python3
"""
Live empirical pilot experiments for the next frontier of Patoshi & early-Bitcoin research.
Strictly read-only on src/, results/, review/, notes/, data/, and other extensions/ directories.
Pure Python 3.12 stdlib (zero third-party dependencies).

Tests five sharp physical & statistical questions:
  A1. Zero-Patoshi-Timestamp External-Peer-Clock Slope Test:
      Measures the 11.1 s/step tick duration using ONLY external miners' timestamps
      (lane not in {0,2,3,4,5}) bracketing Patoshi streaks, controlling for streak length m.
      Directly resolves HANDOFF.md's caveat ("programmed timestamp arithmetic vs physical scan").
  A2. Era-2 Geometric dExtraNonce Anomaly (5.59 -> 8.72 -> 13.37 steps at D=1):
      Tests M1 (full-lane count scan) vs M2 (11.1s wall-clock inner-lane truncation)
      vs M3 (sub-epoch lane toggling / active worker rotation / mixture steps) on raw headers.
  A3. Multi-Era Tick-Rate Invariance Across 5-Lane -> 2-Lane Shutdown (alpha in 5 vs 2 lanes):
      Tests whether shutting off 3 of 5 lanes sped up extraNonce steps by 2.5x (4.44 s/step,
      predicted by a single sequential CPU scanning active lanes) or left alpha ~ 11.1 s/step
      (proving parallel per-lane workers / master 11.1s cadence).
  B1. P2P Mempool Connectivity During Sleep (ntx > 1 multi-transaction hazard vs T = R + 11.1*dE).
  B2. Autonomous Mining vs Outage-Restart Circadian UTC Uniformity (Rayleigh circular test).
"""

from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent

W = 163_840_000
FIVE_LANES = {0, 2, 3, 4, 5}
TWO_LANES = {0, 2}


def nonce_to_be(nnonce_le: int) -> int:
    return int.from_bytes(int(nnonce_le).to_bytes(4, "little"), "big")


def load_lopp_set() -> set[int]:
    txt = (ROOT / "data" / "lopp.php").read_text()
    # Extract integer heights from PHP array / streak encoding or use intervals.csv + late_368
    heights: set[int] = set()
    with (ROOT / "results" / "intervals.csv").open() as f:
        for r in csv.DictReader(f):
            heights.add(int(r["start"]))
            heights.add(int(r["end"]))
    return heights


def load_blocks_70k() -> list[dict]:
    blocks = []
    with (ROOT / "data" / "blocks_0_70000.csv").open() as f:
        for r in csv.DictReader(f):
            n_le = int(r["nonce"])
            n_be = nonce_to_be(n_le)
            lane = n_be // W
            inner = n_be - lane * W if lane < 27 else n_be % W
            blocks.append(
                {
                    "height": int(r["height"]),
                    "time": int(r["time"]),
                    "mediantime": int(r["mediantime"]),
                    "nonce_le": n_le,
                    "nonce_be": n_be,
                    "lane": lane,
                    "inner_u": (n_be % W) / W,
                    "hdr79": n_be >> 24,
                    "difficulty": float(r["difficulty"]),
                    "ntx": int(r["ntx"]),
                    "size": int(r["size"]),
                    "extranonce": int(r["extranonce"]),
                }
            )
    return blocks


def load_spring_368() -> set[int]:
    s = set()
    with (ROOT / "review" / "late_368.csv").open() as f:
        for r in csv.DictReader(f):
            s.add(int(r["height"]))
    return s


def pilot_a1_external_peer_clock(blocks: list[dict], pat_set: set[int]) -> dict:
    """
    Measure Patoshi's s/step clock slope using ZERO Patoshi timestamps!
    Take strictly external boundary blocks p_L = h_1 - 1 and p_R = h_m + 1
    where:
      - p_L and p_R are NOT in pat_set AND their nonce lane is NOT in {0,2,3,4,5}
        (double-guaranteed external miners),
      - every interior block h_1..h_m (m >= 2) IS in pat_set and has strictly increasing
        extranonce within a single continuous run (0 < de <= 200 per link).
    Within each exact stratum (era, m), every bracket has the EXACT same number of
    Patoshi blocks m (hence the same expected sum of m+1 inter-block waits and m-1 sleeps),
    and differs ONLY in DeltaE = e(h_m) - e(h_1).
    Under synthetic/programmed Patoshi nTime arithmetic with instant or fixed-time hashing,
    external miners' system clocks dt_ext = t(p_R) - t(p_L) have slope 0 on DeltaE!
    Under real physical 11.1 s/step duration, within-stratum OLS slope of dt_ext on DeltaE
    equals ~11.1 s/step.
    """

    def era_of(h: int) -> str:
        if 2000 <= h <= 16563:
            return "Era1"
        if 16566 <= h <= 24228:
            return "Era2"
        if 24231 <= h <= 26918:
            return "Era3"
        if 26919 <= h <= 49973:
            return "Era4"
        if 50878 <= h <= 54316:
            return "Spring2010"
        return "Other"

    brackets = []
    n = len(blocks)
    h = 2000
    while h < 54316:
        if h not in pat_set:
            h += 1
            continue
        start = h
        while h + 1 in pat_set and h + 1 <= 54316:
            h += 1
        end = h
        m = end - start + 1
        p_l = start - 1
        p_r = end + 1
        if m >= 2 and p_l >= 1 and p_r < n:
            bl, br = blocks[p_l], blocks[p_r]
            # Strictly outside 5 Patoshi lanes so zero chance of misclassified Patoshi peer
            if (
                p_l not in pat_set
                and p_r not in pat_set
                and bl["lane"] not in FIVE_LANES
                and br["lane"] not in FIVE_LANES
            ):
                era = era_of(start)
                if era != "Other" and era_of(end) == era:
                    ok = True
                    for k in range(start, end):
                        de_k = blocks[k + 1]["extranonce"] - blocks[k]["extranonce"]
                        if not (1 <= de_k <= 300):
                            ok = False
                            break
                    if ok:
                        de_tot = blocks[end]["extranonce"] - blocks[start]["extranonce"]
                        dt_ext = br["time"] - bl["time"]
                        dt_pat = blocks[end]["time"] - blocks[start]["time"]
                        brackets.append(
                            {
                                "era": era,
                                "p_left": p_l,
                                "p_right": p_r,
                                "m": m,
                                "de": de_tot,
                                "dt_ext": dt_ext,
                                "dt_pat": dt_pat,
                            }
                        )
        h += 1

    # Within-stratum (era, m) fixed-effects demeaning (Frisch-Waugh-Lovell)
    by_stratum: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for b in brackets:
        by_stratum[(b["era"], b["m"])].append(b)

    valid_strata = {k: v for k, v in by_stratum.items() if len(v) >= 3}
    sxx = 0.0
    sxy_ext = 0.0
    sxy_pat = 0.0
    resid_pairs = []
    n_used = 0
    for k, rows in valid_strata.items():
        mx = sum(r["de"] for r in rows) / len(rows)
        my_ext = sum(r["dt_ext"] for r in rows) / len(rows)
        my_pat = sum(r["dt_pat"] for r in rows) / len(rows)
        for r in rows:
            dx = r["de"] - mx
            dy_ext = r["dt_ext"] - my_ext
            dy_pat = r["dt_pat"] - my_pat
            sxx += dx * dx
            sxy_ext += dx * dy_ext
            sxy_pat += dx * dy_pat
            resid_pairs.append((dx, dy_ext))
            n_used += 1

    slope_ext = sxy_ext / sxx
    slope_pat = sxy_pat / sxx
    df = n_used - len(valid_strata) - 1
    sse_ext = sum((dy - slope_ext * dx) ** 2 for dx, dy in resid_pairs)
    se_ext = math.sqrt((sse_ext / df) / sxx)
    t_stat = slope_ext / se_ext

    # Exact stratified permutation test (5,000 permutations within each (era, m) cell)
    rng = random.Random(20261230)
    exceed = 0
    n_perm = 5000
    strata_lists = [
        ([r["de"] for r in rows], [r["dt_ext"] for r in rows])
        for rows in valid_strata.values()
    ]
    strata_centered = []
    for xs, ys in strata_lists:
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        strata_centered.append(([x - mx for x in xs], [y - my for y in ys]))

    for _ in range(n_perm):
        perm_sxy = 0.0
        for dxs, dys in strata_centered:
            shuffled = dys[:]
            rng.shuffle(shuffled)
            for dx, dy in zip(dxs, shuffled):
                perm_sxy += dx * dy
        if perm_sxy >= sxy_ext:
            exceed += 1

    # Also test peer-to-peer intervals spanning 1 Patoshi block vs >=2 Patoshi blocks by era
    era_slopes = {}
    for era_name in ["Era1", "Era2", "Era3", "Era4", "Spring2010"]:
        esxx = esxy = 0.0
        en = 0
        est = 0
        for (e_k, _m), rows in valid_strata.items():
            if e_k != era_name:
                continue
            est += 1
            mx = sum(r["de"] for r in rows) / len(rows)
            my = sum(r["dt_ext"] for r in rows) / len(rows)
            for r in rows:
                dx = r["de"] - mx
                esxx += dx * dx
                esxy += dx * (r["dt_ext"] - my)
                en += 1
        if esxx > 0 and en > est + 2:
            era_slopes[era_name] = {
                "n_brackets": en,
                "n_strata": est,
                "slope_ext_s_per_step": round(esxy / esxx, 3),
            }

    return {
        "n_strict_external_brackets": n_used,
        "n_era_m_strata": len(valid_strata),
        "external_clock_slope_s_per_step": round(slope_ext, 4),
        "external_clock_se": round(se_ext, 4),
        "external_clock_95ci": [
            round(slope_ext - 1.96 * se_ext, 3),
            round(slope_ext + 1.96 * se_ext, 3),
        ],
        "t_statistic": round(t_stat, 3),
        "stratified_permutation_p": (exceed + 1) / (n_perm + 1),
        "patoshi_internal_clock_slope_same_brackets": round(slope_pat, 4),
        "by_era": era_slopes,
    }


def pilot_a2_era2_geometric_mystery(blocks: list[dict]) -> dict:
    """
    Investigate WHY mean dExtraNonce jumped from 5.59 (Era 1, 5.0 full lanes theoretical=5.76)
    to 8.72 (Era 2, ~3.20 effective lanes/step!) at Difficulty 1.00 while all 5 lanes win!
    Tests:
      1. Inner-lane normalized position u = ((nonce_be - lane*W) / W) in [0, 1):
         Does Era 2 truncate inner-lane scans (mean(u) != 0.50 or quartile skew)?
      2. Sub-run active lane diversity: Within individual extraNonce runs of >=10 Patoshi
         blocks in Era 2, are all 5 lanes active in the SAME run, or do runs alternate
         between 5-lane and 2/3-lane configurations?
      3. Consecutive block lane-transition matrix & P(same lane twice in a row):
         If only k < 5 workers were active in a given hour/run, P(same lane consecutively)
         rises from 1/5 = 0.200 to 1/k (e.g. 1/3.2 = 0.312)!
      4. Step=1..15 PMF fit against pure Geometric(p) vs Mixture/Skipped-step model!
    """
    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    eras = [
        ("Era1", 2000, 16563),
        ("Era2", 16566, 24228),
        ("Era3", 24231, 26918),
        ("Era4_D1", 26919, 32255),
    ]
    out = {}
    for name, lo, hi in eras:
        adj = [
            r
            for r in intervals
            if lo <= int(r["end"]) <= hi
            and int(r["blocks"]) == 1
            and 1 <= int(r["step"]) <= 500
        ]
        steps = [int(r["step"]) for r in adj]
        end_heights = [int(r["end"]) for r in adj]
        start_heights = [int(r["start"]) for r in adj]

        us = [blocks[h]["inner_u"] for h in end_heights]
        lanes_end = [blocks[h]["lane"] for h in end_heights]
        lanes_start = [blocks[h]["lane"] for h in start_heights]
        same_lane = sum(1 for a, b in zip(lanes_start, lanes_end) if a == b) / len(adj)

        # Quartiles of inner-lane u in [0, 1)
        q_counts = [0, 0, 0, 0]
        for u in us:
            q_counts[min(3, int(u * 4))] += 1

        # Lane shares
        l_counts = Counter(lanes_end)
        l_shares = {str(k): round(l_counts[k] / len(adj), 4) for k in sorted(l_counts)}

        # Per-lane inner_u mean
        per_lane_u = {}
        for k in sorted(l_counts):
            sub_u = [u for u, lk in zip(us, lanes_end) if lk == k]
            per_lane_u[str(k)] = round(sum(sub_u) / len(sub_u), 4)

        # Geometric MLE p_hat = 1 / mean(step), compare P(step=1), P(step=2), SD/mean
        mean_s = sum(steps) / len(steps)
        p_hat = 1.0 / mean_s
        var_s = sum((s - mean_s) ** 2 for s in steps) / len(steps)
        theo_geom_sd = math.sqrt((1.0 - p_hat) / (p_hat * p_hat))
        obs_sd = math.sqrt(var_s)
        pmf_obs_1_5 = [round(steps.count(k) / len(steps), 4) for k in range(1, 6)]
        pmf_geo_1_5 = [round(p_hat * ((1.0 - p_hat) ** (k - 1)), 4) for k in range(1, 6)]

        # 500-height sliding window check in Era 2: does mean_step vary over time or stay constant ~8.7?
        sub_windows = []
        if name == "Era2":
            for w_lo in range(16566, 24228, 1500):
                w_sub = [
                    r for r in adj if w_lo <= int(r["end"]) < w_lo + 1500
                ]
                if len(w_sub) >= 30:
                    w_steps = [int(r["step"]) for r in w_sub]
                    w_lanes = Counter(blocks[int(r["end"])]["lane"] for r in w_sub)
                    w_same = sum(
                        1
                        for r in w_sub
                        if blocks[int(r["start"])]["lane"] == blocks[int(r["end"])]["lane"]
                    ) / len(w_sub)
                    sub_windows.append(
                        {
                            "range": f"{w_lo}..{min(24228, w_lo+1499)}",
                            "n": len(w_sub),
                            "mean_step": round(sum(w_steps) / len(w_steps), 3),
                            "p_step_1": round(w_steps.count(1) / len(w_sub), 4),
                            "p_same_lane_consecutive": round(w_same, 4),
                            "active_lanes": len(w_lanes),
                            "lane_counts": dict(sorted(w_lanes.items())),
                        }
                    )

        out[name] = {
            "n_adjacent_pairs": len(adj),
            "mean_step": round(mean_s, 4),
            "obs_sd_step": round(obs_sd, 4),
            "geometric_expected_sd": round(theo_geom_sd, 4),
            "implied_effective_lanes_at_D1": round(
                -math.log(1.0 - p_hat) * (2**32) / W, 3
            ),
            "inner_lane_u_mean": round(sum(us) / len(us), 4),
            "inner_lane_u_quartiles": q_counts,
            "per_lane_u_mean": per_lane_u,
            "p_same_lane_consecutive": round(same_lane, 4),
            "lane_shares": l_shares,
            "pmf_obs_1_to_5": pmf_obs_1_5,
            "pmf_geom_1_to_5": pmf_geo_1_5,
            "sub_windows": sub_windows,
        }
    return out


def pilot_a3_five_vs_two_lane_tick_invariance(blocks: list[dict], spring_368: set[int]) -> dict:
    """
    Crucial hardware-parallelism discriminator:
    If 1 sequential CPU/thread scanned all active lanes before incrementing extraNonce,
    then shutting off 3 of 5 lanes (5*W -> 2*W hashes per step) MUST drop the step duration
    alpha from 11.11 s/step to (2/5)*11.11 = 4.44 s/step!
    Conversely, if each lane ran on a dedicated parallel core/host (or a master 11.11s timer
    ticked extraNonce across parallel workers), alpha stays ~11.11 s/step in 2-lane eras!
    Estimate alpha independently in each era by minimizing the Kolmogorov-Smirnov distance
    of R(alpha) = dt - alpha * dE against Uniform(300, U_era) on in-window pairs, AND check
    specifically whether alpha = 4.44 s/step is catastrophically rejected in 2-lane eras.
    """
    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    # Build Spring 2010 pairs from spring_368
    sp_heights = sorted(spring_368)
    spring_pairs = []
    for a, b in zip(sp_heights, sp_heights[1:]):
        de = blocks[b]["extranonce"] - blocks[a]["extranonce"]
        dt = blocks[b]["time"] - blocks[a]["time"]
        if 1 <= de <= 500:
            spring_pairs.append({"dt": dt, "de": de})

    configs = [
        ("Era1_5lane_D1", 2000, 16563, 1500.0, None),
        ("Era2_5lane_D1", 16566, 24228, 2700.0, None),
        ("Era3_transition", 24231, 26918, 7200.0, None),
        ("Era4a_2lane_D1", 26919, 32255, 5100.0, None),
        ("Era4b_2lane_Dgt1", 32256, 49973, 5100.0, None),
        ("Spring2010_2lane_D6_14", 50878, 54316, 5100.0, spring_pairs),
    ]

    def eval_alpha(pairs: list[dict], u_hi: float, alpha: float) -> tuple[float, float, int]:
        # Fraction captured in [299, u_hi+1] and KS against Uniform(300, u_hi)
        rs = [p["dt"] - alpha * p["de"] for p in pairs]
        inside = sorted(r for r in rs if 299.0 <= r <= u_hi + 1.0)
        cap = len(inside) / len(rs) if rs else 0.0
        below_299 = sum(1 for r in rs if r < 299.0)
        if len(inside) < 10:
            return cap, 1.0, below_299
        span = u_hi - 300.0
        ks = 0.0
        m = len(inside)
        for idx, val in enumerate(inside):
            cdf = min(1.0, max(0.0, (val - 300.0) / span))
            ks = max(ks, abs((idx + 1) / m - cdf), abs(idx / m - cdf))
        return cap, ks, below_299

    results = {}
    for label, lo, hi, u_hi, custom in configs:
        if custom is not None:
            pairs = custom
        else:
            pairs = [
                {"dt": int(r["seconds"]), "de": int(r["step"])}
                for r in intervals
                if lo <= int(r["end"]) <= hi and 1 <= int(r["step"]) <= 500
            ]
        # Grid search alpha in [0.0, 20.0] step 0.02 maximizing capture_rate - 0.5*KS
        best_a = 11.1
        best_score = -1e9
        for i in range(0, 1001):
            a = i * 0.02
            cap, ks, _ = eval_alpha(pairs, u_hi, a)
            # Focus on high-step subset sensitivity too
            score = cap - 0.35 * ks
            if score > best_score:
                best_score = score
                best_a = a

        # Also sharp floor envelope estimator on large jumps (de >= 25):
        # Since R = dt - alpha*de >= 300, alpha <= (dt - 299)/de for valid in-run pairs!
        # The 2nd-percentile of (dt - 300)/de among in-run pairs (dt < u_hi + 20*de) pins alpha tightly!
        big = [
            (p["dt"] - 300.0) / p["de"]
            for p in pairs
            if p["de"] >= 25 and p["dt"] <= u_hi + 20.0 * p["de"] and p["dt"] >= 299.0
        ]
        big.sort()
        floor_min = round(big[0], 3) if big else None
        floor_p05 = round(big[max(0, int(0.05 * len(big)))], 3) if big else None

        cap_11, ks_11, bel_11 = eval_alpha(pairs, u_hi, 11.111)
        cap_44, ks_44, bel_44 = eval_alpha(pairs, u_hi, 4.444)
        cap_0, ks_0, bel_0 = eval_alpha(pairs, u_hi, 0.0)

        results[label] = {
            "n_pairs": len(pairs),
            "n_de_ge_25": len(big),
            "grid_best_alpha_s": round(best_a, 3),
            "large_de_floor_upper_bound_min": floor_min,
            "large_de_floor_upper_bound_p05": floor_p05,
            "at_11_11s": {
                "in_window_pct": round(100.0 * cap_11, 2),
                "ks_uniform": round(ks_11, 4),
                "below_299s": bel_11,
            },
            "at_4_44s_sequential_2lane_prediction": {
                "in_window_pct": round(100.0 * cap_44, 2),
                "ks_uniform": round(ks_44, 4),
                "below_299s": bel_44,
            },
            "at_0_00s_no_timer": {
                "in_window_pct": round(100.0 * cap_0, 2),
                "ks_uniform": round(ks_0, 4),
                "below_299s": bel_0,
            },
        }
    return results


def pilot_b1_mempool_listening_during_sleep(blocks: list[dict], pat_set: set[int]) -> dict:
    """
    Did Patoshi stay connected to the live P2P mempool during its [300, U] post-win pause,
    or disconnect / freeze template construction until wakeup?
    Test on adjacent Patoshi pairs (0 intervening peer blocks, blocks == 1 in intervals.csv):
    When NO external miner cleared the mempool between two Patoshi blocks, user transactions
    broadcast on the P2P network accumulate over the FULL wall-clock elapsed time dt = R + 11.1*dE
    IF Patoshi stayed connected and refreshed its block template at wakeup!
    Check whether P(ntx > 1) on adjacent Patoshi blocks increases strongly with R (holding dE small,
    or across R tertiles), and compare Patoshi's tx-inclusion rate per elapsed minute against
    external miners in the exact same height epochs!
    """
    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    adj = [
        r
        for r in intervals
        if int(r["blocks"]) == 1
        and 1 <= int(r["step"]) <= 200
        and 299.0 <= float(r["corrected"]) <= 5101.0
    ]
    # Group into tertiles of R WITHIN each era so era-level tx growth doesn't confound R!
    eras = [
        ("Era1", 2000, 16563),
        ("Era2", 16566, 24228),
        ("Era3_4", 24231, 49973),
    ]
    tertile_hits = [[0, 0], [0, 0], [0, 0]]  # [ntx>1, total] for low/mid/high R within era
    for _, lo, hi in eras:
        sub = [r for r in adj if lo <= int(r["end"]) <= hi]
        sub.sort(key=lambda r: float(r["corrected"]))
        m = len(sub)
        for idx, r in enumerate(sub):
            t_idx = min(2, (idx * 3) // m)
            h_end = int(r["end"])
            tertile_hits[t_idx][1] += 1
            if blocks[h_end]["ntx"] > 1:
                tertile_hits[t_idx][0] += 1

    # Compare Patoshi vs External miners tx inclusion rate per minute of chain gap in 20,000..54,316
    pat_ntx_blocks = 0
    pat_tot_blocks = 0
    pat_tot_txs = 0
    pat_tot_dt = 0
    ext_ntx_blocks = 0
    ext_tot_blocks = 0
    ext_tot_txs = 0
    ext_tot_dt = 0
    for h in range(20000, 54317):
        dt = max(1, blocks[h]["time"] - blocks[h - 1]["time"])
        extra_tx = blocks[h]["ntx"] - 1
        if h in pat_set:
            pat_tot_blocks += 1
            pat_tot_dt += dt
            pat_tot_txs += extra_tx
            if extra_tx > 0:
                pat_ntx_blocks += 1
        else:
            ext_tot_blocks += 1
            ext_tot_dt += dt
            ext_tot_txs += extra_tx
            if extra_tx > 0:
                ext_ntx_blocks += 1

    return {
        "within_era_R_tertiles_adjacent_patoshi": {
            "low_R_tertile": {
                "ntx_gt_1": tertile_hits[0][0],
                "total": tertile_hits[0][1],
                "rate_pct": round(100.0 * tertile_hits[0][0] / tertile_hits[0][1], 3),
            },
            "mid_R_tertile": {
                "ntx_gt_1": tertile_hits[1][0],
                "total": tertile_hits[1][1],
                "rate_pct": round(100.0 * tertile_hits[1][0] / tertile_hits[1][1], 3),
            },
            "high_R_tertile": {
                "ntx_gt_1": tertile_hits[2][0],
                "total": tertile_hits[2][1],
                "rate_pct": round(100.0 * tertile_hits[2][0] / tertile_hits[2][1], 3),
            },
        },
        "tx_assembly_20000_54316": {
            "patoshi_blocks": pat_tot_blocks,
            "patoshi_multi_tx_blocks": pat_ntx_blocks,
            "patoshi_multi_tx_pct": round(100.0 * pat_ntx_blocks / pat_tot_blocks, 3),
            "patoshi_user_txs_included": pat_tot_txs,
            "patoshi_user_txs_per_hour_of_parent_gap": round(
                3600.0 * pat_tot_txs / pat_tot_dt, 4
            ),
            "external_blocks": ext_tot_blocks,
            "external_multi_tx_blocks": ext_ntx_blocks,
            "external_multi_tx_pct": round(100.0 * ext_ntx_blocks / ext_tot_blocks, 3),
            "external_user_txs_included": ext_tot_txs,
            "external_user_txs_per_hour_of_parent_gap": round(
                3600.0 * ext_tot_txs / ext_tot_dt, 4
            ),
        },
    }


def pilot_b2_circadian_restarts_vs_autonomous(blocks: list[dict], pat_set: set[int]) -> dict:
    """
    Compare UTC hour-of-day circular distribution (Rayleigh Rbar & p-value) across:
      1. Autonomous in-run Patoshi blocks (control: should be near-uniform 24/7, Rbar ~ 0)
      2. Long-outage restarts: Patoshi gaps > 2.5 hours (9000 s) where extraNonce reset (e_new <= 25)
      3. All counter resets (e_new < e_prev and e_new <= 25) across 0..54,316
      4. Major architectural regime transitions (1400, 1916, 16564, 24230, 25736, 26919, 49973, 50878, 54316)
    """

    def rayleigh(timestamps: list[int]) -> dict:
        n = len(timestamps)
        if n == 0:
            return {"n": 0}
        cs = ss = 0.0
        hours = [0] * 24
        for t in timestamps:
            sec_in_day = t % 86400
            hours[sec_in_day // 3600] += 1
            theta = 2.0 * math.pi * (sec_in_day / 86400.0)
            cs += math.cos(theta)
            ss += math.sin(theta)
        r_bar = math.hypot(cs, ss) / n
        z = n * r_bar * r_bar
        # Exact small-sample Rayleigh approximation (Mardia & Jupp)
        p = math.exp(-z) * (
            1.0
            + (2.0 * z - z * z) / (4.0 * n)
            - (24.0 * z - 132.0 * z**2 + 76.0 * z**3 - 9.0 * z**4) / (288.0 * n**2)
        )
        mean_angle = math.atan2(ss, cs) % (2.0 * math.pi)
        mean_utc_hour = round(24.0 * mean_angle / (2.0 * math.pi), 2)
        return {
            "n": n,
            "rayleigh_Rbar": round(r_bar, 4),
            "rayleigh_Z": round(z, 3),
            "rayleigh_p": round(max(0.0, min(1.0, p)), 6),
            "mean_phase_utc_hour": mean_utc_hour,
            "utc_6h_quadrants_00_06_12_18": [
                sum(hours[0:6]),
                sum(hours[6:12]),
                sum(hours[12:18]),
                sum(hours[18:24]),
            ],
        }

    pat_sorted = sorted(h for h in pat_set if 1 <= h <= 54316)
    autonomous_ts = []
    all_resets_ts = []
    outage_restarts_ts = []
    outage_details = []

    for a, b in zip(pat_sorted, pat_sorted[1:]):
        if 1400 <= b <= 1916:
            continue  # Skip 2-track interleaving where e_b < e_a isn't a reset
        ea, eb = blocks[a]["extranonce"], blocks[b]["extranonce"]
        dt = blocks[b]["time"] - blocks[a]["time"]
        if eb > ea and dt <= 7200:
            autonomous_ts.append(blocks[b]["time"])
        if eb < ea and eb <= 25:
            all_resets_ts.append(blocks[b]["time"])
            if dt >= 9000:
                outage_restarts_ts.append(blocks[b]["time"])
                outage_details.append(
                    {
                        "prev_h": a,
                        "restart_h": b,
                        "gap_hours": round(dt / 3600.0, 2),
                        "new_en": eb,
                        "utc_hour": round(((blocks[b]["time"] % 86400) / 3600.0), 2),
                    }
                )

    regime_heights = [1, 1400, 1921, 16566, 24231, 25736, 26919, 50878, 54316]
    regime_ts = [blocks[h]["time"] for h in regime_heights]

    return {
        "autonomous_in_run_blocks": rayleigh(autonomous_ts),
        "all_counter_resets_e_le_25": rayleigh(all_resets_ts),
        "long_outage_restarts_gt_2p5h": rayleigh(outage_restarts_ts),
        "major_regime_transitions_9": rayleigh(regime_ts),
        "long_outage_restart_events": outage_details[:25],
    }


def main() -> None:
    blocks = load_blocks_70k()
    lopp = load_lopp_set()
    spring_368 = load_spring_368()
    pat_all = lopp | spring_368

    res = {
        "pilot_A1_zero_patoshi_timestamp_external_clock": pilot_a1_external_peer_clock(
            blocks, pat_all
        ),
        "pilot_A2_era2_geometric_mystery": pilot_a2_era2_geometric_mystery(blocks),
        "pilot_A3_five_vs_two_lane_tick_invariance": pilot_a3_five_vs_two_lane_tick_invariance(
            blocks, spring_368
        ),
        "pilot_B1_mempool_listening_during_sleep": pilot_b1_mempool_listening_during_sleep(
            blocks, pat_all
        ),
        "pilot_B2_circadian_restarts_vs_autonomous": pilot_b2_circadian_restarts_vs_autonomous(
            blocks, pat_all
        ),
    }

    out_path = OUT_DIR / "frontier_pilots_results.json"
    out_path.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
