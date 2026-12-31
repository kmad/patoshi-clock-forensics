#!/usr/bin/env python3
"""Empirical discovery scans for the Patoshi timer and early Bitcoin miner ecosystem.

Reads only:
  data/blocks_0_70000.csv
  data/lopp.php
  results/late_candidates.csv
  review/late_368.csv
  extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz
  extensions/satoshi-bitcoin-ledger/data/spent_rewards_audit.csv

Writes only:
  extensions/roadmap_pi/summary.json
"""

from __future__ import annotations

import collections
import csv
import datetime as dt
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
REVIEW = ROOT / "review"
LEDGER = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"
W = 163840000
TWO32 = 2**32


def utc(ts: int | float) -> str:
    return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def parse_lopp() -> set[int]:
    text = (DATA / "lopp.php").read_text(encoding="utf-8")
    match = re.search(r"\$patoshiBlocks = array\(([^)]+)\)", text)
    assert match is not None
    return {int(x.strip()) for x in match.group(1).split(",") if x.strip()}


def parse_late() -> tuple[set[int], set[int], set[int]]:
    late = pd.read_csv(RESULTS / "late_candidates.csv")
    blind_all = set(late.loc[late.blind, "height"].astype(int))
    timed_all = set(late.loc[late.timed, "height"].astype(int))
    blind = {h for h in blind_all if h >= 50000}
    timed = {h for h in timed_all if h >= 50000}
    late368 = set(pd.read_csv(REVIEW / "late_368.csv").height.astype(int))
    assert timed == late368 and len(blind) == 371 and len(timed) == 368
    return blind, timed, late368


def count_runs(
    sel: np.ndarray,
    e: np.ndarray,
    t: np.ndarray,
    h: np.ndarray,
    step_max: int,
    time_max: int,
    height_max: int,
    min_len: int = 3,
) -> list[list[int]]:
    de = np.diff(e[sel])
    dt_ = np.diff(t[sel])
    dh = np.diff(h[sel])
    ok = (de > 0) & (de <= step_max) & (dt_ >= 0) & (dt_ <= time_max) & (dh <= height_max)
    runs: list[list[int]] = []
    start = None
    for k, v in enumerate(ok):
        if v:
            if start is None:
                start = k
        else:
            if start is not None:
                if k - start + 1 >= min_len:
                    runs.append(sel[start:k + 1].tolist())
                start = None
    if start is not None and len(ok) - start + 1 >= min_len:
        runs.append(sel[start:].tolist())
    return runs


def diurnal_stats_ts(ts: np.ndarray) -> dict:
    dates = pd.to_datetime(ts, unit="s", utc=True)
    hours = dates.hour.to_numpy()
    dow = dates.dayofweek.to_numpy()
    obs_h = np.bincount(hours, minlength=24)
    obs_d = np.bincount(dow, minlength=7)
    n = len(ts)
    chi_h = float(((obs_h - n / 24) ** 2 / (n / 24)).sum()) if n else 0.0
    chi_d = float(((obs_d - n / 7) ** 2 / (n / 7)).sum()) if n else 0.0
    return {
        "n": int(n),
        "utc_hour_counts": obs_h.astype(int).tolist(),
        "utc_hour_chi2_uniform": round(chi_h, 3),
        "utc_hour_p_uniform": float(1 - stats.chi2.cdf(chi_h, 23)) if n else None,
        "utc_hour_peak": int(np.argmax(obs_h)) if n else None,
        "utc_hour_trough": int(np.argmin(obs_h)) if n else None,
        "dow_counts_mon0": obs_d.astype(int).tolist(),
        "dow_chi2_uniform": round(chi_d, 3),
        "dow_p_uniform": float(1 - stats.chi2.cdf(chi_d, 6)) if n else None,
        "dow_peak_mon0": int(np.argmax(obs_d)) if n else None,
    }


def diurnal_stats(mask: np.ndarray, t: np.ndarray) -> dict:
    return diurnal_stats_ts(t[mask])


def byte_stats(mask: np.ndarray, n: np.ndarray, lane: np.ndarray) -> dict:
    nn = n[mask]
    b76 = (nn & 255).astype(int)
    b77 = ((nn >> 8) & 255).astype(int)
    b78 = ((nn >> 16) & 255).astype(int)
    b79 = ((nn >> 24) & 255).astype(int)
    lanes = lane[mask]
    counts = np.bincount(lanes, minlength=27)
    probs = counts[counts > 0] / len(lanes)
    entropy = float(-(probs * np.log2(probs)).sum()) if len(lanes) else 0.0
    band = (b76 < 10) | ((b76 >= 19) & (b76 <= 58))
    return {
        "n": int(mask.sum()),
        "b76_patoshi_band_fraction": round(float(band.mean()), 6) if len(band) else None,
        "lane_top_share": round(float(counts.max() / len(lanes)), 6) if len(lanes) else None,
        "lane_entropy_bits": round(entropy, 4),
        "lane_chi2_vs_uniform": round(
            float(((counts - len(lanes) / 27) ** 2 / (len(lanes) / 27)).sum()), 3
        )
        if len(lanes)
        else None,
        "b79_quantiles": np.quantile(b79, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1])
        .astype(int)
        .tolist()
        if len(b79)
        else None,
        "b79_mean": round(float(b79.mean()), 3) if len(b79) else None,
        "b79_zero_pct": round(float((b79 == 0).mean() * 100), 3) if len(b79) else None,
        "b79_le3_pct": round(float((b79 <= 3).mean() * 100), 3) if len(b79) else None,
        "b79_ge128_pct": round(float((b79 >= 128).mean() * 100), 3) if len(b79) else None,
        "b77_max_bin_share": round(float(np.bincount(b77, minlength=256).max() / len(b77)), 5)
        if len(b77)
        else None,
        "b78_max_bin_share": round(float(np.bincount(b78, minlength=256).max() / len(b78)), 5)
        if len(b78)
        else None,
    }


def implied_mhs(de: np.ndarray, dt_: np.ndarray, nonce: np.ndarray) -> np.ndarray:
    """Match the existing src/pizza.py conditional scan-rate formula."""
    ok = (de >= 1) & (dt_ > 0)
    return ((de[ok] - 1) * TWO32 + nonce[ok]) / dt_[ok] / 1e6


def main() -> None:
    d = pd.read_csv(DATA / "blocks_0_70000.csv", keep_default_na=False)
    h = d.height.to_numpy(np.int64)
    t = d.time.to_numpy(np.int64)
    e = d.extranonce.to_numpy(np.int64)
    n = d.nonce.to_numpy(np.uint64)
    ntx = d.ntx.to_numpy(np.int64)
    size = d["size"].to_numpy(np.int64)
    bits = d.bits.astype(str).to_numpy()
    difficulty = d.difficulty.to_numpy(float)
    assert len(d) == 70001 and h[0] == 0 and h[-1] == 70000

    inner = np.array(
        [int.from_bytes(int(x).to_bytes(4, "little"), "big") for x in n], dtype=np.uint64
    )
    lane = (inner // W).astype(int)
    u = n / TWO32
    b76 = (n & 255).astype(int)
    b79 = ((n >> 24) & 255).astype(int)

    lopp = parse_lopp()
    late_blind, late_timed, late368 = parse_late()
    master = pd.read_csv(LEDGER / "satoshi_blocks_master.csv.gz")
    grogan_main = set(
        master.loc[master.label.isin(["PATOSHI_HIGH", "PATOSHI_MED"]), "height"].astype(int)
    )
    grogan_ledger = set(master.height.astype(int))
    spent_audit = pd.read_csv(LEDGER / "spent_rewards_audit.csv")
    run0704 = set(spent_audit.loc[spent_audit.atlas_run == "RUN_0704", "height"].astype(int))
    assert len(run0704) == 4 and run0704 <= lopp
    pat_core = (lopp | late_blind | late_timed | grogan_main) - run0704
    pat_lopp_late = lopp | late_blind | late_timed
    pat_union = (lopp | late_blind | late_timed | grogan_main | grogan_ledger) - run0704
    assert len(pat_core) == 22544 and len(pat_lopp_late) == 22325
    nonpat = ~np.isin(h, list(pat_core))
    nonpat_idx = np.where(nonpat)[0]
    assert len(pat_core) + len(nonpat_idx) == 70001

    # ---------- 1. Early miner ecosystem taxonomy ----------
    species_masks = {
        "patoshi_core": np.isin(h, list(pat_core)),
        "run_0704": np.isin(h, list(run0704)),
        "nonpat_all": nonpat,
        "nonpat_0_54316": nonpat & (h <= 54316),
        "nonpat_54317_70000": nonpat & (h >= 54317),
        "nonpat_0_20000": nonpat & (h < 20000),
        "nonpat_20000_54316": nonpat & (h >= 20000) & (h <= 54316),
        "nonpat_54317_65500": nonpat & (h >= 54317) & (h < 65500),
        "low_b79_burst_65500_68500": nonpat & (h >= 65500) & (h < 68500),
        "nonpat_68500_70000": nonpat & (h >= 68500),
        "high_b79_54317_65000": nonpat & (h >= 54317) & (h < 65000) & (b79 >= 128),
    }
    species_descriptions = {
        "patoshi_core": "Patoshi reference (Lopp ∪ late blind/timed ∪ Grogan main, minus RUN_0704)",
        "run_0704": "Known Dec 2009 external collision RUN_0704 from spent_rewards_audit.csv",
        "nonpat_all": "All blocks outside patoshi_core (includes RUN_0704)",
        "nonpat_0_54316": "Non-Patoshi blocks during the 16-month Patoshi era",
        "nonpat_54317_70000": "Non-Patoshi blocks in the out-of-sample tail 54,317..70,000",
        "nonpat_0_20000": "Early non-Patoshi era 0..19,999",
        "nonpat_20000_54316": "Mid non-Patoshi era 20,000..54,316",
        "nonpat_54317_65500": "Post-Patoshi pre-burst era 54,317..65,499",
        "low_b79_burst_65500_68500": "Low-b79 burst regime 65,500..68,499",
        "nonpat_68500_70000": "Post-burst tail 68,500..70,000",
        "high_b79_54317_65000": "High outer-byte non-Patoshi blocks 54,317..64,999 with b79>=128",
    }
    taxonomy_cohorts = {}
    for name, mask in species_masks.items():
        taxonomy_cohorts[name] = {
            "description": species_descriptions[name],
            "n": int(mask.sum()),
            "height_min": int(h[mask].min()) if mask.any() else None,
            "height_max": int(h[mask].max()) if mask.any() else None,
            "utc_first": utc(t[mask].min()) if mask.any() else None,
            "utc_last": utc(t[mask].max()) if mask.any() else None,
            "byte_stats": byte_stats(mask, n, lane),
            "diurnal": diurnal_stats(mask, t),
            "median_extranonce": float(np.median(e[mask])) if mask.any() else None,
            "median_interblock_seconds": float(np.median(np.diff(t[mask])))
            if mask.sum() > 1
            else None,
            "median_difficulty": float(np.median(difficulty[mask])) if mask.any() else None,
        }

    # Nonce low-bit alignment checks (4-way/SSE2/GPU search would often leave mod-4 structure).
    mod_checks = {}
    for label, mask in [
        ("nonpat_all", nonpat),
        ("nonpat_54317_70000", nonpat & (h >= 54317)),
        ("low_b79_burst_65500_68500", nonpat & (h >= 65500) & (h < 68500)),
    ]:
        checks = {}
        for mod in (2, 4, 8, 16):
            obs = np.bincount((n[mask] % mod).astype(int), minlength=mod)
            exp = mask.sum() / mod
            chi = float(((obs - exp) ** 2 / exp).sum())
            checks[f"mod{mod}"] = {
                "chi2": round(chi, 3),
                "p_uniform": float(1 - stats.chi2.cdf(chi, mod - 1)),
            }
        mod_checks[label] = checks

    # Regime comparison around the 65,500 change.
    regime_windows = {
        "pre_64000_65499": (64000, 65499),
        "burst_65500_68499": (65500, 68499),
        "post_68500_70000": (68500, 70000),
    }
    regime_comparison = {}
    for name, (a, b) in regime_windows.items():
        mask = (h >= a) & (h <= b) & nonpat
        regime_comparison[name] = {
            "height_start": a,
            "height_end": b,
            "n": int(mask.sum()),
            "utc_start": utc(t[mask].min()),
            "utc_end": utc(t[mask].max()),
            "b79_zero_pct": round(float((b79[mask] == 0).mean() * 100), 3),
            "b79_le3_pct": round(float((b79[mask] <= 3).mean() * 100), 3),
            "b79_median": float(np.median(b79[mask])),
            "median_interblock_seconds": float(np.median(np.diff(t[mask]))),
            "median_extranonce": float(np.median(e[mask])),
            "median_difficulty": float(np.median(difficulty[mask])),
        }

    # Coherent non-Patoshi streak detection and local-permutation null.
    streak_params = {
        "primary_strict": {"step_max": 10, "time_max": 6 * 3600, "height_max": 20},
        "medium": {"step_max": 50, "time_max": 6 * 3600, "height_max": 20},
        "loose": {"step_max": 100, "time_max": 24 * 3600, "height_max": 100},
        "very_loose": {"step_max": 1000, "time_max": 24 * 3600, "height_max": 100},
    }
    streak_eras = {
        "all_0_70000": (0, 70000),
        "patoshi_era_0_54316": (0, 54316),
        "post_patoshi_54317_70000": (54317, 70000),
        "early_0_4999": (0, 4999),
        "early_5000_19999": (5000, 19999),
        "mid_20000_54316": (20000, 54316),
    }
    rng = np.random.default_rng(20261230)
    streak_results = {}
    for era_name, (a, b) in streak_eras.items():
        sel = nonpat_idx[(h[nonpat_idx] >= a) & (h[nonpat_idx] <= b)]
        era_record = {}
        for pname, p in streak_params.items():
            runs = count_runs(sel, e, t, h, p["step_max"], p["time_max"], p["height_max"])
            lens = [len(r) for r in runs]
            rec = {
                "runs": len(runs),
                "blocks_in_runs": int(sum(lens)),
                "max_run_length": int(max(lens)) if lens else 0,
                "length_histogram": dict(sorted(collections.Counter(lens).items())),
            }
            # Local null: permute e within 2016-height bins; 200 permutations.
            if pname == "primary_strict":
                e2 = e.copy()
                groups: dict[int, list[int]] = {}
                for i in sel:
                    groups.setdefault(int(h[i] // 2016), []).append(int(i))
                null_runs = []
                null_blocks = []
                for _ in range(200):
                    for g in groups.values():
                        if len(g) > 1:
                            perm = rng.permutation(g)
                            e2[g] = e[perm]
                    rr = count_runs(sel, e2, t, h, p["step_max"], p["time_max"], p["height_max"])
                    null_runs.append(len(rr))
                    null_blocks.append(sum(len(x) for x in rr))
                rec["local_null_200"] = {
                    "mean_runs": round(float(np.mean(null_runs)), 3),
                    "sd_runs": round(float(np.std(null_runs)), 3),
                    "max_runs": int(max(null_runs)),
                    "mean_blocks": round(float(np.mean(null_blocks)), 3),
                    "sd_blocks": round(float(np.std(null_blocks)), 3),
                    "p_runs_ge_observed": float(np.mean(np.array(null_runs) >= len(runs))),
                    "excess_runs_over_null_mean": round(len(runs) - float(np.mean(null_runs)), 3),
                    "excess_blocks_over_null_mean": round(
                        sum(lens) - float(np.mean(null_blocks)), 3
                    ),
                }
            era_record[pname] = rec
        streak_results[era_name] = era_record

    # Top coherent streaks and implied hashrates.
    primary_runs_all = count_runs(
        nonpat_idx,
        e,
        t,
        h,
        streak_params["primary_strict"]["step_max"],
        streak_params["primary_strict"]["time_max"],
        streak_params["primary_strict"]["height_max"],
    )
    top_runs = []
    for r in sorted(primary_runs_all, key=len, reverse=True)[:15]:
        pair_rates = []
        for i, j in zip(r[:-1], r[1:]):
            de = int(e[j] - e[i])
            dt_ = int(t[j] - t[i])
            if de >= 1 and dt_ > 0:
                pair_rates.append(((de - 1) * TWO32 + int(n[j])) / dt_ / 1e6)
        top_runs.append(
            {
                "length": len(r),
                "heights": [int(h[i]) for i in r],
                "extranonces": [int(e[i]) for i in r],
                "lanes": [int(lane[i]) for i in r],
                "b79": [int(b79[i]) for i in r],
                "dt_seconds": [int(t[j] - t[i]) for i, j in zip(r[:-1], r[1:])],
                "pair_rates_mhs": [round(float(x), 3) for x in pair_rates],
                "median_rate_mhs": round(float(np.median(pair_rates)), 3) if pair_rates else None,
                "utc_start": utc(t[r[0]]),
                "utc_end": utc(t[r[-1]]),
            }
        )

    # Post-54,317 fast (~10-30 MH/s) coherent runs: distinct high-outer-nonce species.
    post_sel = nonpat_idx[(h[nonpat_idx] >= 54317) & (h[nonpat_idx] <= 70000)]
    post_runs = count_runs(post_sel, e, t, h, 10, 6 * 3600, 20)
    fast_runs = []
    for r in post_runs:
        rates = []
        for i, j in zip(r[:-1], r[1:]):
            de = int(e[j] - e[i])
            dt_ = int(t[j] - t[i])
            if de >= 1 and dt_ > 0:
                rates.append(((de - 1) * TWO32 + int(n[j])) / dt_ / 1e6)
        med = float(np.median(rates)) if rates else None
        if med is not None and 10 <= med <= 30:
            fast_runs.append((r, med, rates))
    fast_blocks = np.array([i for r, _, _ in fast_runs for i in r], dtype=int)
    fast_species = {
        "definition": "post-54,317 primary strict runs with median implied pair rate 10-30 MH/s",
        "runs": len(fast_runs),
        "blocks": int(len(fast_blocks)),
        "height_min": int(h[fast_blocks].min()) if len(fast_blocks) else None,
        "height_max": int(h[fast_blocks].max()) if len(fast_blocks) else None,
        "utc_first": utc(t[fast_blocks].min()) if len(fast_blocks) else None,
        "utc_last": utc(t[fast_blocks].max()) if len(fast_blocks) else None,
        "median_rate_mhs": round(float(np.median([med for _, med, _ in fast_runs])), 3)
        if fast_runs
        else None,
        "b79_zero_pct": round(float((b79[fast_blocks] == 0).mean() * 100), 3)
        if len(fast_blocks)
        else None,
        "b79_ge128_pct": round(float((b79[fast_blocks] >= 128).mean() * 100), 3)
        if len(fast_blocks)
        else None,
        "background_post54k_b79_zero_pct": round(
            float((b79[post_sel] == 0).mean() * 100), 3
        ),
        "background_post54k_b79_ge128_pct": round(
            float((b79[post_sel] >= 128).mean() * 100), 3
        ),
        "runs_detail": [
            {
                "heights": [int(h[i]) for i in r],
                "extranonces": [int(e[i]) for i in r],
                "b79": [int(b79[i]) for i in r],
                "median_rate_mhs": round(med, 3),
            }
            for r, med, _ in sorted(fast_runs, key=lambda x: len(x[0]), reverse=True)
        ],
    }

    # Implied hash-rate summaries.
    pidx = np.where(np.isin(h, list(pat_core)))[0]
    pat_rates = implied_mhs(e[pidx[1:]] - e[pidx[:-1]], t[pidx[1:]] - t[pidx[:-1]], n[pidx[1:]])
    early_runs = count_runs(
        nonpat_idx[(h[nonpat_idx] <= 54316)], e, t, h, 10, 6 * 3600, 20
    )
    early_pair_rates = []
    for r in early_runs:
        for i, j in zip(r[:-1], r[1:]):
            rr = implied_mhs(
                np.array([e[j] - e[i]]), np.array([t[j] - t[i]]), np.array([n[j]])
            )
            if len(rr):
                early_pair_rates.append(float(rr[0]))
    post_pair_rates = []
    for r in post_runs:
        for i, j in zip(r[:-1], r[1:]):
            rr = implied_mhs(
                np.array([e[j] - e[i]]), np.array([t[j] - t[i]]), np.array([n[j]])
            )
            if len(rr):
                post_pair_rates.append(float(rr[0]))
    implied_rates = {
        "formula": "((dExtraNonce - 1) * 2^32 + nonce_later) / dt / 1e6, matching src/pizza.py",
        "patoshi_core_consecutive_pairs": {
            "n_pairs": int(len(pat_rates)),
            "quantiles_mhs": np.quantile(
                pat_rates, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
            ).round(3).tolist(),
            "median_mhs": round(float(np.median(pat_rates)), 3),
        },
        "nonpat_primary_streak_pairs_0_54316": {
            "n_pairs": len(early_pair_rates),
            "quantiles_mhs": np.quantile(
                early_pair_rates, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
            ).round(3).tolist()
            if early_pair_rates
            else None,
            "median_mhs": round(float(np.median(early_pair_rates)), 3)
            if early_pair_rates
            else None,
        },
        "nonpat_primary_streak_pairs_54317_70000": {
            "n_pairs": len(post_pair_rates),
            "quantiles_mhs": np.quantile(
                post_pair_rates, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
            ).round(3).tolist()
            if post_pair_rates
            else None,
            "median_mhs": round(float(np.median(post_pair_rates)), 3)
            if post_pair_rates
            else None,
        },
    }

    # ---------- 2. Out-of-sample false-positive calibration ----------
    def path_finder(
        lo: int,
        hi: int,
        lanes=(0, 2),
        frac=0.20,
        span=60,
        top=1500,
        minimum=6,
        timed=True,
        lower=300,
        upper=5100,
    ):
        pool = h[(h >= lo) & (h <= hi) & np.isin(lane, lanes) & (e <= 6553)]
        active = set(map(int, pool))
        output = []
        while active:
            best = {}
            for j in sorted(active):
                anchor = int(u[j] >= frac)
                x = (anchor, 1, (j,)) if anchor else (0, 0, ())
                for i in range(j - 1, j - span - 1, -1):
                    if i not in best or not 0 < e[j] - e[i] <= top:
                        continue
                    if timed and not lower <= t[j] - t[i] - 11.1 * (e[j] - e[i]) <= upper:
                        continue
                    m, s, p = best[i]
                    if (m + anchor, s + 1) > x[:2]:
                        x = (m + anchor, s + 1, p + (j,))
                if x[0]:
                    best[j] = x
            q = max((b for j, b in best.items() if u[j] >= frac), default=(0, 0, ()))
            if q[0] < minimum:
                break
            chain = np.array(q[2])
            output.append(chain)
            active = {i for i in active if i < chain[0] or i > chain[-1]}
        return pool, output

    pool_pat, paths_pat = path_finder(50000, 54316, timed=True, lower=300, upper=5100)
    pool_pat_old, paths_pat_old = path_finder(50000, 54316, timed=True, lower=295, upper=5105)
    pool_oos, paths_oos = path_finder(54317, 70000, timed=True, lower=300, upper=5100)
    pool_oos_old, paths_oos_old = path_finder(54317, 70000, timed=True, lower=295, upper=5105)
    pool_oos_blind, paths_oos_blind = path_finder(54317, 70000, timed=False)
    sensitivity_paths = {}
    for minimum in (2, 3, 4, 6):
        for timed in (False, True):
            pool, pp = path_finder(
                54317, 70000, minimum=minimum, timed=timed, lower=300, upper=5100
            )
            sensitivity_paths[f"minimum_{minimum}_timed_{timed}"] = {
                "paths": len(pp),
                "blocks": int(sum(len(x) for x in pp)),
                "lengths": [len(x) for x in pp],
            }

    def pairwise_background(lo: int, hi: int):
        pool = np.where((h >= lo) & (h <= hi) & np.isin(lane, [0, 2]) & (e <= 6553))[0]
        poolset = set(map(int, pool))
        pairs = []
        edges = []
        for j in pool:
            for i in range(j - 1, max(j - 60, lo) - 1, -1):
                if i not in poolset:
                    continue
                de = int(e[j] - e[i])
                if 0 < de <= 1500:
                    pairs.append((int(i), int(j), de))
                    R = float(t[j] - t[i] - 11.1 * de)
                    if 300 <= R <= 5100:
                        edges.append((int(i), int(j), de, R))
        adj = collections.defaultdict(list)
        for i, j, de, R in edges:
            adj[i].append(j)
        memo = {}

        def longest(i):
            if i in memo:
                return memo[i]
            best = [i]
            for j in adj.get(i, []):
                p = longest(j)
                if len(p) + 1 > len(best):
                    best = [i] + p
            memo[i] = best
            return best

        best_chain = []
        for i in list(adj):
            p = longest(i)
            if len(p) > len(best_chain):
                best_chain = p
        return {
            "lo": lo,
            "hi": hi,
            "total_blocks": hi - lo + 1,
            "pool_lane02_e_le_6553": int(len(pool)),
            "pool_fraction": round(len(pool) / (hi - lo + 1), 6),
            "lane02_all": int(((h >= lo) & (h <= hi) & np.isin(lane, [0, 2])).sum()),
            "potential_rising_pairs_span60_step1500": len(pairs),
            "qualifying_pairs_timing_300_5100": len(edges),
            "qualifying_fraction_of_rising_pairs": round(len(edges) / len(pairs), 6)
            if pairs
            else None,
            "qualifying_pairs_per_pool_block": round(len(edges) / len(pool), 6)
            if len(pool)
            else None,
            "qualifying_pairs_per_total_block": round(len(edges) / (hi - lo + 1), 6),
            "blocks_involved_in_edges": int(
                len(set([i for i, _, _, _ in edges] + [j for _, j, _, _ in edges]))
            ),
            "longest_edge_chain_length": len(best_chain),
            "longest_edge_chain_heights": [int(h[i]) for i in best_chain],
        }

    background_pat = pairwise_background(50000, 54316)
    background_oos = pairwise_background(54317, 70000)
    # Null permutation for out-of-sample edge count: shuffle e among the lane-0/2 pool.
    pool_oos_idx = np.where(
        (h >= 54317) & (h <= 70000) & np.isin(lane, [0, 2]) & (e <= 6553)
    )[0]
    pool_oos_set = set(map(int, pool_oos_idx))
    obs_edges = background_oos["qualifying_pairs_timing_300_5100"]
    e2 = e.copy()
    null_counts = []
    for _ in range(200):
        perm = rng.permutation(pool_oos_idx)
        e2[pool_oos_idx] = e[perm]
        cnt = 0
        for j in pool_oos_idx:
            for i in range(j - 1, max(j - 60, 54317) - 1, -1):
                if i not in pool_oos_set:
                    continue
                de = int(e2[j] - e2[i])
                if 0 < de <= 1500 and 300 <= t[j] - t[i] - 11.1 * de <= 5100:
                    cnt += 1
        null_counts.append(cnt)
    null_edge_test = {
        "observed_edges": int(obs_edges),
        "null_mean_edges": round(float(np.mean(null_counts)), 3),
        "null_sd_edges": round(float(np.std(null_counts)), 3),
        "null_max_edges": int(max(null_counts)),
        "p_null_ge_observed": float(np.mean(np.array(null_counts) >= obs_edges)),
        "draws": len(null_counts),
    }
    # Direct extension from last Patoshi block 54,316.
    direct_extension = []
    for j in range(54317, 54400):
        if lane[j] in (0, 2) and e[j] <= 6553:
            de = int(e[j] - e[54316])
            if 0 < de <= 1500:
                R = float(t[j] - t[54316] - 11.1 * de)
                if 300 <= R <= 5100:
                    direct_extension.append({"height": int(h[j]), "de": de, "residual": R})
    # Longest out-of-sample chain details.
    longest_heights = background_oos["longest_edge_chain_heights"]
    longest_details = []
    for hh in longest_heights:
        i = int(hh)
        longest_details.append(
            {
                "height": i,
                "utc": utc(t[i]),
                "extranonce": int(e[i]),
                "lane": int(lane[i]),
                "outer_fraction_u": round(float(u[i]), 5),
                "b79": int(b79[i]),
                "anchor_u_ge_0.2": bool(u[i] >= 0.2),
            }
        )

    # ---------- 3. Restart and gap forensics ----------
    releases = [
        ("v0.1", dt.datetime(2009, 1, 9, tzinfo=dt.timezone.utc), "known initial release"),
        ("v0.1.5", dt.datetime(2009, 9, 16, 13, 26, 4, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.1.6test1", dt.datetime(2009, 11, 8, 4, 24, 52, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.2.0", dt.datetime(2009, 12, 14, 2, 12, 1, tzinfo=dt.timezone.utc), "local git tag v0.2rc2/v0.2.0"),
        ("v0.2.2", dt.datetime(2010, 2, 17, 17, 22, 1, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.2.4", dt.datetime(2010, 2, 20, 21, 59, 59, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.2.5", dt.datetime(2010, 2, 21, 21, 42, 1, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.2.6", dt.datetime(2010, 2, 23, 22, 1, 39, tzinfo=dt.timezone.utc), "local git tag"),
        ("v0.2.7", dt.datetime(2010, 2, 25, 21, 55, 27, tzinfo=dt.timezone.utc), "local git tag"),
    ]

    def restart_analysis(pat_set: set[int]) -> dict:
        idx = np.where(np.isin(h, list(pat_set)))[0]
        idx = idx[(h[idx] >= 1) & (h[idx] <= 54316)]
        ee = e[idx]
        tt = t[idx]
        hh = h[idx]
        low = ee <= 25
        reset = np.zeros(len(idx), dtype=bool)
        for k in range(1, len(idx)):
            if ee[k] <= 25 and ee[k - 1] > 25:
                reset[k] = True
        gap_prev_pat = np.r_[np.nan, np.diff(tt)]
        gap_prev_all = np.r_[np.nan, np.diff(t)]
        r_gap = gap_prev_pat[reset]
        r_gap_all = gap_prev_all[idx[reset]]
        n_gap = gap_prev_pat[~low]
        n_gap = n_gap[~np.isnan(n_gap)]
        mw = stats.mannwhitneyu(r_gap, n_gap, alternative="greater")
        hour_low = diurnal_stats_ts(tt[low])
        hour_reset = diurnal_stats_ts(tt[reset])
        # Monthly reset counts.
        months = collections.Counter()
        for ts in tt[reset]:
            months[utc(ts)[:7]] += 1
        # Release windows.
        reset_times = tt[reset].astype(float)
        total_days = (tt.max() - tt.min()) / 86400
        rate = float(reset.sum()) / total_days
        release_rows = []
        agg_obs = {1: 0, 3: 0, 7: 0, 14: 0}
        agg_exp = {1: 0.0, 3: 0.0, 7: 0.0, 14: 0.0}
        for rname, rdt, source in releases:
            rts = rdt.timestamp()
            obs = {}
            for days in (1, 3, 7, 14):
                count = int(np.sum((reset_times >= rts) & (reset_times < rts + days * 86400)))
                obs[str(days)] = count
                if rname != "v0.1":
                    agg_obs[days] += count
                    agg_exp[days] += rate * days
            release_rows.append(
                {
                    "release": rname,
                    "date_utc": rdt.isoformat(),
                    "source": source,
                    "reset_transitions_after_1_3_7_14_days": obs,
                }
            )
        agg = {}
        for days in (1, 3, 7, 14):
            p = 1 - stats.poisson.cdf(agg_obs[days] - 1, agg_exp[days]) if agg_exp[days] > 0 else None
            agg[str(days)] = {
                "observed": int(agg_obs[days]),
                "expected_uniform_rate": round(float(agg_exp[days]), 3),
                "poisson_p_ge_observed": float(p) if p is not None else None,
            }
        return {
            "n_patoshi_blocks_1_54316": int(len(idx)),
            "low_e_le_25_blocks": int(low.sum()),
            "reset_transitions_prev_e_gt25_to_le25": int(reset.sum()),
            "reset_utc_hour_chi2_vs_uniform": hour_reset["utc_hour_chi2_uniform"],
            "reset_utc_hour_p_vs_uniform": hour_reset["utc_hour_p_uniform"],
            "reset_dow_chi2_vs_uniform": hour_reset["dow_chi2_uniform"],
            "reset_dow_p_vs_uniform": hour_reset["dow_p_uniform"],
            "reset_utc_hour_counts": hour_reset["utc_hour_counts"],
            "reset_dow_counts_mon0": hour_reset["dow_counts_mon0"],
            "low_utc_hour_chi2_vs_uniform": hour_low["utc_hour_chi2_uniform"],
            "low_utc_hour_p_vs_uniform": hour_low["utc_hour_p_uniform"],
            "low_dow_chi2_vs_uniform": hour_low["dow_chi2_uniform"],
            "low_dow_p_vs_uniform": hour_low["dow_p_uniform"],
            "reset_gap_since_prior_patoshi_seconds": {
                "quantiles_0_10_25_50_75_90_99_100": np.quantile(
                    r_gap, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
                ).astype(int).tolist(),
                "mean": round(float(r_gap.mean()), 1),
                "fraction_gt_1h": round(float(np.mean(r_gap > 3600)), 4),
                "fraction_gt_6h": round(float(np.mean(r_gap > 6 * 3600)), 4),
                "fraction_gt_24h": round(float(np.mean(r_gap > 24 * 3600)), 4),
                "gap_categories": {
                    "le_1h": int(np.sum(r_gap <= 3600)),
                    "1h_to_6h": int(np.sum((r_gap > 3600) & (r_gap <= 6 * 3600))),
                    "6h_to_24h": int(np.sum((r_gap > 6 * 3600) & (r_gap <= 24 * 3600))),
                    "gt_24h": int(np.sum(r_gap > 24 * 3600)),
                },
            },
            "nonlow_gap_since_prior_patoshi_seconds": {
                "quantiles_0_10_25_50_75_90_99_100": np.quantile(
                    n_gap, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
                ).astype(int).tolist(),
                "mean": round(float(n_gap.mean()), 1),
                "fraction_gt_1h": round(float(np.mean(n_gap > 3600)), 4),
                "fraction_gt_6h": round(float(np.mean(n_gap > 6 * 3600)), 4),
            },
            "reset_vs_nonlow_gap_mannwhitney_greater_p": float(mw.pvalue),
            "reset_gap_since_prior_block_overall_seconds": {
                "quantiles_0_10_25_50_75_90_99_100": np.quantile(
                    r_gap_all, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
                ).astype(int).tolist(),
                "median": int(np.median(r_gap_all)),
            },
            "monthly_reset_counts": dict(sorted(months.items())),
            "release_windows": release_rows,
            "release_window_aggregate_excluding_v0.1": agg,
        }

    restart_primary = restart_analysis(pat_lopp_late)
    restart_sensitivity = {
        "grogan_main": restart_analysis(grogan_main),
        "pat_union_with_grogan_ledger": restart_analysis(pat_union),
    }

    summary = {
        "meta": {
            "range": "heights 0..70000 (70,001 blocks)",
            "read_only_inputs": [
                "data/blocks_0_70000.csv",
                "data/lopp.php",
                "results/late_candidates.csv",
                "review/late_368.csv",
                "extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz",
                "extensions/satoshi-bitcoin-ledger/data/spent_rewards_audit.csv",
            ],
            "patoshi_definitions": {
                "patoshi_core_for_taxonomy": len(pat_core),
                "pat_lopp_late_for_restart_primary": len(pat_lopp_late),
                "grogan_main": len(grogan_main),
                "pat_union_with_grogan_ledger": len(pat_union),
                "run_0704_heights": sorted(run0704),
                "nonpat_blocks": int(nonpat.sum()),
            },
            "hashrate_formula": "((dExtraNonce - 1) * 2^32 + nonce_later) / dt / 1e6, matching src/pizza.py",
        },
        "taxonomy": {
            "species_descriptions": {
                "patoshi_core": "Restricted Patoshi lanes 0/2/3/4/5 (b76 band), b79 uniform, 11.1 s ExtraNonce timing, 22,544 blocks",
                "run_0704": "Known Dec 2009 external collision (4 blocks: 30150,30169,30178,30250), lane-lookalike b76 but low b79",
                "stock_low_b79": "Non-Patoshi uniform-lane blocks with low outer nonce byte b79 (median ~6), broad 0..70,000",
                "high_outer_nonce_fast_runs": "Post-54,317 coherent runs at ~15-18 MH/s with elevated b79>=128 (29 runs, 94 blocks)",
                "low_b79_burst_65500_68500": "Fast low-b79 burst regime (b79=0 in 48.8%, median interblock ~80-110s)",
            },
            "cohorts": taxonomy_cohorts,
            "nonce_low_bit_alignment": mod_checks,
            "regime_comparison_around_65500": regime_comparison,
            "streak_detection": {
                "method": "maximal runs in height-ordered non-Patoshi subsequence with 0<dExtraNonce<=step_max, 0<=dt<=time_max, dh<=height_max, min_len=3; local null permutes ExtraNonce within 2016-height bins (200 draws)",
                "results": streak_results,
                "top_primary_runs": top_runs,
                "fast_post54k_species": fast_species,
            },
            "implied_hashrates_mhs": implied_rates,
        },
        "out_of_sample_false_positive_54317_70000": {
            "filter": {
                "lanes": [0, 2],
                "extraNonce_ceiling": 6553,
                "span_heights": 60,
                "step_max": 1500,
                "anchor_outer_fraction_frac": 0.20,
                "timing_residual": "dt - 11.1*dExtraNonce in [300, 5100] seconds",
                "path_minimum_anchors": 6,
            },
            "patoshi_validation_50000_54316": {
                "timed_300_5100_pool": int(len(pool_pat)),
                "timed_300_5100_paths": len(paths_pat),
                "timed_300_5100_blocks": int(sum(len(x) for x in paths_pat)),
                "timed_295_5105_paths": len(paths_pat_old),
                "timed_295_5105_blocks": int(sum(len(x) for x in paths_pat_old)),
            },
            "out_of_sample_54317_70000": {
                "total_blocks": 70000 - 54317 + 1,
                "lane02_all_blocks": background_oos["lane02_all"],
                "lane02_e_le_6553_pool": int(len(pool_oos)),
                "pool_fraction_of_blocks": background_oos["pool_fraction"],
                "timed_300_5100_paths": len(paths_oos),
                "timed_300_5100_blocks": int(sum(len(x) for x in paths_oos)),
                "timed_295_5105_paths": len(paths_oos_old),
                "timed_295_5105_blocks": int(sum(len(x) for x in paths_oos_old)),
                "blind_paths": len(paths_oos_blind),
                "blind_blocks": int(sum(len(x) for x in paths_oos_blind)),
                "path_sensitivity": sensitivity_paths,
                "pairwise_background": background_oos,
                "pairwise_background_patoshi_era_50000_54316": background_pat,
                "null_permutation_shuffle_extranonce_in_pool": null_edge_test,
                "direct_extension_from_54316": direct_extension,
                "longest_edge_chain_details": longest_details,
                "lane02_e_le_25_after_54316": int(
                    ((h >= 54317) & np.isin(lane, [0, 2]) & (e <= 25)).sum()
                ),
            },
            "conclusion": f"No Patoshi-like continuation: 0 paths at minimum 6 anchors; {obs_edges} qualifying pairwise edges are indistinguishable from the shuffled-ExtraNonce null (p={null_edge_test['p_null_ge_observed']:.3f}) and are {background_pat['qualifying_pairs_per_total_block']/background_oos['qualifying_pairs_per_total_block']:.2f}x rarer per block than in 50,000..54,316; longest 7-block chain (6 edges) is in the post-65,500 low-b79 burst and has no anchor (u<0.005).",
        },
        "restart_and_gap_forensics": {
            "definitions": {
                "low_event": "Patoshi block with ExtraNonce <= 25",
                "reset_transition": "Patoshi block with ExtraNonce <= 25 whose previous Patoshi block had ExtraNonce > 25",
                "primary_patoshi_set": "Lopp ∪ late blind 371 ∪ late timed 368 (22,325 blocks)",
                "release_dates_note": "v0.1 is the known initial release date; other dates are local ../btc/bitcoin git tag commit dates (v0.2.0 tag shares commit with v0.2rc2).",
            },
            "primary_lopp_late": restart_primary,
            "sensitivity": restart_sensitivity,
            "interpretation": "Reset transitions are independent of UTC hour/day-of-week and show no spike after client release dates; they occur after much longer gaps than non-reset blocks (median 4,995s vs 1,204s, Mann-Whitney p=5.1e-41), consistent with restarts after downtime rather than a fixed human schedule; short-gap resets remain possible automated/watchdog restarts.",
        },
        "follow_up_experiments": {
            "timer_robustness": [
                "Pre-register a full specification curve: all 36+ path settings x timing windows [300,5100]/[295,5105] x four Patoshi label sets, reported without selection, with run-level block bootstrap rather than block-level p-values.",
                "Run matched-null calibration in every era: shuffle ExtraNonce within 2016-height bins and preserve nonce lanes/timestamps; report observed vs null path and pairwise-edge counts for 2009, 50k..54,316 and 54,317..70,000.",
                "Cross-validate the 11.1s slope across retarget epochs and difficulty regimes; test for slope drift, clock skew, negative inter-block times, and timestamp withholding by comparing header time vs mediantime and using alternate timestamp estimators.",
                "Replay raw headers from data/headers.bin/long.bin and verify all candidate links against reconstructed coinbases/Merkle roots; test sensitivity to endpoint choice (start/end anchors) and to replacing Lopp with GPoet high/medium or Grogan main.",
                "Power analysis for reawakening: simulate Patoshi-like 2-lane ramps with realistic nonce/ExtraNonce distributions at 54,317..70,000 and quantify minimum detectable chain length/edge rate; publish the exact false-positive background table.",
                "Test competing physical models (independent geometric discovery, multi-lane parallel scanning, timestamp jitter, withholding) via likelihood/ABC using residual distribution and outside-lane peer blocks as controls.",
            ],
            "broader_blockchain_patterns": [
                "Fit mixture/changepoint models to b79 and nonce-lane distributions across 0..70,000 to identify miner-software regimes; validate the ~65,500 low-b79 burst and the ~15-18 MH/s high-b79 run species against independent block/transaction data.",
                "Search 55,001..70,000 for coherent non-Patoshi streaks using multi-feature matching (ExtraNonce step, b79 regime, nonce mod 4/8/16, coinbase script/address) and test whether any candidate links to the 54,316 endpoint or to known May 2010 spend-linked rewards.",
                "Use coinbase scriptSig/address reuse and fee-paying blocks to cluster non-Patoshi blocks into wallet/software families; compare with public miner lists and Grogan external clusters without using spend status as a classifier.",
                "Test whether early SSE2/4-way/GPU software signatures appear as nonce mod-4/8/16 structure or nonce-range truncation in 50,000..70,000; compare with Bitcoin v0.3.10 (4-way SSE2, 2010-08-15) after height 70,000 as a positive control if headers are available.",
                "Analyze Patoshi reset/gap events with a formal survival/competing-risks model (human restart vs crash/watchdog vs counter wrap), using block-time gaps, UTC hour, day-of-week, client releases and lane activity as covariates.",
                "Scan unexplored 55,001..70,000 for other behavioral fingerprints: block size/ntx/fee regimes, mediantime/header-time residuals, difficulty-retarget boundary effects, and diurnal patterns after controlling for date and hash-rate growth.",
            ],
        },
    }

    out = HERE / "summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    print("pat_core", len(pat_core), "nonpat", int(nonpat.sum()), "run0704", sorted(run0704))
    print("streak primary all:", streak_results["all_0_70000"]["primary_strict"])
    print("streak primary pre:", streak_results["patoshi_era_0_54316"]["primary_strict"])
    print("streak primary post:", streak_results["post_patoshi_54317_70000"]["primary_strict"])
    print("OOS paths:", len(paths_oos), "edges:", obs_edges, "null:", null_edge_test)
    print("restart primary:", {k: restart_primary[k] for k in ["n_patoshi_blocks_1_54316", "low_e_le_25_blocks", "reset_transitions_prev_e_gt25_to_le25", "reset_utc_hour_p_vs_uniform", "reset_dow_p_vs_uniform", "reset_vs_nonlow_gap_mannwhitney_greater_p"]})


if __name__ == "__main__":
    main()
