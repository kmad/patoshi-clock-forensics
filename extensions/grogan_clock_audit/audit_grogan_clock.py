#!/usr/bin/env python3
"""
Experiment E1: Spend-blind 11.1-second clock & two-track forensic audit of
Conor Grogan's satoshi-bitcoin-ledger (22,368 main blocks, 58 audited spends,
52 unanimous unspent exclusions, and 350 vs 368 Spring 2010 candidates).

Zero external dependencies (Python 3.9+ standard library only, exact combinatorics).
Strictly read-only on all existing files; writes outputs only to
extensions/grogan_clock_audit/.
"""

import bisect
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
    """Exact one-sided Fisher test P(X >= a) for 2x2 table [[a, b], [c, d]]."""
    r1 = a + b
    r2 = c + d
    c1 = a + c
    n = r1 + r2
    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    denom = math.comb(n, c1)
    num = sum(math.comb(r1, x) * math.comb(r2, c1 - x) for x in range(max(a, lo), hi + 1))
    return num / denom


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Exact two-sided Fisher test (sum of probabilities <= P(observed))."""
    r1 = a + b
    r2 = c + d
    c1 = a + c
    n = r1 + r2
    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    denom = math.comb(n, c1)
    p_obs = math.comb(r1, a) * math.comb(r2, c1 - a)
    num = sum(
        p
        for x in range(lo, hi + 1)
        if (p := math.comb(r1, x) * math.comb(r2, c1 - x)) <= p_obs
    )
    return min(1.0, num / denom)


def mann_whitney_u_greater(xs, ys) -> dict:
    """Mann-Whitney U test (xs > ys) with tie correction and normal approximation."""
    n1, n2 = len(xs), len(ys)
    combined = sorted([(v, 0) for v in xs] + [(v, 1) for v in ys], key=lambda z: z[0])
    ranks = [0.0] * len(combined)
    tie_term = 0.0
    i = 0
    while i < len(combined):
        j = i + 1
        while j < len(combined) and combined[j][0] == combined[i][0]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            ranks[k] = avg_rank
        t_cnt = j - i
        if t_cnt > 1:
            tie_term += t_cnt**3 - t_cnt
        i = j
    r1 = sum(ranks[k] for k in range(len(combined)) if combined[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    N = n1 + n2
    var = (n1 * n2 / 12.0) * ((N + 1) - tie_term / (N * (N - 1)))
    sd = math.sqrt(max(1e-12, var))
    z = (u1 - mu - 0.5) / sd
    p_one_sided = 0.5 * math.erfc(z / math.sqrt(2.0))
    return dict(u=u1, z=z, p_greater=p_one_sided, p_two_sided=min(1.0, 2.0 * min(p_one_sided, 1.0 - p_one_sided)))


def ks_uniform_statistic(us) -> float:
    """Exact Kolmogorov-Smirnov D statistic against Uniform(0, 1)."""
    xs = sorted(us)
    n = len(xs)
    return max(max(abs(x - i / n), abs(x - (i + 1) / n)) for i, x in enumerate(xs))


def write_csv(path: Path, rows: list):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def read_csv_rows(path: Path):
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_all():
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
    gpoet = read_csv_rows(ROOT / "data" / "gpoet.csv")

    with gzip.open(SBL / "satoshi_blocks_master.csv.gz", "rt", encoding="utf-8") as f:
        master = list(csv.DictReader(f))

    summary = json.loads((SBL / "satoshi_summary_exact.json").read_text())
    atlas = summary["evidence"]["atlas"]
    assert len(atlas) == 55000

    diff = read_csv_rows(SBL / "bensig_reconciliation_diff.csv")
    excl52 = read_csv_rows(SBL / "disputed_exclusions_52.csv")
    spends58 = read_csv_rows(SBL / "spent_rewards_audit.csv")
    late368 = read_csv_rows(ROOT / "review" / "late_368.csv")
    late_cand = read_csv_rows(ROOT / "results" / "late_candidates.csv")
    helix_links = read_csv_rows(ROOT / "results" / "helix_links.csv")
    helix_blind = read_csv_rows(ROOT / "review" / "helix_time_blind.csv")
    twin_plan = read_csv_rows(ROOT / "review" / "twin_plan.csv")

    return dict(
        blocks=blocks,
        lopp=lopp,
        gpoet=gpoet,
        master=master,
        summary=summary,
        atlas=atlas,
        diff=diff,
        excl52=excl52,
        spends58=spends58,
        late368=late368,
        late_cand=late_cand,
        helix_links=helix_links,
        helix_blind=helix_blind,
        twin_plan=twin_plan,
    )


def audit_set_identities_and_spring(data):
    blocks = data["blocks"]
    lopp = data["lopp"]
    master = data["master"]
    diff = data["diff"]
    atlas = data["atlas"]
    gpoet = data["gpoet"]

    grogan_high = {int(r["height"]) for r in master if r["label"] == "PATOSHI_HIGH"}
    grogan_med = {int(r["height"]) for r in master if r["label"] == "PATOSHI_MED"}
    grogan_edge = {int(r["height"]) for r in master if r["label"] == "BORDERLINE"}
    grogan_main = grogan_high | grogan_med

    plus = {int(r["height"]) for r in diff if r["comparison"] == "only_in_ours"}
    minus = {int(r["height"]) for r in diff if r["comparison"] == "only_in_bensig"}
    bensig = (grogan_main - plus) | minus
    spent_2026 = {h for h in range(1, 55001) if atlas[h - 1] == "1"}

    gp_attr = {int(r["height"]) for r in gpoet if r["attributed"].lower() == "true"}
    gp_high = {int(r["height"]) for r in gpoet if r["confidence"] == "high"}
    gp_med = {int(r["height"]) for r in gpoet if r["confidence"] == "medium"}
    gp_bord = {int(r["height"]) for r in gpoet if r["confidence"] == "borderline"}

    pat_timed = {int(r["height"]) for r in data["late368"]}
    pat_blind = {
        int(r["height"])
        for r in data["late_cand"]
        if int(r["height"]) >= 50000 and r["blind"] == "True"
    }
    grog_spring_main = {h for h in grogan_main if h > 49973}
    grog_spring_edge = {h for h in grogan_edge if h > 49973}

    spring_sym_diff = (pat_timed ^ grog_spring_main) | (pat_blind ^ pat_timed) | grog_spring_edge
    spring_rows = []
    for h in sorted(spring_sym_diff):
        b = blocks[h]
        spring_rows.append(
            dict(
                height=h,
                lane=b["lane"],
                extraNonce=b["extranonce"],
                hdr79=b["hdr79"],
                spent_by_2026_12_19=h in spent_2026,
                in_patoshi_timed_368=h in pat_timed,
                in_patoshi_blind_371=h in pat_blind,
                in_grogan_main_350=h in grog_spring_main,
                in_grogan_borderline=h in grog_spring_edge,
            )
        )
    write_csv(OUT / "spring_2010_reconciliation.csv", spring_rows)

    in_lanes_50k = {h for h in range(50000, 54317) if blocks[h]["lane"] in (0, 2)}
    other_in_lanes_pat = in_lanes_50k - pat_timed
    other_in_lanes_grog = in_lanes_50k - grog_spring_main

    return dict(
        lopp_vs_bensig=dict(
            lopp_total=len(lopp),
            bensig_total=len(bensig),
            exact_match=bool(lopp == bensig),
            only_lopp=sorted(lopp - bensig),
            only_bensig=sorted(bensig - lopp),
            lopp_spent_2026_count=len(lopp & spent_2026),
            grogan_main_spent_2026_count=len(grogan_main & spent_2026),
        ),
        gpoet_vs_grogan=dict(
            gpoet_total_rows=len(gpoet),
            gpoet_attributed=len(gp_attr),
            gpoet_high=len(gp_high),
            gpoet_med=len(gp_med),
            gpoet_borderline=len(gp_bord),
            grogan_main=len(grogan_main),
            intersection_attr_main=len(gp_attr & grogan_main),
            only_gpoet_attr=len(gp_attr - grogan_main),
            only_grogan_main=len(grogan_main - gp_attr),
            gpoet_attr_spent_2026_count=len({h for h in gp_attr if h <= 55000} & spent_2026),
        ),
        spring_2010_17yr_census=dict(
            patoshi_timed_n=len(pat_timed),
            patoshi_timed_spent_2026=sorted(pat_timed & spent_2026),
            patoshi_timed_spent_count=len(pat_timed & spent_2026),
            patoshi_blind_n=len(pat_blind),
            patoshi_blind_spent_2026=sorted(pat_blind & spent_2026),
            patoshi_blind_spent_count=len(pat_blind & spent_2026),
            grogan_main_n=len(grog_spring_main),
            grogan_main_spent_2026=sorted(grog_spring_main & spent_2026),
            grogan_main_spent_count=len(grog_spring_main & spent_2026),
            grogan_borderline_n=len(grog_spring_edge),
            grogan_borderline_spent_2026=sorted(grog_spring_edge & spent_2026),
            intersection_pat368_grog350=len(pat_timed & grog_spring_main),
            only_in_patoshi_368=sorted(pat_timed - grog_spring_main),
            only_in_patoshi_368_count=len(pat_timed - grog_spring_main),
            only_in_patoshi_368_spent_2026=sorted((pat_timed - grog_spring_main) & spent_2026),
            only_in_grogan_350=sorted(grog_spring_main - pat_timed),
            only_in_grogan_350_count=len(grog_spring_main - pat_timed),
            only_in_grogan_350_spent_2026=sorted((grog_spring_main - pat_timed) & spent_2026),
            other_same_lane_50000_54316_pat_n=len(other_in_lanes_pat),
            other_same_lane_50000_54316_pat_spent_2026=len(other_in_lanes_pat & spent_2026),
            other_same_lane_50000_54316_pat_spent_pct=round(
                100.0 * len(other_in_lanes_pat & spent_2026) / len(other_in_lanes_pat), 2
            ),
            other_same_lane_50000_54316_grog_n=len(other_in_lanes_grog),
            other_same_lane_50000_54316_grog_spent_2026=len(other_in_lanes_grog & spent_2026),
        ),
    )


def audit_double_helix_exclusions(data):
    blocks = data["blocks"]
    lopp = data["lopp"]
    master = data["master"]
    excl52 = data["excl52"]
    helix_links = data["helix_links"]
    helix_blind = data["helix_blind"]
    twin_plan = data["twin_plan"]

    label_by_h = {int(r["height"]): r["label"] for r in master}
    grogan_main = {h for h, lbl in label_by_h.items() if lbl in ("PATOSHI_HIGH", "PATOSHI_MED")}
    grogan_edge = {h for h, lbl in label_by_h.items() if lbl == "BORDERLINE"}

    lopp_helix = sorted(h for h in lopp if 1400 <= h <= 1916)
    grog_helix_main = sorted(h for h in grogan_main if 1400 <= h <= 1916)
    grog_helix_edge = sorted(h for h in grogan_edge if 1400 <= h <= 1916)
    dropped_by_grogan = sorted(set(lopp_helix) - set(grog_helix_main))
    excl40 = sorted(int(r["height"]) for r in excl52 if 1400 <= int(r["height"]) <= 1916)

    dp_nodes = set()
    in_forced_link = set()
    bad_dp_nodes = set()
    inc_res = {h: [] for h in lopp_helix}
    for r in helix_links:
        u, v = int(r["from"]), int(r["to"])
        dp_nodes.update((u, v))
        if r["forced"] == "True":
            in_forced_link.update((u, v))
        if r["in_window"] == "False":
            bad_dp_nodes.update((u, v))
        if v in inc_res:
            inc_res[v].append(float(r["residual_s"]))

    blind_nodes = {int(r["start"]) for r in helix_blind} | {int(r["end"]) for r in helix_blind}
    twin_ends = {int(r["height"]) for r in twin_plan}
    twin_starts = {int(r["start"]) for r in twin_plan}

    # Check completed twin replay records so far (read-only!)
    helix_replay_path = ROOT / "review" / "helix_replay.jsonl"
    done_twin = {}
    if helix_replay_path.exists():
        for line in helix_replay_path.read_text().splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            done_twin[(obj["height"], obj["offset"])] = len(obj["hits"])

    ext_b79 = [
        blocks[h]["hdr79"]
        for h in range(1, 2533)
        if blocks[h]["lane"] not in (0, 2, 3, 4, 5) and blocks[h]["hdr79"] < 64
    ]
    flank_pat_b79 = [
        blocks[h]["hdr79"]
        for h in grogan_main
        if ((800 <= h <= 1386) or (1922 <= h <= 2532)) and blocks[h]["hdr79"] < 64
    ]
    dropped_b79 = [blocks[h]["hdr79"] for h in dropped_by_grogan]
    excl40_b79 = [blocks[h]["hdr79"] for h in excl40]

    def quartiles(vals):
        q = [0, 0, 0, 0]
        for v in vals:
            q[min(3, v // 16)] += 1
        return q

    ext_q = quartiles(ext_b79)
    p_ext_q = [(c + 0.5) / (len(ext_b79) + 2.0) for c in ext_q]

    def log10_bf(vals):
        return sum(math.log10(0.25 / p_ext_q[min(3, v // 16)]) for v in vals)

    rows = []
    for h in dropped_by_grogan:
        b = blocks[h]
        res_list = inc_res.get(h, [])
        rows.append(
            dict(
                height=h,
                in_disputed_52=h in set(excl40),
                grogan_label=label_by_h.get(h, "EXTERNAL_COLLISION"),
                lane=b["lane"],
                extraNonce=b["extranonce"],
                hdr79=b["hdr79"],
                in_dp_2track=h in dp_nodes,
                in_forced_401_link=h in in_forced_link,
                in_time_blind_349_link=h in blind_nodes,
                any_dp_window_miss=h in bad_dp_nodes,
                min_in_residual_s=min(res_list) if res_list else None,
                max_in_residual_s=max(res_list) if res_list else None,
                in_twin_replay_end=h in twin_ends,
                in_twin_replay_start=h in twin_starts,
            )
        )
    write_csv(OUT / "double_helix_46_dropped_audit.csv", rows)

    return dict(
        lopp_helix_count=len(lopp_helix),
        grogan_helix_main_count=len(grog_helix_main),
        grogan_helix_borderline_count=len(grog_helix_edge),
        dropped_from_main_count=len(dropped_by_grogan),
        in_disputed_exclusions_52_count=len(excl40),
        other_6_dropped_heights=sorted(set(dropped_by_grogan) - set(excl40)),
        other_6_grogan_labels={h: label_by_h.get(h, "EXTERNAL_COLLISION") for h in sorted(set(dropped_by_grogan) - set(excl40))},
        two_track_fit=dict(
            all_46_covered_by_2track_dp=bool(set(dropped_by_grogan) <= dp_nodes),
            in_forced_401_dp_links=sum(h in in_forced_link for h in dropped_by_grogan),
            in_time_blind_349_links=sum(h in blind_nodes for h in dropped_by_grogan),
            involved_in_any_dp_window_miss=sorted(set(dropped_by_grogan) & bad_dp_nodes),
            in_twin_replay_ends=sum(h in twin_ends for h in dropped_by_grogan),
            in_twin_replay_starts=sum(h in twin_starts for h in dropped_by_grogan),
        ),
        hdr79_forensics=dict(
            dropped_46_mean_hdr79=round(statistics.mean(dropped_b79), 3),
            dropped_46_median_hdr79=float(statistics.median(dropped_b79)),
            dropped_46_quartiles_0_63=quartiles(dropped_b79),
            excl40_mean_hdr79=round(statistics.mean(excl40_b79), 3),
            excl40_quartiles_0_63=quartiles(excl40_b79),
            flank_patoshi_nonanchor_n=len(flank_pat_b79),
            flank_patoshi_mean_hdr79=round(statistics.mean(flank_pat_b79), 3),
            flank_patoshi_quartiles_0_63=quartiles(flank_pat_b79),
            external_early_n=len(ext_b79),
            external_early_mean_hdr79=round(statistics.mean(ext_b79), 3),
            external_early_quartiles_0_63=ext_q,
            mwu_dropped46_vs_external=mann_whitney_u_greater(dropped_b79, ext_b79),
            mwu_dropped46_vs_flank_patoshi=mann_whitney_u_greater(dropped_b79, flank_pat_b79),
            ks_dropped46_vs_uniform64_D=round(
                ks_uniform_statistic([(v + 0.5) / 64.0 for v in dropped_b79]), 4
            ),
            log10_bayes_factor_patoshi_over_external_all46=round(log10_bf(dropped_b79), 2),
            log10_bayes_factor_patoshi_over_external_excl40=round(log10_bf(excl40_b79), 2),
        ),
    )


def audit_clock_on_grogan_ledger_and_spends(data):
    blocks = data["blocks"]
    master = data["master"]
    spends58 = data["spends58"]
    atlas = data["atlas"]
    helix_links = data["helix_links"]

    run_map = {int(r["height"]): int(r["run_id"]) for r in master}
    label_map = {int(r["height"]): r["label"] for r in master}
    main_heights = sorted(
        int(r["height"]) for r in master if r["label"] in ("PATOSHI_HIGH", "PATOSHI_MED")
    )
    main_set = set(main_heights)
    high_heights = sorted(int(r["height"]) for r in master if r["label"] == "PATOSHI_HIGH")
    spent_2026 = {h for h in range(1, 55001) if atlas[h - 1] == "1"}

    dp_valid_nodes = {
        int(r["from"]) for r in helix_links if r["in_window"] == "True"
    } | {int(r["to"]) for r in helix_links if r["in_window"] == "True"}

    def clock_eval(h: int, ref_sorted: list, same_run_only: bool = True):
        idx_l = bisect.bisect_left(ref_sorted, h) - 1
        idx_r = bisect.bisect_right(ref_sorted, h)
        hl = ref_sorted[idx_l] if idx_l >= 0 else None
        hr = ref_sorted[idx_r] if idx_r < len(ref_sorted) else None
        rid = run_map.get(h, 0)
        if same_run_only and rid > 0:
            if hl is not None and run_map.get(hl, -1) != rid:
                hl = None
            if hr is not None and run_map.get(hr, -2) != rid:
                hr = None

        if 1400 <= h <= 1916:
            in_2track = h in dp_valid_nodes and blocks[h]["lane"] in (0, 2, 3, 4, 5)
            return dict(
                hl=hl,
                hr=hr,
                de_l=None,
                de_r=None,
                R_l=None,
                R_r=None,
                R_bypass=None,
                clock_ok=in_2track,
                floor_fail=not in_2track,
                ceil_fail=False,
                mono_fail=False,
                bypass_ok=False,
                edge_only=False,
            )

        U = era_ceiling(h)
        rl = rr = rb = None
        del_l = del_r = None
        ok_l = ok_r = True
        floor_fail = ceil_fail = mono_fail = False

        if hl is not None:
            del_l = blocks[h]["extranonce"] - blocks[hl]["extranonce"]
            rl = round((10 * (blocks[h]["time"] - blocks[hl]["time"]) - 111 * del_l) / 10.0, 1)
            if del_l <= 0:
                ok_l = False
                mono_fail = True
            elif rl < 295.0:
                ok_l = False
                floor_fail = True
            elif rl > U + 5.0:
                ok_l = False
                ceil_fail = True

        if hr is not None:
            U_r = era_ceiling(hr)
            del_r = blocks[hr]["extranonce"] - blocks[h]["extranonce"]
            rr = round((10 * (blocks[hr]["time"] - blocks[h]["time"]) - 111 * del_r) / 10.0, 1)
            if del_r <= 0:
                ok_r = False
                mono_fail = True
            elif rr < 295.0:
                ok_r = False
                floor_fail = True
            elif rr > U_r + 5.0:
                ok_r = False
                ceil_fail = True

        bypass_ok = False
        if hl is not None and hr is not None:
            de_b = blocks[hr]["extranonce"] - blocks[hl]["extranonce"]
            rb = round((10 * (blocks[hr]["time"] - blocks[hl]["time"]) - 111 * de_b) / 10.0, 1)
            U_b = era_ceiling(hr)
            bypass_ok = bool(de_b >= 1 and 295.0 <= rb <= U_b + 5.0)

        edge_only = (hl is None) or (hr is None)
        clock_ok = False if (hl is None and hr is None) else bool(ok_l and ok_r)
        return dict(
            hl=hl,
            hr=hr,
            de_l=del_l,
            de_r=del_r,
            R_l=rl,
            R_r=rr,
            R_bypass=rb,
            clock_ok=clock_ok,
            floor_fail=floor_fail,
            ceil_fail=ceil_fail,
            mono_fail=mono_fail,
            bypass_ok=bypass_ok,
            edge_only=edge_only,
        )

    spend_rows = []
    for r in spends58:
        h = int(r["height"])
        b = blocks[h]
        ev_main = clock_eval(h, main_heights, same_run_only=(h in main_set))
        ev_high = clock_eval(h, high_heights, same_run_only=False)
        spend_rows.append(
            dict(
                height=h,
                cohort=r["cohort"],
                grogan_label=r["label"],
                grade=r["grade"],
                bucket=r["bucket"],
                in_bensig=r["in_bensig"] == "True",
                lane=b["lane"],
                extraNonce=b["extranonce"],
                hdr79=b["hdr79"],
                co_outside_five_slots=int(r["co_outside_five_slots"]),
                vin=int(r["vin"]),
                R_l_main=ev_main["R_l"],
                R_r_main=ev_main["R_r"],
                R_bypass_main=ev_main["R_bypass"],
                clock_ok_in_run=ev_main["clock_ok"],
                floor_fail_in_run=ev_main["floor_fail"],
                ceil_fail_in_run=ev_main["ceil_fail"],
                mono_fail_in_run=ev_main["mono_fail"],
                bypass_ok_in_run=ev_main["bypass_ok"],
                edge_only_in_run=ev_main["edge_only"],
                R_l_high=ev_high["R_l"],
                R_r_high=ev_high["R_r"],
                clock_ok_vs_high=ev_high["clock_ok"],
                floor_fail_vs_high=ev_high["floor_fail"],
            )
        )
    write_csv(OUT / "spent_58_clock_audit.csv", spend_rows)

    main_spends = [r for r in spend_rows if r["cohort"] == "main"]
    grade_summary = {}
    for g in ["A", "B", "C", "D"]:
        sub = [r for r in main_spends if r["grade"] == g]
        grade_summary[g] = dict(
            n=len(sub),
            clock_ok_in_run=sum(r["clock_ok_in_run"] for r in sub),
            floor_fail_in_run=sum(r["floor_fail_in_run"] for r in sub),
            bypassable_collision=sum((not r["clock_ok_in_run"]) and r["bypass_ok_in_run"] for r in sub),
            heights_failing_clock=[r["height"] for r in sub if not r["clock_ok_in_run"]],
            heights_passing_clock=[r["height"] for r in sub if r["clock_ok_in_run"]],
        )

    ab_sub = [r for r in main_spends if r["grade"] in ("A", "B")]
    c_sub = [r for r in main_spends if r["grade"] == "C"]
    # Also check post-2000 (where the 11.1s [300, U] law applies strictly; note #9, #286, #688, #877 are pre-2000!)
    ab_post2k = [r for r in ab_sub if r["height"] >= 2000 or (1400 <= r["height"] <= 1916)]
    c_post2k = [r for r in c_sub if r["height"] >= 2000 or (1400 <= r["height"] <= 1916)]

    a1 = sum(r["clock_ok_in_run"] for r in ab_sub)
    b1 = len(ab_sub) - a1
    c1 = sum(r["clock_ok_in_run"] for r in c_sub)
    d1 = len(c_sub) - c1

    a2 = sum(r["clock_ok_in_run"] for r in ab_post2k)
    b2 = len(ab_post2k) - a2
    c2 = sum(r["clock_ok_in_run"] for r in c_post2k)
    d2 = len(c_post2k) - c2

    # Full post-2000 Grogan main-set audit
    led_post2k = []
    for h in main_heights:
        if h < 2000:
            continue
        ev = clock_eval(h, main_heights, same_run_only=True)
        led_post2k.append(
            dict(
                height=h,
                label=label_map[h],
                hdr79=blocks[h]["hdr79"],
                anchor=blocks[h]["hdr79"] >= 64,
                spent_2026=h in spent_2026,
                **ev,
            )
        )

    suspicious = [r for r in led_post2k if (not r["clock_ok"]) and r["bypass_ok"]]
    suspicious_nonanc = [r for r in suspicious if not r["anchor"]]
    floor_bypass_nonanc = [r for r in led_post2k if r["floor_fail"] and r["bypass_ok"] and (not r["anchor"])]
    clean_post2k = [r for r in led_post2k if r["clock_ok"]]
    clean_nonanc = [r for r in clean_post2k if not r["anchor"]]

    write_csv(OUT / "grogan_main_clock_violations_bypassable.csv", suspicious)

    s_sp = sum(r["spent_2026"] for r in suspicious)
    s_un = len(suspicious) - s_sp
    c_sp = sum(r["spent_2026"] for r in clean_post2k)
    c_un = len(clean_post2k) - c_sp

    sn_sp = sum(r["spent_2026"] for r in suspicious_nonanc)
    sn_un = len(suspicious_nonanc) - sn_sp
    cn_sp = sum(r["spent_2026"] for r in clean_nonanc)
    cn_un = len(clean_nonanc) - cn_sp

    fb_sp = sum(r["spent_2026"] for r in floor_bypass_nonanc)
    fb_un = len(floor_bypass_nonanc) - fb_sp

    return dict(
        main_set_spent_grades_clock_audit=grade_summary,
        fisher_ab_vs_c_all_2x2=[[a1, b1], [c1, d1]],
        fisher_ab_vs_c_all_p=fisher_exact_greater(a1, b1, c1, d1),
        fisher_ab_vs_c_helix_and_post2000_2x2=[[a2, b2], [c2, d2]],
        fisher_ab_vs_c_helix_and_post2000_p=fisher_exact_greater(a2, b2, c2, d2),
        unresolved_48395_detail=[r for r in spend_rows if r["height"] == 48395],
        plausible_18522_detail=[r for r in spend_rows if r["height"] == 18522],
        grade_c_passing_clock_details=[r for r in c_sub if r["clock_ok_in_run"]],
        grade_ab_failing_clock_details=[r for r in ab_sub if not r["clock_ok_in_run"]],
        full_grogan_main_post2000=dict(
            total_post2000=len(led_post2k),
            clock_ok_count=len(clean_post2k),
            clock_fail_total=len(led_post2k) - len(clean_post2k),
            floor_fail_count=sum(r["floor_fail"] for r in led_post2k),
            ceil_fail_count=sum(r["ceil_fail"] for r in led_post2k),
            bypassable_clock_violations_n=len(suspicious),
            bypassable_clock_violations_spent=s_sp,
            bypassable_clock_violations_unspent=s_un,
            bypassable_nonanchor_n=len(suspicious_nonanc),
            bypassable_nonanchor_spent=sn_sp,
            floor_fail_bypassable_nonanchor_n=len(floor_bypass_nonanc),
            floor_fail_bypassable_nonanchor_spent=fb_sp,
            clean_post2k_n=len(clean_post2k),
            clean_post2k_spent=c_sp,
            clean_nonanchor_n=len(clean_nonanc),
            clean_nonanchor_spent=cn_sp,
            raw_spend_enrichment_2x2=[[s_sp, s_un], [c_sp, c_un]],
            raw_spend_enrichment_fisher_p=fisher_exact_greater(s_sp, s_un, c_sp, c_un),
            nonanchor_spend_enrichment_2x2=[[sn_sp, sn_un], [cn_sp, cn_un]],
            nonanchor_spend_enrichment_fisher_p=fisher_exact_greater(sn_sp, sn_un, cn_sp, cn_un),
            floor_nonanchor_spend_enrichment_2x2=[[fb_sp, fb_un], [cn_sp, cn_un]],
            floor_nonanchor_spend_enrichment_fisher_p=fisher_exact_greater(fb_sp, fb_un, cn_sp, cn_un),
        ),
    )


def main():
    data = load_all()
    part1 = audit_set_identities_and_spring(data)
    part2 = audit_double_helix_exclusions(data)
    part3 = audit_clock_on_grogan_ledger_and_spends(data)

    report = dict(
        set_and_spring_audit=part1,
        double_helix_exclusions_audit=part2,
        clock_audit_of_grogan_ledger=part3,
    )
    (OUT / "grogan_clock_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
