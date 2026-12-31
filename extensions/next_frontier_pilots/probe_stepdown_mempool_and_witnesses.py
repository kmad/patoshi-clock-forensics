#!/usr/bin/env python3
"""
Second live frontier pilot probe:
  1. Pinpoint exact change-points of the newly discovered Summer 2009 Worker Step-Down Cascade
     (k = 5 -> 4 -> 3 -> 2 independent parallel lane workers) and test zero-parameter
     geometric step prediction E[dE] = 1 / (1 - exp(-k * W / 2^32)) and lane-repeat 1/k law.
  2. Epoch-stratified (Simpson-paradox-free) test of Patoshi vs External mempool transaction
     collection per parent-gap hour (testing whether Patoshi called CreateNewBlock() BEFORE
     or AFTER its [300, U] sleep window!).
  3. Joint analysis of all multi-solution SHA-256d real & counterfactual witnesses across
     results/witnesses.csv, review/clock_witnesses.csv, and review/twin_witnesses.csv to test
     surviving parallel lane-polling models after review/six_headers.py.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
W = 163_840_000
D1_P = ((0xFFFF << 208) + 1) / (2**256)


def nonce_to_be(nnonce_le: int) -> int:
    return int.from_bytes(int(nnonce_le).to_bytes(4, "little"), "big")


def load_blocks() -> list[dict]:
    blocks = []
    with (ROOT / "data" / "blocks_0_70000.csv").open() as f:
        for r in csv.DictReader(f):
            n_be = nonce_to_be(int(r["nonce"]))
            blocks.append(
                {
                    "height": int(r["height"]),
                    "time": int(r["time"]),
                    "nonce_be": n_be,
                    "lane": n_be // W,
                    "inner": n_be % W,
                    "ntx": int(r["ntx"]),
                    "size": int(r["size"]),
                    "cb_value": float(r["cb_value"]),
                    "extranonce": int(r["extranonce"]),
                    "difficulty": float(r["difficulty"]),
                }
            )
    return blocks


def probe_worker_cascade(blocks: list[dict]) -> dict:
    """
    Pinpoint exact last/first active blocks of each lane worker during 2009 (heights 2000..32255)
    and compare observed adjacent mean(dExtraNonce) and P(same_lane) against the parameter-free
    k-parallel-worker law:
       p_win(k) = 1 - (1 - D1_P)^(k * W) = 1 - exp(-k * W * D1_P)
       E[dE | k] = 1 / p_win(k)
       P(same_lane | k equal workers) = 1 / k
    """
    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = [
            r
            for r in csv.DictReader(f)
            if 2000 <= int(r["end"]) <= 32255 and 1 <= int(r["step"]) <= 500
        ]

    # Track last height each lane appears in 2000..32255
    pat_heights = sorted(
        {int(r["start"]) for r in intervals} | {int(r["end"]) for r in intervals}
    )
    lane_heights = {j: [h for h in pat_heights if blocks[h]["lane"] == j] for j in [0, 2, 3, 4, 5]}

    # Find exact regime boundaries by inspecting lane presence in 250-block bins
    # Specifically find last main-run appearance of lane 5, lane 4, lane 0's summer dropout & autumn return, and lane 3!
    lane_milestones = {}
    for j, hs in lane_heights.items():
        # Find gaps > 1000 heights between appearances of lane j
        big_gaps = [(a, b, b - a) for a, b in zip(hs, hs[1:]) if b - a > 800]
        lane_milestones[str(j)] = {
            "total_blocks": len(hs),
            "first_h": hs[0] if hs else None,
            "last_h": hs[-1] if hs else None,
            "gaps_gt_800_heights": big_gaps,
        }

    # Test clean single-regime plateaus where active worker set S is stationary!
    # Let's discover the clean plateaus from the gap boundaries:
    # Check lane 5 last block before dropout, lane 4 last block before dropout, etc.
    l5_last_main = [h for h in lane_heights[5] if h < 25000][-1]
    l4_last_main = [h for h in lane_heights[4] if h < 25000][-1]
    # Check lane 0 summer dropout
    l0_gaps = [(a, b) for a, b in zip(lane_heights[0], lane_heights[0][1:]) if b - a > 400]

    # Define stationary worker-set regimes based on exact lane dropout heights
    regimes = [
        ("k5_early_2000_18032", 2000, l5_last_main, {0, 2, 3, 4, 5}),
        ("k4_no_lane5_18033_21308", l5_last_main + 1, l4_last_main, {0, 2, 3, 4}),
        ("k2_lanes23_summer_21467_24228", 21467, 24228, {2, 3}),
        ("k2_lanes02_winter_26919_32255", 26919, 32255, {0, 2}),
    ]

    regime_stats = []
    for name, lo, hi, expected_set in regimes:
        adj = [
            r
            for r in intervals
            if lo <= int(r["start"]) and int(r["end"]) <= hi and int(r["blocks"]) == 1
        ]
        # Also filter out e<=255 lane-0 restart exceptions in 21467..24228 noted in status.md
        adj_pure = [
            r
            for r in adj
            if blocks[int(r["start"])]["lane"] in expected_set
            and blocks[int(r["end"])]["lane"] in expected_set
        ]
        k = len(expected_set)
        p_win = 1.0 - math.exp(-k * W * D1_P)
        theo_mean_de = 1.0 / p_win
        theo_same_lane = 1.0 / k

        for tag, sample in [("all_adjacent", adj), ("pure_active_set", adj_pure)]:
            if not sample:
                continue
            steps = [int(r["step"]) for r in sample]
            mean_de = sum(steps) / len(sample)
            sd_de = math.sqrt(sum((s - mean_de) ** 2 for s in steps) / len(sample))
            se_de = sd_de / math.sqrt(len(sample))
            same = sum(
                1
                for r in sample
                if blocks[int(r["start"])]["lane"] == blocks[int(r["end"])]["lane"]
            ) / len(sample)
            lc = Counter(blocks[int(r["end"])]["lane"] for r in sample)
            if tag == "all_adjacent":
                regime_stats.append(
                    {
                        "regime": name,
                        "height_range": [lo, hi],
                        "k_workers": k,
                        "n_adj": len(sample),
                        "n_pure_set": len(adj_pure),
                        "theo_mean_dE": round(theo_mean_de, 3),
                        "obs_mean_dE_all": round(mean_de, 3),
                        "obs_se_dE": round(se_de, 3),
                        "obs_mean_dE_pure": round(
                            sum(int(r["step"]) for r in adj_pure) / len(adj_pure), 3
                        )
                        if adj_pure
                        else None,
                        "z_vs_zero_param_theory_pure": round(
                            (
                                sum(int(r["step"]) for r in adj_pure) / len(adj_pure)
                                - theo_mean_de
                            )
                            / (sd_de / math.sqrt(len(adj_pure))),
                            2,
                        )
                        if adj_pure
                        else None,
                        "theo_p_same_lane": round(theo_same_lane, 4),
                        "obs_p_same_lane_all": round(same, 4),
                        "obs_p_same_lane_pure": round(
                            sum(
                                1
                                for r in adj_pure
                                if blocks[int(r["start"])]["lane"]
                                == blocks[int(r["end"])]["lane"]
                            )
                            / len(adj_pure),
                            4,
                        )
                        if adj_pure
                        else None,
                        "lane_counts": {str(x): lc[x] for x in sorted(lc)},
                    }
                )

    return {
        "lane_milestones_2000_32255": lane_milestones,
        "l0_gaps_gt_400": l0_gaps,
        "stationary_worker_plateaus": regime_stats,
    }


def probe_epoch_stratified_mempool(blocks: list[dict]) -> dict:
    """
    Test Simpson-paradox-free mempool collection within 2,500-block epochs from 0..54,316:
    Does Patoshi collect user transactions at 100% of external miners' rate per elapsed parent-gap hour
    (proving CreateNewBlock() runs AFTER the [300, U] sleep, right before hashing),
    OR at a discounted fraction (proving template freeze BEFORE sleep or fee/policy filtering)?
    Also check fee-paying blocks (cb_value > 50.0)!
    """
    pat_set = set()
    with (ROOT / "results" / "intervals.csv").open() as f:
        for r in csv.DictReader(f):
            pat_set.add(int(r["start"]))
            pat_set.add(int(r["end"]))
    with (ROOT / "review" / "late_368.csv").open() as f:
        for r in csv.DictReader(f):
            pat_set.add(int(r["height"]))

    epoch_rows = []
    tot_pat_tx = 0
    tot_pat_expected_from_ext_rate = 0.0
    pat_fee_blocks = 0
    ext_fee_blocks = 0

    for lo in range(0, 55000, 2500):
        hi = min(54316, lo + 2499)
        if lo > hi:
            break
        p_tx = e_tx = 0
        p_dt = e_dt = 0
        p_n = e_n = 0
        p_multi = e_multi = 0
        for h in range(max(1, lo), hi + 1):
            dt = max(1, min(7200, blocks[h]["time"] - blocks[h - 1]["time"]))
            utx = blocks[h]["ntx"] - 1
            has_fee = blocks[h]["cb_value"] > 50.00000001
            if h in pat_set:
                p_n += 1
                p_dt += dt
                p_tx += utx
                if utx > 0:
                    p_multi += 1
                if has_fee:
                    pat_fee_blocks += 1
            else:
                e_n += 1
                e_dt += dt
                e_tx += utx
                if utx > 0:
                    e_multi += 1
                if has_fee:
                    ext_fee_blocks += 1

        if p_n >= 10 and e_n >= 10 and e_dt > 0:
            ext_rate_per_s = e_tx / e_dt
            exp_p_tx = ext_rate_per_s * p_dt
            tot_pat_tx += p_tx
            tot_pat_expected_from_ext_rate += exp_p_tx
            epoch_rows.append(
                {
                    "range": f"{lo}..{hi}",
                    "pat_n": p_n,
                    "ext_n": e_n,
                    "pat_utx": p_tx,
                    "pat_expected_utx_at_ext_rate": round(exp_p_tx, 2),
                    "pat_utx_per_hr": round(3600.0 * p_tx / p_dt, 3),
                    "ext_utx_per_hr": round(3600.0 * e_tx / e_dt, 3),
                    "pat_multi_pct": round(100.0 * p_multi / p_n, 2),
                    "ext_multi_pct": round(100.0 * e_multi / e_n, 2),
                }
            )

    # Also test: on Patoshi multi-tx blocks (utx > 0) with 0 intervening peer blocks,
    # compare R distribution of multi-tx blocks vs single-tx blocks within the same era!
    with (ROOT / "results" / "intervals.csv").open() as f:
        adj_e1 = [
            r
            for r in csv.DictReader(f)
            if 2000 <= int(r["end"]) <= 24228
            and int(r["blocks"]) == 1
            and 299 <= float(r["corrected"]) <= 2701
        ]
    # Normalize R to [0, 1] within Era 1 [300, 1500] and Era 2 [300, 2700]
    u_multi = []
    u_single = []
    for r in adj_e1:
        h = int(r["end"])
        u_max = 1500.0 if h <= 16563 else 2700.0
        u_r = (float(r["corrected"]) - 300.0) / (u_max - 300.0)
        if blocks[h]["ntx"] > 1:
            u_multi.append(u_r)
        else:
            u_single.append(u_r)

    return {
        "stratified_observed_patoshi_utx": tot_pat_tx,
        "stratified_expected_patoshi_utx_if_equal_to_external": round(
            tot_pat_expected_from_ext_rate, 2
        ),
        "patoshi_to_external_rate_ratio_epoch_adjusted": round(
            tot_pat_tx / tot_pat_expected_from_ext_rate, 4
        )
        if tot_pat_expected_from_ext_rate > 0
        else None,
        "patoshi_fee_collecting_blocks_0_54316": pat_fee_blocks,
        "external_fee_collecting_blocks_0_54316": ext_fee_blocks,
        "adjacent_normalized_sleep_R_mean_when_ntx_gt_1": round(
            sum(u_multi) / len(u_multi), 4
        )
        if u_multi
        else None,
        "adjacent_normalized_sleep_R_mean_when_ntx_eq_1": round(
            sum(u_single) / len(u_single), 4
        ),
        "n_adj_ntx_gt_1_era1_2": len(u_multi),
        "by_2500_block_epoch": [r for r in epoch_rows if r["pat_utx"] + r["pat_expected_utx_at_ext_rate"] > 5],
    }


def probe_witness_lane_ordering() -> dict:
    """
    Examine ALL positive counterfactual & real-template SHA-256d witnesses across:
      - results/witnesses.csv (primary + replication)
      - review/clock_witnesses.csv
      - review/twin_witnesses.csv (newly completed!)
    Specifically check:
      1. In counterfactual UNSEARCHED control templates (+11s), are solution hits uniform across
         the 5 lanes {0,2,3,4,5} and uniform across inner-lane position u in [0, 1)?
      2. In counterfactual PARTIALLY DEPLETED (-11s / -12s) templates where >0 hits survived!
         WAIT A SECOND! Where do the SURVIVING (MISSED!) solutions at (e-1, t-11s) sit?!
         If Patoshi interrupted or missed only part of a template on those rare survival events
         (e.g. 11 hits in primary, 9 hits in twin, 11+12 hits in clock_check), DO THE MISSED
         SOLUTIONS AT -11s CLUSTER IN LOWER LANES (e.g. lane 0/2 scanned LAST!) OR AT ONE END
         OF INNER-LANE POSITION u in [0, 1)?!
    """
    primary_hits = []
    with (ROOT / "results" / "witnesses.csv").open() as f:
        for r in csv.DictReader(f):
            primary_hits.append(r)

    clock_hits = []
    with (ROOT / "review" / "clock_witnesses.csv").open() as f:
        for r in csv.DictReader(f):
            clock_hits.append(r)

    twin_hits = []
    with (ROOT / "review" / "twin_witnesses.csv").open() as f:
        for r in csv.DictReader(f):
            twin_hits.append(r)

    def summarize_inner_list(inners: list[int]) -> dict:
        if not inners:
            return {"n": 0}
        lanes = [k // W for k in inners]
        us = [(k % W) / W for k in inners]
        lc = Counter(lanes)
        return {
            "n": len(inners),
            "lane_counts": {str(k): lc[k] for k in sorted(lc)},
            "mean_lane": round(sum(lanes) / len(lanes), 3),
            "mean_inner_u": round(sum(us) / len(us), 4),
            "u_lt_0p5": sum(1 for u in us if u < 0.5),
            "u_ge_0p5": sum(1 for u in us if u >= 0.5),
        }

    # Inspect witnesses.csv columns first
    p_cols = list(primary_hits[0].keys()) if primary_hits else []
    c_cols = list(clock_hits[0].keys()) if clock_hits else []
    t_cols = list(twin_hits[0].keys()) if twin_hits else []

    p_groups: dict[str, list[int]] = {}
    for r in primary_hits:
        arm = f"{r.get('study','?')}_{r.get('arm', r.get('offset', '?'))}"
        n_be = int.from_bytes(bytes.fromhex(r["header"])[76:80], "big")
        if r.get("is_winner") in ("True", "1", "true"):
            arm += "_winner"
        p_groups.setdefault(arm, []).append(n_be)

    c_groups: dict[str, list[int]] = {}
    for r in clock_hits:
        arm = f"offset_{r['offset']}"
        c_groups.setdefault(arm, []).append(int(r["inner"]))

    t_groups: dict[str, list[int]] = {}
    for r in twin_hits:
        arm = f"offset_{r['offset']}"
        t_groups.setdefault(arm, []).append(int(r["inner"]))

    return {
        "schemas": {"witnesses": p_cols, "clock": c_cols, "twin": t_cols},
        "primary_and_replication": {k: summarize_inner_list(v) for k, v in sorted(p_groups.items())},
        "clock_study": {k: summarize_inner_list(v) for k, v in sorted(c_groups.items())},
        "twin_double_helix": {k: summarize_inner_list(v) for k, v in sorted(t_groups.items())},
    }


def main() -> None:
    blocks = load_blocks()
    res = {
        "worker_stepdown_cascade": probe_worker_cascade(blocks),
        "epoch_stratified_mempool": probe_epoch_stratified_mempool(blocks),
        "witness_lane_and_inner_position_forensics": probe_witness_lane_ordering(),
    }
    out = OUT_DIR / "stepdown_mempool_witnesses.json"
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
