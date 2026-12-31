#!/usr/bin/env python3
"""
Spend-blind 11.1-second clock & two-track reconciliation of Conor Grogan's
22,368-block Satoshi ledger (heights 1..54,316).

Rules (defined strictly from header/coinbase fields, zero spend data used in selection):
1. Double Helix (heights 1400..1916): replace single-track monotonicity rejection
   with the two-track 11.1s clock DP (src/helix.py: [299, 1501] s window).
2. Single-track post-2000 runs (heights 2000..49973): within each Grogan run, find the
   maximum-weight subset of Grogan main-set blocks (anchoring hdr79>=64 with weight 100.0
   and non-anchors with weight 1.0 + p_patoshi, so genuine anchors are never dropped for
   a low-byte interior collision) that contains ZERO floor/monotonicity violations
   (every consecutive retained pair i -> j has dE = e[j]-e[i] >= 1 and
   R = (t[j]-t[i]) - 11.1*dE >= 295.0 s).
   Also separately audit run-edge blocks (first/last block of a run) that have hdr79 < 64
   and fail the era ceiling R <= U(h) + 5.0 s to their single in-run neighbor.
3. Spring 2010 (heights 49974..54316): compare Grogan's 350 main-set blocks against
   Patoshi's 368 timing-assisted longest-anchor-path blocks (review/late_368.csv).

Only AFTER selection is frozen do we join the December 19, 2026 55,000-block spend
census (evidence.atlas) and spent_rewards_audit.csv to evaluate spend enrichment and
reconciled unspent BTC totals.
"""

import csv
import gzip
import json
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SBL = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"
W = 163_840_000
SAT = 100_000_000


def era_ceiling(h: int) -> int:
    if h <= 16563:
        return 1500
    if h <= 24230:
        return 2700
    if h <= 26918:
        return 7200
    return 5100


def uint32_byteswap(x: int) -> int:
    return int.from_bytes((x & 0xFFFFFFFF).to_bytes(4, "little"), "big")


def fisher_exact_greater(a: int, b: int, c: int, d: int) -> float:
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    denom = math.comb(n, c1)
    num = sum(math.comb(r1, x) * math.comb(r2, c1 - x) for x in range(max(a, lo), hi + 1))
    return num / denom


def sanitize_run_floor_and_mono(run_heights: list, blocks: dict, scores: dict) -> tuple:
    """
    Exact weighted longest-valid-subsequence DP within a single run:
    Valid edge u -> v requires:
      dE = e[v] - e[u] >= 1
      R  = (t[v] - t[u]) - 11.1 * dE >= 295.0
    Node weights (spend-blind!):
      - Anchor (hdr79 >= 64): 100.0 + hdr79 / 10000.0
      - Non-anchor (hdr79 < 64): 1.0 + scores.get(h, 0.5) + hdr79 / 10000.0
    Returns (kept_heights, dropped_heights).
    """
    m = len(run_heights)
    if m <= 1:
        return list(run_heights), []

    weights = []
    for h in run_heights:
        b79 = blocks[h]["hdr79"]
        if b79 >= 64:
            weights.append(100.0 + b79 / 10000.0)
        else:
            weights.append(1.0 + scores.get(h, 0.5) + b79 / 10000.0)

    dp = [0.0] * m
    parent = [-1] * m
    for j in range(m):
        vj = run_heights[j]
        best_w = weights[j]
        best_p = -1
        for i in range(j):
            vi = run_heights[i]
            de = blocks[vj]["extranonce"] - blocks[vi]["extranonce"]
            if de <= 0:
                continue
            r = (10 * (blocks[vj]["time"] - blocks[vi]["time"]) - 111 * de) / 10.0
            if r < 295.0:
                continue
            cand = dp[i] + weights[j]
            if cand > best_w:
                best_w = cand
                best_p = i
        dp[j] = best_w
        parent[j] = best_p

    end_idx = max(range(m), key=lambda k: dp[k])
    kept = []
    cur = end_idx
    while cur != -1:
        kept.append(run_heights[cur])
        cur = parent[cur]
    kept.reverse()
    kept_set = set(kept)
    dropped = [h for h in run_heights if h not in kept_set]
    return kept, dropped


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
    lopp = set(
        map(int, re.search(r"\$patoshiBlocks = array\(([^)]+)\)", lopp_txt)[1].split(","))
    )

    with gzip.open(SBL / "satoshi_blocks_master.csv.gz", "rt", encoding="utf-8") as f:
        master = list(csv.DictReader(f))

    summary = json.loads((SBL / "satoshi_summary_exact.json").read_text())
    atlas = summary["evidence"]["atlas"]
    spent_2026 = {h for h in range(1, 55001) if atlas[h - 1] == "1"}
    fees_sat = {int(k): int(v) for k, v in summary["results"]["fees_sat"].items()}

    with (SBL / "spent_rewards_audit.csv").open("r", encoding="utf-8") as f:
        spends_by_h = {int(r["height"]): r for r in csv.DictReader(f)}

    # Approximate score map from bensig_reconciliation_diff + label
    scores = {}
    with (SBL / "bensig_reconciliation_diff.csv").open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            scores[int(r["height"])] = float(r["score"])

    grogan_main = set()
    by_run = defaultdict(list)
    label_map = {}
    for r in master:
        h = int(r["height"])
        lbl = r["label"]
        label_map[h] = lbl
        if lbl in ("PATOSHI_HIGH", "PATOSHI_MED"):
            grogan_main.add(h)
            by_run[int(r["run_id"])].append(h)
            if h not in scores:
                scores[h] = 0.95 if lbl == "PATOSHI_HIGH" else 0.75

    # Step 1: Sanitize all post-2000 pre-50000 Grogan runs (heights 2000..49973) for floor/monotonicity
    all_dropped_floor_mono = []
    edge_ceiling_outliers = []
    singleton_lowbyte_runs = []

    for rid in sorted(by_run):
        r_hs = sorted(by_run[rid])
        if r_hs[-1] < 2000 or r_hs[0] > 49973:
            continue
        r_post2k = [h for h in r_hs if 2000 <= h <= 49973]
        if len(r_post2k) < 2:
            if len(r_post2k) == 1 and blocks[r_post2k[0]]["hdr79"] < 64:
                singleton_lowbyte_runs.append(r_post2k[0])
            continue
        kept, dropped = sanitize_run_floor_and_mono(r_post2k, blocks, scores)
        all_dropped_floor_mono.extend(dropped)

        # Also check non-anchor run-edge blocks on the sanitized run that violate the era ceiling R > U + 5
        if len(kept) >= 2:
            # Leading edge non-anchor
            h0, h1 = kept[0], kept[1]
            if blocks[h0]["hdr79"] < 64:
                de = blocks[h1]["extranonce"] - blocks[h0]["extranonce"]
                r0 = (10 * (blocks[h1]["time"] - blocks[h0]["time"]) - 111 * de) / 10.0
                if r0 > era_ceiling(h1) + 5.0:
                    edge_ceiling_outliers.append((h0, "lead_ceiling", round(r0, 1)))
            # Trailing edge non-anchor
            hm2, hm1 = kept[-2], kept[-1]
            if blocks[hm1]["hdr79"] < 64:
                de = blocks[hm1]["extranonce"] - blocks[hm2]["extranonce"]
                r1 = (10 * (blocks[hm1]["time"] - blocks[hm2]["time"]) - 111 * de) / 10.0
                if r1 > era_ceiling(hm1) + 5.0:
                    edge_ceiling_outliers.append((hm1, "trail_ceiling", round(r1, 1)))

    # Inspect every single block in all_dropped_floor_mono!
    dropped_details = []
    for h in sorted(all_dropped_floor_mono):
        sp = spends_by_h.get(h)
        dropped_details.append(
            dict(
                height=h,
                grogan_label=label_map[h],
                lane=blocks[h]["lane"],
                extraNonce=blocks[h]["extranonce"],
                hdr79=blocks[h]["hdr79"],
                spent_2026=h in spent_2026,
                spend_grade=sp["grade"] if sp else "unspent",
                co_outside_five_slots=int(sp["co_outside_five_slots"]) if sp else 0,
            )
        )

    # Step 2: Double Helix restoration (heights 1400..1916)
    with (ROOT / "results" / "helix_links.csv").open("r", encoding="utf-8") as f:
        helix_links = list(csv.DictReader(f))
    helix_valid = {
        int(r["from"]) for r in helix_links if r["in_window"] == "True"
    } | {int(r["to"]) for r in helix_links if r["in_window"] == "True"}
    lopp_helix = {h for h in lopp if 1400 <= h <= 1916}
    helix_restored_all46 = sorted(lopp_helix - grogan_main)
    helix_restored_strict45 = sorted((lopp_helix & helix_valid) - grogan_main)

    # Step 3: Spring 2010 reconciliation (heights 49974..54316)
    with (ROOT / "review" / "late_368.csv").open("r", encoding="utf-8") as f:
        pat_spring_368 = {int(r["height"]) for r in csv.DictReader(f)}
    grog_spring_350 = {h for h in grogan_main if h > 49973}
    spring_added_20 = sorted(pat_spring_368 - grog_spring_350)
    spring_removed_2 = sorted(grog_spring_350 - pat_spring_368)

    # Build Reconciled Main Set:
    # Start from Grogan's 22,368 main set:
    #   + 45 (or 46) Double Helix two-track blocks erroneously dropped by single-track rule
    #   + 20 Spring 2010 timing-assisted blocks (0/20 spent in 17 years)
    #   - 2 Spring 2010 blocks failing Patoshi anchor-path/timing (#51,323 unspent, #53,003 spent Grade C)
    #   - len(all_dropped_floor_mono) spend-blind 11.1s floor/monotonicity violations in 2000..49973
    reconciled_strict = (
        (grogan_main | set(helix_restored_strict45) | pat_spring_368)
        - spring_removed_set(spring_removed_2)
        - set(all_dropped_floor_mono)
    )

    def balance_summary(hset: set) -> dict:
        sp = hset & spent_2026
        unsp = hset - spent_2026
        fee_total = sum(fees_sat.get(h, 0) for h in unsp)
        sats = len(unsp) * 50 * SAT + fee_total
        grade_counts = defaultdict(int)
        for h in sp:
            g = spends_by_h[h]["grade"] if h in spends_by_h else "other"
            grade_counts[g] += 1
        return dict(
            mined_blocks=len(hset),
            spent_blocks_2026=len(sp),
            spent_by_grade=dict(sorted(grade_counts.items())),
            unspent_blocks_2026=len(unsp),
            unspent_fees_sat=fee_total,
            unspent_btc=f"{sats // SAT}.{sats % SAT:08d}",
        )

    post2k_total = sum(2000 <= h <= 49973 for h in grogan_main)
    post2k_spent = sum((2000 <= h <= 49973) and (h in spent_2026) for h in grogan_main)
    d_n = len(dropped_details)
    d_sp = sum(r["spent_2026"] for r in dropped_details)
    d_grade_c = sum(r["spend_grade"] == "C" for r in dropped_details)
    kept_n = post2k_total - d_n
    kept_sp = post2k_spent - d_sp

    out_report = dict(
        spend_blind_floor_mono_sanitizer_2000_49973=dict(
            post2000_pre50000_grogan_main_n=post2k_total,
            flagged_dropped_n=d_n,
            flagged_spent_2026_n=d_sp,
            flagged_grade_C_external_n=d_grade_c,
            flagged_precision_spent_pct=round(100.0 * d_sp / d_n, 2) if d_n else 0.0,
            retained_n=kept_n,
            retained_spent_2026_n=kept_sp,
            fisher_exact_enrichment_p=fisher_exact_greater(
                d_sp, d_n - d_sp, kept_sp, kept_n - kept_sp
            ),
            flagged_blocks=dropped_details,
            edge_ceiling_nonanchor_outliers=[
                dict(
                    height=h,
                    edge_type=etype,
                    residual_s=res,
                    spent_2026=h in spent_2026,
                    spend_grade=spends_by_h[h]["grade"] if h in spends_by_h else "unspent",
                )
                for h, etype, res in edge_ceiling_outliers
            ],
            singleton_lowbyte_runs=singleton_lowbyte_runs,
        ),
        reconciliation_deltas_from_grogan_22368=dict(
            double_helix_restored_strict_45=helix_restored_strict45,
            double_helix_restored_46th_window_miss=[
                h for h in helix_restored_all46 if h not in set(helix_restored_strict45)
            ],
            spring_2010_added_20=spring_added_20,
            spring_2010_removed_2=spring_removed_2,
            floor_mono_removed_heights=[r["height"] for r in dropped_details],
            december_RUN0704_crossing_ambiguity_in_main=[30243, 30247, 30256],
        ),
        ledger_comparison_2026_census=dict(
            bensig_lopp_21953=balance_summary(lopp),
            grogan_main_22368=balance_summary(grogan_main),
            clock_and_2track_reconciled=balance_summary(reconciled_strict),
            clock_and_2track_reconciled_plus_1795=balance_summary(
                reconciled_strict | set(helix_restored_all46)
            ),
        ),
    )
    (OUT / "reconciled_ledger_synthesis.json").write_text(json.dumps(out_report, indent=2) + "\n")
    print(json.dumps(out_report, indent=2))


def spring_removed_set(xs):
    return set(xs)


if __name__ == "__main__":
    main()
