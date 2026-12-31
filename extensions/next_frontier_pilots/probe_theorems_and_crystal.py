#!/usr/bin/env python3
"""
Third live frontier pilot probe — testing the four exact zero-hashing theorems & novel forensics
surfaced by our Statistical Design Critic and Adversarial Red-Team:

  1. A1.1 Out-of-Sample Zero-Label Hardware-Predicate Transfer on Untouched Pre-Helix (1..1,399)
     & Genesis-Week Throttle Activation Pinpointing (exact block height in 1..100 where the
     300s post-win sleep timer turned on!).
  2. A2.1 Multi-Lane Scheduling Discriminator (M1 End-of-Sweep 11.1s Batch Poll vs M2/M3/M5
     Early-Exit Mid-Sweep Termination vs M4 Persistent Wrap-Around Cursor):
       - Lower-edge quantile Q_0.02 / Q_0.05 of next-link R_{b->c} vs winning inner-lane pos[b]
         (M2 predicts ±11.1 s slope across pos[b]; M1 predicts 0.0 s!).
       - Same-lane dE == 1 adjacent cursor autocorrelation P(pos[b] < pos[a]).
       - 1/D priority-staircase scaling: Lane_high / Lane_low ratio at D=1 vs D>6.
  3. A3.2 Preemptive Synthetic-nTime Drift Test (P1 Non-Preemptive Physical 11.1s Sweep vs
     P2 Preemptive Break + Synthetic nTime += 11.1s):
       - Sub-300 floor spill count in [288.9, 299.5) s on interleaved links (falsifies P0).
       - Regression of bidirectional external-peer clock offset delta_clock(b) on expected
         mid-scan peer interruptions M_i (P2 predicts +5.55 s/interruption; P1 predicts 0.0 s).
  4. B3 Host Clock Quartz Drift & v0.1 vTimeOffsets==200 Reboot Jump Test:
       - Within-run linear clock drift (seconds/day) of Patoshi headers relative to two-sided
         interpolated external peer clocks (lane >= 6), testing ntpd slew (<0.1 s/day) vs
         undisciplined quartz / weekly w32time sawtooth (0.5–4.0 s/day), plus step-jump variance
         at extraNonce counter resets vs interior links.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
W = 163_840_000
FIVE = {0, 2, 3, 4, 5}


def bswap32(x: int) -> int:
    return int.from_bytes(int(x).to_bytes(4, "little"), "big")


def load_blocks() -> list[dict]:
    rows = []
    with (ROOT / "data" / "blocks_0_70000.csv").open() as f:
        for r in csv.DictReader(f):
            n_le = int(r["nonce"])
            n_be = bswap32(n_le)
            lane = n_be // W
            rows.append(
                {
                    "h": int(r["height"]),
                    "t": int(r["time"]),
                    "n_le": n_le,
                    "n_be": n_be,
                    "lane": lane,
                    "pos": (n_be % W) / W,
                    "hdr79": n_le >> 24,  # big-endian lowest byte? Wait: n_le >> 24 is wire byte 79!
                    "en": int(r["extranonce"]),
                    "diff": float(r["difficulty"]),
                    "ntx": int(r["ntx"]),
                }
            )
    return rows


def test_a1_pre_helix_and_throttle_onset(blocks: list[dict]) -> dict:
    """
    100% label-free raw 2-byte hardware filter: lane in {0,2,3,4,5} and wire byte hdr79 >= 64.
    Test strictly adjacent pairs (h-1, h) in untouched 1..1,399 with frozen (11.1s, 300s, 1500s),
    and inspect blocks 1..120 to pinpoint exact throttle activation!
    """
    def is_raw_pat(b: dict) -> bool:
        return b["lane"] in FIVE and b["hdr79"] >= 64

    early_trace = []
    for h in range(2, 125):
        a, b = blocks[h - 1], blocks[h]
        if b["lane"] in FIVE and a["lane"] in FIVE and b["en"] > a["en"]:
            de = b["en"] - a["en"]
            dt = b["t"] - a["t"]
            r = dt - 11.1 * de
            early_trace.append(
                {
                    "h_prev": h - 1,
                    "h": h,
                    "dt": dt,
                    "de": de,
                    "R": round(r, 1),
                    "both_hdr79_ge_64": is_raw_pat(a) and is_raw_pat(b),
                }
            )

    # Untouched 100..1399 strictly adjacent label-free rising pairs (de in 1..100)
    lf_100_1399 = []
    for h in range(100, 1400):
        a, b = blocks[h - 1], blocks[h]
        if is_raw_pat(a) and is_raw_pat(b) and 1 <= (b["en"] - a["en"]) <= 100:
            r = (b["t"] - a["t"]) - 11.1 * (b["en"] - a["en"])
            lf_100_1399.append(r)

    in_win = sum(1 for r in lf_100_1399 if 299.0 <= r <= 1501.0)
    below_299 = sum(1 for r in lf_100_1399 if r < 299.0)
    above_1501 = sum(1 for r in lf_100_1399 if r > 1501.0)

    # Also check 1..99 adjacent pairs
    lf_1_99 = []
    for h in range(2, 100):
        a, b = blocks[h - 1], blocks[h]
        if a["lane"] in FIVE and b["lane"] in FIVE and 1 <= (b["en"] - a["en"]) <= 100:
            r = (b["t"] - a["t"]) - 11.1 * (b["en"] - a["en"])
            lf_1_99.append((h, round(r, 1), b["t"] - a["t"], b["en"] - a["en"]))

    return {
        "untouched_100_1399_label_free_adjacent_n": len(lf_100_1399),
        "in_299_1501_count": in_win,
        "in_299_1501_pct": round(100.0 * in_win / len(lf_100_1399), 2) if lf_100_1399 else 0,
        "below_299_count": below_299,
        "above_1501_count": above_1501,
        "blocks_1_99_adjacent_5lane_pairs": lf_1_99[:35],
    }


def test_a2_scheduling_models(blocks: list[dict]) -> dict:
    """
    Test M1 (Full-Sweep 11.1s Batch Master Poll) vs M2/M3/M5 (Early-Exit Mid-Sweep Termination)
    vs M4 (Persistent Wrap-Around Cursor):
      1. Next-interval lower-edge R_{b->c} vs pos[b] across Era 1 & Era 2 adjacent pairs:
         If sweep b exits early upon hitting pos[b], the elapsed time of b->c shifts by ±11.1*pos[b],
         tilting the sharp 300s lower floor Q_0.02(R_{b->c}) and Q_0.05(R_{b->c}) across deciles of pos[b]!
      2. Same-lane dE == 1 adjacent cursor wrap check: P(pos[b] < pos[a] | lane[a]==lane[b], dE==1).
      3. 1/D priority-staircase scaling: Lane 2 / Lane 0 win ratio in 2-lane eras at D=1 vs D>=6!
    """
    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    # Build adjacent consecutive triples or outgoing adjacent links b -> c in Era 1 & Era 2 (2000..24228)
    adj_links = []
    for r in intervals:
        b = int(r["start"])
        c = int(r["end"])
        de = int(r["step"])
        corr = float(r["corrected"])
        if 2000 <= b and c <= 24228 and int(r["blocks"]) == 1 and 1 <= de <= 60:
            if 295.0 <= corr <= 2705.0:
                adj_links.append(
                    {
                        "b": b,
                        "c": c,
                        "de": de,
                        "R_next": corr,
                        "pos_b": blocks[b]["pos"],
                        "pos_c": blocks[c]["pos"],
                        "lane_b": blocks[b]["lane"],
                        "lane_c": blocks[c]["lane"],
                    }
                )

    # Sort into 10 deciles of pos_b
    by_pos = sorted(adj_links, key=lambda x: x["pos_b"])
    n = len(by_pos)
    deciles = []
    xs, ys_q02, ys_q05, ys_min = [], [], [], []
    for d in range(10):
        lo = (d * n) // 10
        hi = ((d + 1) * n) // 10
        sub = by_pos[lo:hi]
        rs = sorted(x["R_next"] for x in sub)
        mp = sum(x["pos_b"] for x in sub) / len(sub)
        q01 = rs[max(0, int(0.01 * len(rs)))]
        q02 = rs[max(0, int(0.02 * len(rs)))]
        q05 = rs[max(0, int(0.05 * len(rs)))]
        rmin = rs[0]
        xs.append(mp)
        ys_q02.append(q02)
        ys_q05.append(q05)
        ys_min.append(rmin)
        deciles.append(
            {
                "decile": d + 1,
                "n": len(sub),
                "mean_pos_b": round(mp, 4),
                "min_R_next": round(rmin, 2),
                "q01_R_next": round(q01, 2),
                "q02_R_next": round(q02, 2),
                "q05_R_next": round(q05, 2),
            }
        )

    def ols_slope(xv: list[float], yv: list[float]) -> tuple[float, float]:
        mx = sum(xv) / len(xv)
        my = sum(yv) / len(yv)
        sxx = sum((x - mx) ** 2 for x in xv)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xv, yv))
        b1 = sxy / sxx
        sse = sum(((y - my) - b1 * (x - mx)) ** 2 for x, y in zip(xv, yv))
        se = math.sqrt((sse / (len(xv) - 2)) / sxx)
        return round(b1, 3), round(se, 3)

    slope_min, se_min = ols_slope(xs, ys_min)
    slope_q02, se_q02 = ols_slope(xs, ys_q02)
    slope_q05, se_q05 = ols_slope(xs, ys_q05)

    # Same check on R_curr (a -> b) vs pos_b (winning block's OWN interval a -> b!)
    # Wait: if b exits early on the final step of a -> b, then (t[b] - t[a]) - 11.1*de_b
    # IS DIRECTLY SHORTENED by (1 - pos_b)*11.1 (if downward 1->0) or pos_b*11.1 (if upward 0->1)!!
    by_pos_c = sorted(adj_links, key=lambda x: x["pos_c"])
    xc, yc_min, yc_q02, yc_q05 = [], [], [], []
    own_deciles = []
    for d in range(10):
        lo = (d * n) // 10
        hi = ((d + 1) * n) // 10
        sub = by_pos_c[lo:hi]
        rs = sorted(x["R_next"] for x in sub)
        mp = sum(x["pos_c"] for x in sub) / len(sub)
        xc.append(mp)
        yc_min.append(rs[0])
        yc_q02.append(rs[max(0, int(0.02 * len(rs)))])
        yc_q05.append(rs[max(0, int(0.05 * len(rs)))])
        own_deciles.append(
            {
                "decile": d + 1,
                "mean_pos_winner": round(mp, 4),
                "min_R_own": round(rs[0], 2),
                "q02_R_own": round(rs[max(0, int(0.02 * len(rs)))], 2),
                "q05_R_own": round(rs[max(0, int(0.05 * len(rs)))], 2),
            }
        )
    own_slope_min, own_se_min = ols_slope(xc, yc_min)
    own_slope_q02, own_se_q02 = ols_slope(xc, yc_q02)
    own_slope_q05, own_se_q05 = ols_slope(xc, yc_q05)

    # Same-lane dE == 1 cursor wrap test
    same_de1 = [
        x for x in adj_links if x["de"] == 1 and x["lane_b"] == x["lane_c"]
    ]
    frac_down = (
        sum(1 for x in same_de1 if x["pos_c"] < x["pos_b"]) / len(same_de1)
        if same_de1
        else None
    )

    # Label-free hdr79 >= 64 lane staircase across eras (5-lane D=1 vs 2-lane D=1 vs 2-lane D>=4)
    stair_5_d1 = {j: 0 for j in [0, 2, 3, 4, 5]}
    for h in range(2000, 18005):
        if blocks[h]["lane"] in stair_5_d1 and blocks[h]["hdr79"] >= 64:
            stair_5_d1[blocks[h]["lane"]] += 1

    stair_4_d1 = {j: 0 for j in [0, 2, 3, 4]}
    for h in range(18005, 21297):
        if blocks[h]["lane"] in stair_4_d1 and blocks[h]["hdr79"] >= 64:
            stair_4_d1[blocks[h]["lane"]] += 1

    stair_2_d1 = {0: 0, 2: 0}
    for h in range(26919, 32256):
        if blocks[h]["lane"] in stair_2_d1 and blocks[h]["hdr79"] >= 64:
            stair_2_d1[blocks[h]["lane"]] += 1

    stair_2_dhi = {0: 0, 2: 0}
    for h in range(42336, 54317):
        if blocks[h]["lane"] in stair_2_dhi and blocks[h]["hdr79"] >= 64:
            stair_2_dhi[blocks[h]["lane"]] += 1

    return {
        "n_adjacent_era1_2_links": n,
        "next_interval_floor_vs_prev_win_pos": {
            "slope_min_s": slope_min,
            "se_min_s": se_min,
            "slope_q02_s": slope_q02,
            "se_q02_s": se_q02,
            "slope_q05_s": slope_q05,
            "se_q05_s": se_q05,
            "deciles": deciles,
        },
        "own_interval_floor_vs_winner_pos": {
            "slope_min_s": own_slope_min,
            "se_min_s": own_se_min,
            "slope_q02_s": own_slope_q02,
            "se_q02_s": own_se_q02,
            "slope_q05_s": own_slope_q05,
            "se_q05_s": own_se_q05,
            "deciles": own_deciles,
        },
        "same_lane_dE1_cursor_wrap_test": {
            "n": len(same_de1),
            "frac_pos_next_lt_pos_prev": round(frac_down, 4) if frac_down is not None else None,
        },
        "label_free_hdr79_ge_64_lane_staircase_vs_difficulty": {
            "k5_D1_2000_18004": stair_5_d1,
            "k5_lane5_over_lane0": round(stair_5_d1[5] / stair_5_d1[0], 4),
            "k4_D1_18005_21296": stair_4_d1,
            "k4_lane4_over_lane0": round(stair_4_d1[4] / stair_4_d1[0], 4),
            "k2_D1_26919_32255": stair_2_d1,
            "k2_Dgt3p7_42336_54316": stair_2_dhi,
        },
    }


def test_a3_and_b3_clock_drift_and_preemption(blocks: list[dict]) -> dict:
    """
    Compute two-sided symmetric external-peer interpolated network clock at every Patoshi block h:
      t_net(h) = ((h_plus - h)*t(h_minus) + (h - h_minus)*t(h_plus)) / (h_plus - h_minus)
    where h_minus < h < h_plus are the nearest strictly-outside-lane blocks (lane >= 6 or lane == 1).
    Define delta_clock(h) = t(h) - t_net(h).
    Tests:
      1. A3.2 Preemptive Synthetic-nTime Drift (P2 vs P1):
         Across interleaved Patoshi links a -> b, let M_i = N_peer * (11.1 * dE) / max(1, dt)
         be the expected number of mid-scan peer arrivals during active sweeps.
         Under P2 (preemptive break + synthetic nTime += 11.1s), delta_clock(b) - delta_clock(a)
         shifts by +5.55 s per mid-scan interruption M_i! Under P1 (physical wall-clock), slope = 0.0 s!
      2. B3 Host Clock Quartz Drift & v0.1 vTimeOffsets==200 Reboot Jump Test:
         - Within continuous Patoshi runs spanning >= 1.5 days, estimate WLS linear drift (s/day)
           of delta_clock(h) vs elapsed days!
         - Compare |delta_clock(b) - delta_clock(a)| across extraNonce counter resets (e_b < e_a, e_b <= 25)
           vs matched-gap interior links!
    """
    ext_heights = [b["h"] for b in blocks if b["lane"] not in FIVE]
    # Precompute nearest left and right external block for every height 1..54316
    left_ext = [0] * len(blocks)
    right_ext = [0] * len(blocks)
    last = -1
    for h in range(len(blocks)):
        if blocks[h]["lane"] not in FIVE:
            last = h
        left_ext[h] = last
    nxt = -1
    for h in range(len(blocks) - 1, -1, -1):
        if blocks[h]["lane"] not in FIVE:
            nxt = h
        right_ext[h] = nxt

    def delta_clock(h: int) -> tuple[float | None, int]:
        hl, hr = left_ext[h], right_ext[h]
        if hl < 1 or hr < 1 or hr == hl or (hr - hl) > 25:
            return None, 999
        t_interp = ((hr - h) * blocks[hl]["t"] + (h - hl) * blocks[hr]["t"]) / (hr - hl)
        return blocks[h]["t"] - t_interp, hr - hl

    with (ROOT / "results" / "intervals.csv").open() as f:
        intervals = list(csv.DictReader(f))

    # A3.2: Sub-300 spill in [288.9, 299.5) and delta_clock shift vs M_i
    sub300_adj = 0
    sub300_int = 0
    expected_midscan_total = 0.0
    m_xs, dclock_ys = [], []
    for r in intervals:
        a, b = int(r["start"]), int(r["end"])
        if not (2000 <= b <= 49973):
            continue
        de = int(r["step"])
        if not (1 <= de <= 200):
            continue
        dt = int(r["seconds"])
        corr = float(r["corrected"])
        n_peers = int(r["blocks"]) - 1
        if 288.9 <= corr < 299.5:
            if n_peers == 0:
                sub300_adj += 1
            else:
                sub300_int += 1
        if dt > 0 and 299.0 <= corr <= 7201.0:
            duty = min(1.0, (11.1 * de) / max(300.0, float(dt)))
            m_i = n_peers * duty
            if n_peers > 0:
                expected_midscan_total += m_i
            dca, span_a = delta_clock(a)
            dcb, span_b = delta_clock(b)
            if dca is not None and dcb is not None and span_a <= 12 and span_b <= 12:
                m_xs.append(m_i)
                dclock_ys.append(dcb - dca)

    mx = sum(m_xs) / len(m_xs)
    my = sum(dclock_ys) / len(dclock_ys)
    sxx = sum((x - mx) ** 2 for x in m_xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(m_xs, dclock_ys))
    slope_m = sxy / sxx
    sse = sum(((y - my) - slope_m * (x - mx)) ** 2 for x, y in zip(m_xs, dclock_ys))
    se_m = math.sqrt((sse / (len(m_xs) - 2)) / sxx)

    # B3: Reconstruct continuous extraNonce runs across Patoshi blocks (2000..54316)
    pat_heights = sorted(
        {int(r["start"]) for r in intervals if int(r["start"]) >= 2000}
        | {int(r["end"]) for r in intervals if int(r["end"]) >= 2000}
    )
    runs: list[list[int]] = []
    cur = [pat_heights[0]]
    reset_jumps = []
    interior_jumps = []

    for a, b in zip(pat_heights, pat_heights[1:]):
        dca, sa = delta_clock(a)
        dcb, sb = delta_clock(b)
        if blocks[b]["en"] > blocks[a]["en"] and (blocks[b]["t"] - blocks[a]["t"]) <= 14400:
            cur.append(b)
            if (
                dca is not None
                and dcb is not None
                and sa <= 10
                and sb <= 10
                and (blocks[b]["t"] - blocks[a]["t"]) >= 3000
            ):
                interior_jumps.append(abs(dcb - dca))
        else:
            runs.append(cur)
            cur = [b]
            if blocks[b]["en"] <= 25 and dca is not None and dcb is not None and sa <= 10 and sb <= 10:
                reset_jumps.append(abs(dcb - dca))
    if cur:
        runs.append(cur)

    # Within-run linear drift (seconds/day) on runs lasting >= 1.5 days with >= 10 peer-bracketed points
    run_drifts = []
    num_wls = den_wls = 0.0
    for r_hs in runs:
        pts = []
        t0 = blocks[r_hs[0]]["t"]
        for h in r_hs:
            dc, sp = delta_clock(h)
            if dc is not None and sp <= 10:
                pts.append(((blocks[h]["t"] - t0) / 86400.0, dc))
        if len(pts) >= 10 and (pts[-1][0] - pts[0][0]) >= 1.5:
            mt = sum(p[0] for p in pts) / len(pts)
            md = sum(p[1] for p in pts) / len(pts)
            st2 = sum((p[0] - mt) ** 2 for p in pts)
            std = sum((p[0] - mt) * (p[1] - md) for p in pts)
            if st2 > 0.5:
                sl = std / st2
                num_wls += std
                den_wls += st2
                run_drifts.append(
                    {
                        "h_start": r_hs[0],
                        "h_end": r_hs[-1],
                        "span_days": round(pts[-1][0] - pts[0][0], 2),
                        "n_pts": len(pts),
                        "drift_s_per_day": round(sl, 2),
                        "mean_offset_vs_peers_s": round(md, 1),
                    }
                )

    pooled_drift = num_wls / den_wls if den_wls > 0 else None

    return {
        "A3_2_preemptive_synthetic_clock_test": {
            "sub_300_spill_288p9_to_299p5_adjacent": sub300_adj,
            "sub_300_spill_288p9_to_299p5_interleaved": sub300_int,
            "total_expected_midscan_peer_arrivals_Era1_4": round(expected_midscan_total, 1),
            "expected_P0_preemptive_wallclock_spill_count_approx": round(
                expected_midscan_total * (5.55 / 2000.0), 1
            ),
            "n_peer_bracketed_links": len(m_xs),
            "delta_clock_slope_per_midscan_peer_s": round(slope_m, 3),
            "delta_clock_slope_se_s": round(se_m, 3),
            "P2_synthetic_prediction_s": 5.55,
            "P1_physical_batch_prediction_s": 0.0,
        },
        "B3_quartz_drift_and_vTimeOffsets_reboot_test": {
            "n_multi_day_runs_analyzed": len(run_drifts),
            "pooled_within_run_drift_s_per_day": round(pooled_drift, 3)
            if pooled_drift is not None
            else None,
            "reset_abs_clock_shift_n": len(reset_jumps),
            "reset_abs_clock_shift_median_s": round(
                sorted(reset_jumps)[len(reset_jumps) // 2], 1
            )
            if reset_jumps
            else None,
            "interior_gt3000s_abs_clock_shift_n": len(interior_jumps),
            "interior_gt3000s_abs_clock_shift_median_s": round(
                sorted(interior_jumps)[len(interior_jumps) // 2], 1
            )
            if interior_jumps
            else None,
            "longest_runs_sample": sorted(
                run_drifts, key=lambda x: -x["span_days"]
            )[:12],
        },
    }


def main() -> None:
    blocks = load_blocks()
    res = {
        "A1_1_untouched_pre_helix_and_genesis_throttle": test_a1_pre_helix_and_throttle_onset(
            blocks
        ),
        "A2_1_multi_lane_scheduling_discriminator": test_a2_scheduling_models(blocks),
        "A3_2_and_B3_preemption_and_quartz_drift": test_a3_and_b3_clock_drift_and_preemption(
            blocks
        ),
    }
    out = OUT_DIR / "theorems_and_crystal_results.json"
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
