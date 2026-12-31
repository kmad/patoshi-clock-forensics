#!/usr/bin/env python3
"""
Experiment E4:
1. Resolve the lane-retirement & active-lane count discrepancy in heights 21,309..26,918
   between patoshi (review/ledger.py, src/lanes.py) and Grogan's satoshi-bitcoin-ledger.
2. Stress-test and attempt to falsify the December 2009 reconstruction (HANDOFF.md Direction 3),
   including positively reconstructing the external stock-miner counter track (RUN_0704) across ALL
   27 lanes (slots 0..26) behind the four Dec 5-7, 2026 Polymarket false-alarm spends
   (#30,150, #30,169, #30,178, #30,250) and quantifying attribution uncertainty across 27,000..32,255.

Zero external dependencies (Python 3.9+ standard library only, exact combinatorics).
Strictly read-only on all existing files; writes outputs only to
extensions/lane_transitions_and_december/.
"""

import csv
import gzip
import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SBL = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"
W = 163_840_000


def uint32_byteswap(x: int) -> int:
    return int.from_bytes((x & 0xFFFFFFFF).to_bytes(4, "little"), "big")


def binom_upper_tail(k: int, n: int, p: float) -> float:
    """Exact P(Binomial(n, p) >= k)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return min(1.0, sum(math.comb(n, i) * (p**i) * ((1.0 - p) ** (n - i)) for i in range(k, n + 1)))


def binom_two_sided(k: int, n: int, p: float) -> float:
    """Exact two-sided binomial p-value (sum of masses <= P(X=k))."""
    if n == 0:
        return 1.0
    p_obs = math.comb(n, k) * (p**k) * ((1.0 - p) ** (n - k))
    tot = 0.0
    for i in range(n + 1):
        m = math.comb(n, i) * (p**i) * ((1.0 - p) ** (n - i))
        if m <= p_obs * (1.0 + 1e-12):
            tot += m
    return min(1.0, tot)


def write_csv(path: Path, rows: list):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def audit_lane_transitions(blocks, lopp_set, grogan_main, grogan_high):
    windows = [
        ("18016_21308_E2", 18016, 21308),
        ("21309_24228_E3a_part1", 21309, 24228),
        ("24229_25023_E3a_part2_7200s", 24229, 25023),
        ("25024_25735_E3b_3lanes_uncapped", 25024, 25735),
        ("25736_26918_E4_start_7200s", 25736, 26918),
        ("26919_32255_E4_5100s", 26919, 32255),
    ]
    ctrl_lanes = {1} | set(range(6, 25))  # 20 exact full-width lanes (lane 26 is partial!)

    rows = []
    for name, lo, hi in windows:
        for e_band, e_fn in [
            ("EN_1_255", lambda x: x <= 255),
            ("EN_256_plus", lambda x: x > 255),
            ("ALL_EN", lambda x: True),
        ]:
            sub_all = [blocks[h] for h in range(lo, hi + 1) if e_fn(blocks[h]["extranonce"])]
            sub_hi = [b for b in sub_all if b["hdr79"] >= 64]

            ctrl_all = sum(b["lane"] in ctrl_lanes for b in sub_all)
            ctrl_hi = sum(b["lane"] in ctrl_lanes for b in sub_hi)
            bg_all = ctrl_all / 20.0
            bg_hi = ctrl_hi / 20.0

            lane_stats = {}
            for k in range(6):
                c_all = sum(b["lane"] == k for b in sub_all)
                c_hi = sum(b["lane"] == k for b in sub_hi)
                p_hi = binom_upper_tail(c_hi, c_hi + ctrl_hi, 1.0 / 21.0) if (c_hi + ctrl_hi) > 0 else 1.0
                lane_stats[f"S{k}_all"] = c_all
                lane_stats[f"S{k}_hi79"] = c_hi
                lane_stats[f"S{k}_hi79_p"] = round(p_hi, 8)

            rows.append(
                dict(
                    window=name,
                    lo=lo,
                    hi=hi,
                    en_band=e_band,
                    n_blocks=len(sub_all),
                    n_hi79=len(sub_hi),
                    bg_per_lane_all=round(bg_all, 2),
                    bg_per_lane_hi79=round(bg_hi, 2),
                    **lane_stats,
                )
            )
    write_csv(OUT / "lane_transition_audit.csv", rows)

    D1 = 0xFFFF << 208
    hazard = -W * math.log1p(-(D1 + 1) / 2**256)
    cal_rows = []
    for label, src_heights in [
        ("Lopp", sorted(lopp_set)),
        ("Grogan_Main", sorted(grogan_main)),
        ("Grogan_HIGH", sorted(grogan_high)),
    ]:
        for wname, lo, hi, min_e, max_e in [
            ("21467..24228 (EN<=255)", 21467, 24228, 0, 255),
            ("21467..24228 (EN>255)", 21467, 24228, 256, 10**9),
            ("24231..25023 (EN<=255)", 24231, 25023, 0, 255),
            ("24231..25023 (EN>255)", 24231, 25023, 256, 10**9),
            ("24231..25023 (ALL)", 24231, 25023, 0, 10**9),
            ("25024..25735 (EN<=255)", 25024, 25735, 0, 255),
            ("25024..25735 (EN>255)", 25024, 25735, 256, 10**9),
            ("25024..25735 (ALL)", 25024, 25735, 0, 10**9),
            ("25736..26918 (ALL)", 25736, 26918, 0, 10**9),
            ("26919..32255 (ALL)", 26919, 32255, 0, 10**9),
        ]:
            steps = []
            in_win = 0
            U = 2700 if hi <= 24230 else (7200 if hi <= 26918 else 5100)
            for a, b in zip(src_heights[:-1], src_heights[1:]):
                if not (a >= lo and b <= hi):
                    continue
                st = blocks[b]["extranonce"] - blocks[a]["extranonce"]
                if not (1 <= st <= 1000):
                    continue
                if max_e == 255 and blocks[b]["extranonce"] > 255:
                    continue
                if min_e == 256 and blocks[a]["extranonce"] < 256:
                    continue
                steps.append(st)
                corr = (10 * (blocks[b]["time"] - blocks[a]["time"]) - 111 * st) / 10.0
                if 299.0 <= corr <= U + 1.0:
                    in_win += 1
            if not steps:
                continue
            obs_mean = statistics.mean(steps)
            eq_lanes = -math.log1p(-1.0 / obs_mean) / hazard
            cal_rows.append(
                dict(
                    source=label,
                    period=wname,
                    links=len(steps),
                    observed_mean_step=round(obs_mean, 3),
                    equivalent_active_lanes=round(eq_lanes, 3),
                    clock_in_window=in_win,
                    clock_fit_frac=round(in_win / len(steps), 4),
                )
            )
    write_csv(OUT / "era3_lane_calibration.csv", cal_rows)
    return dict(
        sub_epoch_hi79_summary=[r for r in rows if r["en_band"] != "ALL_EN"],
        calibration=cal_rows,
    )


def audit_december_and_external_track(blocks, lopp_set, grogan_main, grogan_edge, spent_2026):
    max_h = max(blocks)
    ctx = [0] * (max_h + 1)
    running = 0
    for i in range(max_h + 1):
        ctx[i] = running
        running += blocks[i]["ntx"]

    cases = [30150, 30169, 30178, 30250]
    case_h_minus_e = {c: c - blocks[c]["extranonce"] for c in cases}
    case_ctx_minus_e = {c: ctx[c] - blocks[c]["extranonce"] for c in cases}
    lo_inv = min(case_ctx_minus_e.values()) - 2
    hi_inv = max(case_ctx_minus_e.values()) + 2

    # Trace RUN_0704 across wider window 29,950..30,500 where ctx[h] - e[h] matches [lo_inv, hi_inv]
    # or h - e[h] in [30054, 30058] and extraNonce is strictly rising!
    track_rows = []
    for i in range(29950, 30501):
        b = blocks[i]
        hme = i - b["extranonce"]
        cme = ctx[i] - b["extranonce"]
        if (30054 <= hme <= 30058) or (lo_inv <= cme <= hi_inv):
            track_rows.append(
                dict(
                    height=i,
                    lane=b["lane"],
                    in_patoshi_5lanes=b["lane"] in (0, 2, 3, 4, 5),
                    in_patoshi_2lanes=b["lane"] in (0, 2),
                    extraNonce=b["extranonce"],
                    h_minus_e=hme,
                    ctx_minus_e=cme,
                    hdr79=b["hdr79"],
                    in_lopp_bensig=i in lopp_set,
                    in_grogan_main=i in grogan_main,
                    spent_2026=i in spent_2026,
                )
            )
    write_csv(OUT / "december_external_miner_track_RUN0704.csv", track_rows)

    n_track = len(track_rows)
    in_5lanes = sum(r["in_patoshi_5lanes"] for r in track_rows)
    in_2lanes = sum(r["in_patoshi_2lanes"] for r in track_rows)
    p5 = 5 * W / 2**32
    p2 = 2 * W / 2**32

    # Falsification / Stress-Test on 30,129..30,256 WITHOUT fixed endpoints 30143 / 30218
    nodes_wide = [i for i in range(30129, 30257) if blocks[i]["lane"] in (0, 2)]
    adj = {u: [] for u in nodes_wide}
    rev = {u: [] for u in nodes_wide}
    for idx_u, u in enumerate(nodes_wide):
        for v in nodes_wide[idx_u + 1 :]:
            de = blocks[v]["extranonce"] - blocks[u]["extranonce"]
            if de <= 0:
                continue
            r = (10 * (blocks[v]["time"] - blocks[u]["time"]) - 111 * de) / 10.0
            if 299.0 <= r <= 5101.0:
                adj[u].append(v)
                rev[v].append(u)

    # Count source-to-sink maximal paths via DP (and enumerate since graph is small!)
    maximal_paths = []

    def dfs(path):
        u = path[-1]
        if not adj[u]:
            maximal_paths.append(path)
            return
        for v in adj[u]:
            dfs(path + (v,))

    for s in [u for u in nodes_wide if not rev[u]]:
        dfs((s,))

    spanning_paths = [p for p in maximal_paths if p[0] <= 30143 and p[-1] >= 30218]
    # Also paths that DO NOT use 30143 or DO NOT use 30218!
    bypass_30143_paths = [p for p in spanning_paths if 30143 not in p]
    bypass_30218_paths = [p for p in spanning_paths if 30218 not in p]
    longest_wide = max(len(p) for p in maximal_paths)
    longest_wide_paths = [p for p in maximal_paths if len(p) == longest_wide]

    out_heights_dec = [i for i in range(30000, 30401) if blocks[i]["lane"] not in (0, 2, 3, 4, 5)]
    intervening_candidates = [
        30143, 30152, 30156, 30162, 30166, 30167, 30169, 30177, 30181, 30183, 30189, 30196, 30198, 30211, 30218
    ]
    cand_uncertainty = []
    for c in intervening_candidates:
        b = blocks[c]
        key_tx = ctx[c] - b["extranonce"]
        key_h = c - b["extranonce"]
        stock_wits = [
            oh
            for oh in out_heights_dec
            if abs(oh - c) <= 30
            and (
                abs((ctx[oh] - blocks[oh]["extranonce"]) - key_tx) <= 2
                or abs((oh - blocks[oh]["extranonce"]) - key_h) <= 2
            )
        ]
        in_span_cnt = sum(c in p for p in spanning_paths)
        in_longest_cnt = sum(c in p for p in longest_wide_paths)
        cand_uncertainty.append(
            dict(
                height=c,
                lane=b["lane"],
                extraNonce=b["extranonce"],
                hdr79=b["hdr79"],
                is_anchor_ge64=b["hdr79"] >= 64,
                in_lopp_bensig=c in lopp_set,
                in_grogan_main=c in grogan_main,
                spent_2026=c in spent_2026,
                in_spanning_paths=in_span_cnt,
                spanning_paths_total=len(spanning_paths),
                required_across_ALL_spanning_paths=(in_span_cnt == len(spanning_paths)),
                in_longest_wide_paths=in_longest_cnt,
                longest_wide_paths_total=len(longest_wide_paths),
                competing_outside_stock_witnesses=stock_wits,
                has_competing_stock_track=len(stock_wits) > 0,
            )
        )
    write_csv(OUT / "december_11_uncertainty_audit.csv", cand_uncertainty)

    path_checks = json.loads((ROOT / "review" / "path_checks.json").read_text())
    pat_blind_add = set(path_checks["main"]["blind"]["added"])
    pat_blind_omit = set(path_checks["main"]["blind"]["omitted"])
    pat_timed_add = set(path_checks["main"]["timed"]["added"])
    pat_timed_omit = set(path_checks["main"]["timed"]["omitted"])

    lopp_27_32 = {i for i in lopp_set if 27000 <= i <= 32255}
    grog_27_32 = {i for i in grogan_main if 27000 <= i <= 32255}
    pat_timed_27_32 = (lopp_27_32 | pat_timed_add) - pat_timed_omit
    pat_blind_27_32 = (lopp_27_32 | pat_blind_add) - pat_blind_omit

    return dict(
        external_miner_track_RUN0704=dict(
            window="29950..30500",
            disputed_4_h_minus_e=case_h_minus_e,
            disputed_4_ctx_minus_e=case_ctx_minus_e,
            total_track_blocks_all_27_lanes=n_track,
            outside_5lanes_count=n_track - in_5lanes,
            inside_5lanes_count=in_5lanes,
            expected_inside_5lanes_if_uniform=round(n_track * p5, 2),
            inside_2lanes_count=in_2lanes,
            expected_inside_2lanes_if_uniform=round(n_track * p2, 2),
            binomial_uniformity_5lanes_p=round(binom_two_sided(in_5lanes, n_track, p5), 4),
            max_hdr79_on_track=max(r["hdr79"] for r in track_rows),
            mean_hdr79_on_track=round(statistics.mean(r["hdr79"] for r in track_rows), 2),
            blocks_erroneously_in_lopp_bensig=[r["height"] for r in track_rows if r["in_lopp_bensig"]],
            blocks_in_grogan_main=[r["height"] for r in track_rows if r["in_grogan_main"]],
            blocks_spent_by_2026=[r["height"] for r in track_rows if r["spent_2026"]],
            blocks_unspent_by_2026_count=sum(not r["spent_2026"] for r in track_rows),
        ),
        december_falsification_stress_test=dict(
            wide_window="30129..30256",
            two_lane_nodes=len(nodes_wide),
            endpoint_free_maximal_timed_paths=len(maximal_paths),
            spanning_timed_paths=len(spanning_paths),
            spanning_paths_bypassing_30143=len(bypass_30143_paths),
            spanning_paths_bypassing_30218=len(bypass_30218_paths),
            longest_wide_path_len=longest_wide,
            longest_wide_path_count=len(longest_wide_paths),
            candidates=cand_uncertainty,
        ),
        frame_27000_32255_17yr_spend_check=dict(
            lopp_n=len(lopp_27_32),
            lopp_spent_2026=sorted(lopp_27_32 & spent_2026),
            grogan_main_n=len(grog_27_32),
            grogan_main_spent_2026=sorted(grog_27_32 & spent_2026),
            patoshi_timed_n=len(pat_timed_27_32),
            patoshi_timed_spent_2026=sorted(pat_timed_27_32 & spent_2026),
            patoshi_blind_n=len(pat_blind_27_32),
            patoshi_blind_spent_2026=sorted(pat_blind_27_32 & spent_2026),
            patoshi_timed_added_20=sorted(pat_timed_add),
            patoshi_timed_added_in_grogan_main=sorted(pat_timed_add & grog_27_32),
            patoshi_timed_added_spent_2026=sorted(pat_timed_add & spent_2026),
            patoshi_timed_omitted_36=sorted(pat_timed_omit),
            patoshi_timed_omitted_spent_2026=sorted(pat_timed_omit & spent_2026),
            only_grogan_not_patoshi_timed=sorted(grog_27_32 - pat_timed_27_32),
            only_grogan_not_patoshi_timed_spent_2026=sorted((grog_27_32 - pat_timed_27_32) & spent_2026),
            only_patoshi_timed_not_grogan=sorted(pat_timed_27_32 - grog_27_32),
            only_patoshi_timed_not_grogan_spent_2026=sorted((pat_timed_27_32 - grog_27_32) & spent_2026),
        ),
    )


def main():
    blocks = {}
    with (ROOT / "data" / "blocks_0_70000.csv").open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            h = int(r["height"])
            nonce = int(r["nonce"])
            inner = uint32_byteswap(nonce)
            blocks[h] = dict(
                height=h,
                time=int(r["time"]),
                nonce=nonce,
                inner=inner,
                lane=inner // W,
                hdr79=(nonce >> 24) & 0xFF,
                extranonce=int(r["extranonce"]),
                ntx=int(r["ntx"]),
            )
    lopp_txt = (ROOT / "data" / "lopp.php").read_text()
    lopp_set = set(
        map(int, re.search(r"\$patoshiBlocks = array\(([^)]+)\)", lopp_txt)[1].split(","))
    )
    with gzip.open(SBL / "satoshi_blocks_master.csv.gz", "rt", encoding="utf-8") as f:
        master = list(csv.DictReader(f))
    summary = json.loads((SBL / "satoshi_summary_exact.json").read_text())
    atlas = summary["evidence"]["atlas"]
    spent_2026 = {h for h in range(1, 55001) if atlas[h - 1] == "1"}
    grogan_high = {int(r["height"]) for r in master if r["label"] == "PATOSHI_HIGH"}
    grogan_main = grogan_high | {int(r["height"]) for r in master if r["label"] == "PATOSHI_MED"}
    grogan_edge = {int(r["height"]) for r in master if r["label"] == "BORDERLINE"}

    part_lanes = audit_lane_transitions(blocks, lopp_set, grogan_main, grogan_high)
    part_dec = audit_december_and_external_track(blocks, lopp_set, grogan_main, grogan_edge, spent_2026)

    report = dict(
        lane_transitions_21309_26918=part_lanes,
        december_falsification_and_external_track=part_dec,
    )
    (OUT / "lanes_and_december_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
