#!/usr/bin/env python3
"""
Verification & Statistical Analysis Suite for the Colab CUDA SHA-256d Experiments.
Pure Python 3.12 stdlib. Strictly read-only on data/, results/, review/, src/.

Modes:
  --verify-pilot <results.jsonl>
      Verifies all 298 pilot records exist, zero duplicates, metadata matches plan,
      every cand_n_be is in-range and satisfies sha256d(prefix76 + pack('>I', n_be))[28:32] == 0,
      filters to exact D1 target (<= 0xFFFF << 208), and asserts 16/16 exact match
      against canaries_ground_truth.json. Exits non-zero on ANY failure.

  --analyze-full <results.jsonl>
      Verifies all 5,647 / 5,647 records against gpu_tasks_plan.csv,
      writes gpu_witnesses.csv (re-verified <= D1 witnesses with 80-byte header hex
      and 32-byte big-endian block hash hex), and writes gpu_suite_results.json
      with exact statistics and p-values for all 6 experiments + canaries.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLAN_PATH = HERE / "gpu_tasks_plan.csv"
CANARY_PATH = HERE / "canaries_ground_truth.json"
FROZEN_SHA_PATH = HERE / "plans_frozen.sha256"
WITNESS_OUT = HERE / "gpu_witnesses.csv"
RESULTS_OUT = HERE / "gpu_suite_results.json"
BLOCKS_CSV = ROOT / "data" / "blocks_0_70000.csv"

W_LANE = 163_840_000
FIVE_LANES = {0, 2, 3, 4, 5}
D1_TARGET = 0xFFFF << 208
# Exact probability that a uniform 256-bit digest <= D1_TARGET: (D1_TARGET + 1) / 2^256
P_D1_EXACT = (D1_TARGET + 1) / (1 << 256)


def sha256d(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def bswap32(x: int) -> int:
    return int.from_bytes(int(x).to_bytes(4, "big"), "little")


def verify_frozen_manifests() -> None:
    if not FROZEN_SHA_PATH.exists():
        raise SystemExit(f"FATAL: missing {FROZEN_SHA_PATH}")
    for line in FROZEN_SHA_PATH.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        expected_hex, fname = line.split(None, 1)
        fpath = HERE / fname.strip()
        actual_hex = hashlib.sha256(fpath.read_bytes()).hexdigest()
        if actual_hex != expected_hex:
            raise SystemExit(
                f"FATAL: frozen manifest mismatch for {fname}: expected {expected_hex}, got {actual_hex}"
            )


def load_plan() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    with PLAN_PATH.open() as f:
        for r in csv.DictReader(f):
            rec = {
                "task_id": r["task_id"],
                "exp": r["exp"],
                "pilot": int(r["pilot"]),
                "height": int(r["height"]),
                "cohort": r["cohort"],
                "prefix76_hex": r["prefix76_hex"],
                "prefix76": bytes.fromhex(r["prefix76_hex"]),
                "scan_mode": r["scan_mode"],
                "range_lo": int(r["range_lo"]),
                "range_hi": int(r["range_hi"]),
                "n_hashes": int(r["range_hi"]) - int(r["range_lo"]),
            }
            assert len(rec["prefix76"]) == 76
            assert rec["n_hashes"] > 0
            rows.append(rec)
            if rec["task_id"] in by_id:
                raise SystemExit(f"FATAL: duplicate task_id in plan: {rec['task_id']}")
            by_id[rec["task_id"]] = rec
    return rows, by_id


def check_nonce_in_range(task: dict[str, Any], n_be: int) -> bool:
    if not (0 <= n_be <= 0xFFFFFFFF):
        return False
    mode = task["scan_mode"]
    lo = task["range_lo"]
    hi = task["range_hi"]
    if mode == "BE_5LANES":
        lane = n_be // W_LANE
        if lane not in FIVE_LANES:
            return False
        rem = n_be % W_LANE
        slot = 0 if lane == 0 else (lane - 1)
        x = slot * W_LANE + rem
        return lo <= x < hi
    elif mode == "BE_5CONTIG":
        return lo <= n_be < hi
    elif mode == "LE_RANGE":
        n_le = bswap32(n_be)
        return lo <= n_le < hi
    else:
        raise ValueError(f"Unknown scan_mode: {mode}")


def load_and_verify_jsonl(
    jsonl_path: Path, plan_by_id: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    """
    Parse results.jsonl strictly:
      - Every non-empty line must be valid JSON
      - Zero duplicate task_ids
      - Every task_id must exist in gpu_tasks_plan.csv with matching metadata
      - Every cand_n_be must be in-range and have sha256d(prefix76 + pack('>I', n_be))[28:32] == b'\\x00'*4
      - Filters cand_n_be into exact D1 hits (int.from_bytes(digest, 'little') <= D1_TARGET)
    Returns (verified_records_by_tid, witnesses_list, stats_dict).
    """
    if not jsonl_path.exists():
        raise SystemExit(f"FATAL: results file does not exist: {jsonl_path}")

    verified: dict[str, dict[str, Any]] = {}
    witnesses: list[dict[str, Any]] = []
    total_cand = 0
    total_d1 = 0
    near_miss_high32_zero_above_d1 = 0

    with jsonl_path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"FATAL: JSON parse error at line {line_no}: {exc}") from exc

            tid = obj.get("task_id")
            if not isinstance(tid, str) or tid not in plan_by_id:
                raise SystemExit(f"FATAL: unknown or missing task_id at line {line_no}: {tid!r}")
            if tid in verified:
                raise SystemExit(f"FATAL: duplicate task_id {tid} at line {line_no}")

            task = plan_by_id[tid]
            for fld in ("exp", "height", "cohort", "scan_mode"):
                if obj.get(fld) != task[fld]:
                    raise SystemExit(
                        f"FATAL: metadata mismatch on {tid} field {fld}: "
                        f"got {obj.get(fld)!r}, expected {task[fld]!r}"
                    )

            cands = obj.get("cand_n_be")
            if not isinstance(cands, list):
                raise SystemExit(f"FATAL: cand_n_be is not a list on {tid}")

            # Deduplicate candidate list if ever repeated, though GPU atomic hits on distinct threads shouldn't repeat
            if len(cands) != len(set(cands)):
                raise SystemExit(f"FATAL: duplicate candidate nonce inside {tid}: {cands}")

            d1_hits: list[int] = []
            p76 = task["prefix76"]
            for n_be in cands:
                if not isinstance(n_be, int):
                    raise SystemExit(f"FATAL: non-int candidate nonce on {tid}: {n_be!r}")
                if not check_nonce_in_range(task, n_be):
                    raise SystemExit(
                        f"FATAL: candidate nonce {n_be} out of scan range for {tid} ({task['scan_mode']} [{task['range_lo']}, {task['range_hi']}))"
                    )
                total_cand += 1
                hdr80 = p76 + struct.pack(">I", n_be)
                digest = sha256d(hdr80)
                if digest[28:32] != b"\x00\x00\x00\x00":
                    raise SystemExit(
                        f"FATAL: INVALID candidate nonce {n_be} on {tid}: digest[28:32]={digest[28:32].hex()}"
                    )
                if int.from_bytes(digest, "little") <= D1_TARGET:
                    total_d1 += 1
                    d1_hits.append(n_be)
                    witnesses.append(
                        {
                            "task_id": tid,
                            "exp": task["exp"],
                            "height": task["height"],
                            "cohort": task["cohort"],
                            "scan_mode": task["scan_mode"],
                            "n_be": n_be,
                            "n_le": bswap32(n_be),
                            "lane": n_be // W_LANE,
                            "hdr80_hex": hdr80.hex(),
                            "block_hash_be_hex": digest[::-1].hex(),
                        }
                    )
                else:
                    near_miss_high32_zero_above_d1 += 1

            d1_hits.sort()
            verified[tid] = {
                "task_id": tid,
                "exp": task["exp"],
                "pilot": task["pilot"],
                "height": task["height"],
                "cohort": task["cohort"],
                "scan_mode": task["scan_mode"],
                "n_hashes": task["n_hashes"],
                "cand_n_be": sorted(cands),
                "d1_n_be": d1_hits,
                "n_d1": len(d1_hits),
            }

    stats = {
        "n_records": len(verified),
        "total_cand_high32_zero": total_cand,
        "total_d1_exact": total_d1,
        "near_miss_high32_zero_above_d1": near_miss_high32_zero_above_d1,
    }
    return verified, witnesses, stats


# ---------------------------------------------------------------------------
# Pure Python Exact Statistical Functions (Poisson, Binomial, McNemar, Fisher)
# ---------------------------------------------------------------------------


def log_poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0.0:
        return 0.0 if k == 0 else -math.inf
    return k * math.log(lam) - lam - math.lgamma(k + 1)


def poisson_sf(k: int, lam: float) -> float:
    """Exact P(Pois(lam) >= k)."""
    if k <= 0:
        return 1.0
    if lam <= 0.0:
        return 0.0
    # If k <= lam, compute 1 - CDF(k-1) to stay precise; else sum upper tail directly
    if k <= lam + 1.0:
        cdf = sum(math.exp(log_poisson_pmf(i, lam)) for i in range(k))
        return max(0.0, min(1.0, 1.0 - cdf))
    # Upper tail summation until negligible
    lp = log_poisson_pmf(k, lam)
    if lp < -745.0:
        # Still compute log-space upper bound safely using ratio series
        # P(X>=k) = pmf(k) * (1 + lam/(k+1) + lam^2/((k+1)(k+2)) + ...)
        # Underflows IEEE 754 float64 cleanly to 0.0; return 0.0 and also provide log10_p
        return 0.0
    term = math.exp(lp)
    s = term
    i = k
    while term > s * 1e-15 and i < k + 100000:
        i += 1
        term *= lam / i
        s += term
    return min(1.0, s)


def poisson_sf_log10(k: int, lam: float) -> float:
    """log10(P(Pois(lam) >= k)) — never underflows even for p = 1e-500."""
    if k <= 0:
        return 0.0
    if lam <= 0.0:
        return -math.inf
    p = poisson_sf(k, lam)
    if p > 1e-300:
        return math.log10(p)
    # Log-sum-exp of upper tail
    lp0 = log_poisson_pmf(k, lam)
    ratio_sum = 1.0
    term = 1.0
    i = k
    while term > 1e-15 and i < k + 100000:
        i += 1
        term *= lam / i
        ratio_sum += term
    return (lp0 + math.log(ratio_sum)) / math.log(10.0)


def poisson_two_sided_p(k: int, lam: float) -> float:
    """Exact two-sided Poisson p-value (sum of probs <= pmf(k))."""
    if lam <= 0.0:
        return 1.0 if k == 0 else 0.0
    p_obs = log_poisson_pmf(k, lam)
    # Sum upper and lower tails where pmf <= pmf(k) + 1e-12
    mode = int(lam)
    if k == mode:
        return 1.0
    if k > mode:
        p_upper = poisson_sf(k, lam)
        # Find lower tail j <= mode with log_pmf(j) <= p_obs + 1e-12
        p_lower = 0.0
        for j in range(0, mode + 1):
            lp = log_poisson_pmf(j, lam)
            if lp <= p_obs + 1e-12:
                p_lower += math.exp(lp) if lp > -745.0 else 0.0
        return min(1.0, p_upper + p_lower)
    else:
        p_lower = sum(math.exp(log_poisson_pmf(j, lam)) for j in range(0, k + 1))
        # Find first j > mode where log_pmf(j) <= p_obs + 1e-12
        j = mode + 1
        while j < mode + 100000 and log_poisson_pmf(j, lam) > p_obs + 1e-12:
            j += 1
        p_upper = poisson_sf(j, lam)
        return min(1.0, p_lower + p_upper)


def log_binom_pmf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 0.0 if k == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if k == n else -math.inf
    return (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        + k * math.log(p)
        + (n - k) * math.log(1.0 - p)
    )


def binom_sf(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) >= k)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    s = 0.0
    for i in range(k, n + 1):
        lp = log_binom_pmf(i, n, p)
        if lp > -745.0:
            s += math.exp(lp)
    return min(1.0, s)


def binom_two_sided_p(k: int, n: int, p: float = 0.5) -> float:
    """Exact two-sided binomial p-value."""
    if n == 0:
        return 1.0
    if p == 0.5:
        tail = min(k, n - k)
        return min(1.0, 2.0 * binom_sf(n - tail, n, 0.5))
    lp_obs = log_binom_pmf(k, n, p)
    s = 0.0
    for i in range(0, n + 1):
        lp = log_binom_pmf(i, n, p)
        if lp <= lp_obs + 1e-12 and lp > -745.0:
            s += math.exp(lp)
    return min(1.0, s)


def poisson_rate_ratio_test(k1: int, h1: int, k2: int, h2: int) -> dict[str, Any]:
    """
    Exact conditional test comparing two Poisson counts k1 (exposure h1) vs k2 (exposure h2).
    Under H0 (equal rate per hash), k1 | (k1 + k2) ~ Bin(k1 + k2, h1 / (h1 + h2)).
    """
    tot = k1 + k2
    p0 = h1 / (h1 + h2) if (h1 + h2) > 0 else 0.5
    p_one = binom_sf(k1, tot, p0) if tot > 0 else 1.0
    p_two = binom_two_sided_p(k1, tot, p0) if tot > 0 else 1.0
    rate1 = k1 / (h1 * P_D1_EXACT) if h1 > 0 else 0.0
    rate2 = k2 / (h2 * P_D1_EXACT) if h2 > 0 else 0.0
    rr = (rate1 / rate2) if rate2 > 0 else (math.inf if rate1 > 0 else 1.0)
    return {
        "k1": k1,
        "k2": k2,
        "expected_ratio_null": p0 / (1.0 - p0) if p0 < 1.0 else math.inf,
        "rate1_vs_null": round(rate1, 4),
        "rate2_vs_null": round(rate2, 4),
        "rate_ratio_1_over_2": None if math.isinf(rr) else round(rr, 4),
        "p_one_sided_k1_gt_k2": p_one,
        "p_two_sided": p_two,
    }


def mcnemar_exact(b_10: int, c_01: int) -> dict[str, Any]:
    """Exact paired McNemar test on discordant pairs (arm1=1,arm2=0) vs (arm1=0,arm2=1)."""
    n = b_10 + c_01
    return {
        "only_arm1": b_10,
        "only_arm2": c_01,
        "p_one_sided_arm1_gt_arm2": binom_sf(b_10, n, 0.5) if n > 0 else 1.0,
        "p_two_sided": binom_two_sided_p(b_10, n, 0.5) if n > 0 else 1.0,
    }


def fisher_exact_2x2(a: int, b: int, c: int, d: int) -> dict[str, Any]:
    """Exact Fisher test for 2x2 table [[a, b], [c, d]]."""
    r1 = a + b
    r2 = c + d
    c1 = a + c
    n = r1 + r2

    def log_hg(x: int) -> float:
        return (
            math.lgamma(r1 + 1)
            - math.lgamma(x + 1)
            - math.lgamma(r1 - x + 1)
            + math.lgamma(r2 + 1)
            - math.lgamma(c1 - x + 1)
            - math.lgamma(r2 - (c1 - x) + 1)
            - (math.lgamma(n + 1) - math.lgamma(c1 + 1) - math.lgamma(n - c1 + 1))
        )

    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    lp_obs = log_hg(a)
    p_two = 0.0
    p_ge = 0.0
    p_le = 0.0
    for x in range(lo, hi + 1):
        lp = log_hg(x)
        pr = math.exp(lp) if lp > -745.0 else 0.0
        if lp <= lp_obs + 1e-12:
            p_two += pr
        if x >= a:
            p_ge += pr
        if x <= a:
            p_le += pr
    odds_ratio = (a * d) / (b * c) if (b * c) > 0 else (math.inf if (a * d) > 0 else 1.0)
    return {
        "table": [[a, b], [c, d]],
        "odds_ratio": None if math.isinf(odds_ratio) else round(odds_ratio, 4),
        "p_greater": min(1.0, p_ge),
        "p_less": min(1.0, p_le),
        "p_two_sided": min(1.0, p_two),
    }


def cohort_summary(recs: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(recs)
    tot_hashes = sum(r["n_hashes"] for r in recs)
    tot_hits = sum(r["n_d1"] for r in recs)
    hit_prefixes = sum(1 for r in recs if r["n_d1"] > 0)
    e_hits = tot_hashes * P_D1_EXACT
    e_prefixes = sum(1.0 - math.exp(-r["n_hashes"] * P_D1_EXACT) for r in recs)
    lane_counts = Counter()
    for r in recs:
        for nb in r["d1_n_be"]:
            lane_counts[nb // W_LANE] += 1
    return {
        "n_prefixes": n,
        "total_hashes": tot_hashes,
        "d1_hits": tot_hits,
        "hit_prefixes": hit_prefixes,
        "hit_prefix_rate": round(hit_prefixes / n, 5) if n else 0.0,
        "expected_null_hits": round(e_hits, 4),
        "expected_null_hit_prefixes": round(e_prefixes, 4),
        "ratio_obs_over_null": round(tot_hits / e_hits, 4) if e_hits > 0 else None,
        "excess_hits_over_null": round(tot_hits - e_hits, 4),
        "poisson_p_upper": poisson_sf(tot_hits, e_hits),
        "poisson_log10_p_upper": round(poisson_sf_log10(tot_hits, e_hits), 3),
        "poisson_p_two_sided": poisson_two_sided_p(tot_hits, e_hits),
        "lane_counts": {str(k): v for k, v in sorted(lane_counts.items())},
    }


def verify_canaries(
    verified: dict[str, dict[str, Any]], truth: dict[str, list[int]]
) -> dict[str, Any]:
    mismatches = []
    matched = 0
    for tid, expected_hits in truth.items():
        if tid not in verified:
            mismatches.append({"task_id": tid, "error": "MISSING_IN_RESULTS"})
            continue
        got_hits = sorted(verified[tid]["d1_n_be"])
        exp_sorted = sorted(int(x) for x in expected_hits)
        if got_hits != exp_sorted:
            mismatches.append(
                {"task_id": tid, "expected": exp_sorted, "got": got_hits}
            )
        else:
            matched += 1
    return {
        "total_canaries": len(truth),
        "matched": matched,
        "passed": len(mismatches) == 0 and matched == len(truth),
        "mismatches": mismatches,
    }


def run_verify_pilot(results_path: Path) -> None:
    verify_frozen_manifests()
    plan_rows, plan_by_id = load_plan()
    truth = json.loads(CANARY_PATH.read_text())
    pilot_ids = {r["task_id"] for r in plan_rows if r["pilot"] == 1}

    verified, _witnesses, stats = load_and_verify_jsonl(results_path, plan_by_id)

    missing_pilot = sorted(pilot_ids - set(verified.keys()))
    if missing_pilot:
        raise SystemExit(
            f"FATAL: missing {len(missing_pilot)}/{len(pilot_ids)} pilot tasks! First 5: {missing_pilot[:5]}"
        )

    canary_res = verify_canaries(verified, truth)
    if not canary_res["passed"]:
        print(json.dumps(canary_res, indent=2), file=sys.stderr)
        raise SystemExit(
            f"FATAL: CANARY MISMATCH ({canary_res['matched']}/{canary_res['total_canaries']})!"
        )

    pilot_recs = [verified[tid] for tid in sorted(pilot_ids)]
    non_canary_pilot = [r for r in pilot_recs if r["exp"] != "CANARY"]

    summary = {
        "mode": "verify-pilot",
        "results_file": str(results_path),
        "pilot_required": len(pilot_ids),
        "pilot_verified": len(pilot_ids),
        "total_records_in_file": stats["n_records"],
        "total_cand_high32_zero": stats["total_cand_high32_zero"],
        "total_d1_exact": stats["total_d1_exact"],
        "near_miss_above_d1": stats["near_miss_high32_zero_above_d1"],
        "canaries": canary_res,
        "non_canary_pilot_summary": cohort_summary(non_canary_pilot),
    }
    print(json.dumps(summary, indent=2))
    print(
        f"[PILOT PASS] {len(pilot_ids)}/{len(pilot_ids)} pilot tasks verified, "
        f"{canary_res['matched']}/{canary_res['total_canaries']} canaries EXACT MATCH, "
        f"{stats['total_d1_exact']} exact D1 hits verified via hashlib.sha256."
    )


def paired_arm_analysis(
    recs_by_cohort: dict[str, list[dict[str, Any]]], c1: str, c2: str
) -> dict[str, Any]:
    r1 = recs_by_cohort[c1]
    r2 = recs_by_cohort[c2]
    m1 = {r["height"]: r for r in r1}
    m2 = {r["height"]: r for r in r2}
    shared_h = sorted(set(m1.keys()) & set(m2.keys()))
    b_10 = sum(1 for h in shared_h if m1[h]["n_d1"] > 0 and m2[h]["n_d1"] == 0)
    c_01 = sum(1 for h in shared_h if m1[h]["n_d1"] == 0 and m2[h]["n_d1"] > 0)
    both = sum(1 for h in shared_h if m1[h]["n_d1"] > 0 and m2[h]["n_d1"] > 0)
    neither = sum(1 for h in shared_h if m1[h]["n_d1"] == 0 and m2[h]["n_d1"] == 0)
    return {
        "arm1": c1,
        "arm2": c2,
        "n_paired_heights": len(shared_h),
        "both_hit": both,
        "neither_hit": neither,
        "mcnemar": mcnemar_exact(b_10, c_01),
        "poisson_rate_ratio": poisson_rate_ratio_test(
            sum(r["n_d1"] for r in r1),
            sum(r["n_hashes"] for r in r1),
            sum(r["n_d1"] for r in r2),
            sum(r["n_hashes"] for r in r2),
        ),
    }


def load_real_winner_nonces() -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = {}
    if not BLOCKS_CSV.exists():
        return out
    with BLOCKS_CSV.open() as f:
        for r in csv.DictReader(f):
            h = int(r["height"])
            if h > 33000:
                break
            n_le = int(r["nonce"])
            n_be = int.from_bytes(n_le.to_bytes(4, "little"), "big")
            out[h] = {
                "n_le": n_le,
                "n_be": n_be,
                "lane": n_be // W_LANE,
                "rem": n_be % W_LANE,
            }
    return out


def run_analyze_full(results_path: Path) -> None:
    verify_frozen_manifests()
    plan_rows, plan_by_id = load_plan()
    truth = json.loads(CANARY_PATH.read_text())

    verified, witnesses, stats = load_and_verify_jsonl(results_path, plan_by_id)

    expected_ids = set(plan_by_id.keys())
    got_ids = set(verified.keys())
    missing = sorted(expected_ids - got_ids)
    extra = sorted(got_ids - expected_ids)
    if missing or extra:
        raise SystemExit(
            f"FATAL: task_id set mismatch! missing={len(missing)} (first 5: {missing[:5]}), "
            f"extra={len(extra)} (first 5: {extra[:5]})"
        )

    canary_res = verify_canaries(verified, truth)
    if not canary_res["passed"]:
        print(json.dumps(canary_res, indent=2), file=sys.stderr)
        raise SystemExit("FATAL: CANARY MISMATCH in full run!")

    # Write gpu_witnesses.csv sorted deterministically by (plan order, n_be)
    plan_order = {r["task_id"]: idx for idx, r in enumerate(plan_rows)}
    witnesses.sort(key=lambda w: (plan_order[w["task_id"]], w["n_be"]))
    wit_fields = [
        "task_id",
        "exp",
        "height",
        "cohort",
        "scan_mode",
        "n_be",
        "n_le",
        "lane",
        "hdr80_hex",
        "block_hash_be_hex",
    ]
    tmp_wit = WITNESS_OUT.with_suffix(".csv.tmp")
    with tmp_wit.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=wit_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(witnesses)
    tmp_wit.replace(WITNESS_OUT)

    # Group verified records by exp and (exp, cohort)
    by_exp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_exp_cohort: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for r in plan_rows:
        vr = verified[r["task_id"]]
        by_exp[vr["exp"]].append(vr)
        by_exp_cohort[vr["exp"]][vr["cohort"]].append(vr)

    experiments: dict[str, Any] = {}

    # 0. CANARY
    experiments["CANARY"] = {
        "verification": canary_res,
        "cohorts": {c: cohort_summary(rs) for c, rs in sorted(by_exp_cohort["CANARY"].items())},
    }

    # 1. P1_MULTITX
    p1c = by_exp_cohort["P1_MULTITX"]
    p1_hit_heights = {
        c: sorted(r["height"] for r in rs if r["n_d1"] > 0) for c, rs in sorted(p1c.items())
    }
    experiments["P1_MULTITX"] = {
        "cohorts": {c: cohort_summary(rs) for c, rs in sorted(p1c.items())},
        "comparisons": {
            "with_tx_m11_vs_with_tx_p11": paired_arm_analysis(p1c, "with_tx_m11", "with_tx_p11"),
            "with_tx_m11_vs_without_tx_m11": paired_arm_analysis(p1c, "with_tx_m11", "without_tx_m11"),
            "with_tx_m12_vs_with_tx_p11": paired_arm_analysis(p1c, "with_tx_m12", "with_tx_p11"),
            "without_tx_m11_vs_without_tx_p11": paired_arm_analysis(p1c, "without_tx_m11", "without_tx_p11"),
        },
        "hit_heights_by_cohort": p1_hit_heights,
    }

    # 2a. P2_S0_XOVER (BE_5CONTIG: lanes 0,1,2,3,4)
    p2x = by_exp_cohort["P2_S0_XOVER"]
    low_s = cohort_summary(p2x["e_le_256_m11"])
    high_s = cohort_summary(p2x["e_ge_257_m11"])
    experiments["P2_S0_XOVER"] = {
        "cohorts": {
            "e_le_256_m11": low_s,
            "e_ge_257_m11": high_s,
        },
        "comparison_low_vs_high": {
            "poisson_rate_ratio": poisson_rate_ratio_test(
                low_s["d1_hits"],
                low_s["total_hashes"],
                high_s["d1_hits"],
                high_s["total_hashes"],
            ),
            "fisher_hit_prefixes": fisher_exact_2x2(
                low_s["hit_prefixes"],
                low_s["n_prefixes"] - low_s["hit_prefixes"],
                high_s["hit_prefixes"],
                high_s["n_prefixes"] - high_s["hit_prefixes"],
            ),
        },
    }

    # 2b. P2_DE1_FLOOR
    p2d = by_exp_cohort["P2_DE1_FLOOR"]
    experiments["P2_DE1_FLOOR"] = {
        "cohorts": {c: cohort_summary(rs) for c, rs in sorted(p2d.items())},
        "comparison_m11_vs_p11": paired_arm_analysis(p2d, "de1_m11", "de1_p11"),
    }

    # 3. P3_DISPUTED_ARB
    p3c = by_exp_cohort["P3_DISPUTED_ARB"]
    p3_groups = ["grogan_only_Gplus", "grogan_excl_Lhelix", "lopp_only_Lcoll", "lopp_only_early"]
    p3_out: dict[str, Any] = {"cohorts": {}, "groups": {}}
    for grp in p3_groups:
        cm, cp = f"{grp}_m11", f"{grp}_p11"
        p3_out["cohorts"][cm] = cohort_summary(p3c[cm])
        p3_out["cohorts"][cp] = cohort_summary(p3c[cp])
        p3_out["groups"][grp] = {
            "m11": p3_out["cohorts"][cm],
            "p11": p3_out["cohorts"][cp],
            "paired_m11_vs_p11": paired_arm_analysis(p3c, cm, cp),
            "m11_hit_heights": sorted(r["height"] for r in p3c[cm] if r["n_d1"] > 0),
        }
    # Cross-group Fisher exact comparisons on m11 hit_prefixes
    p3_out["cross_group_fisher_m11"] = {
        "Gplus_vs_Lhelix": fisher_exact_2x2(
            p3_out["cohorts"]["grogan_only_Gplus_m11"]["hit_prefixes"],
            p3_out["cohorts"]["grogan_only_Gplus_m11"]["n_prefixes"]
            - p3_out["cohorts"]["grogan_only_Gplus_m11"]["hit_prefixes"],
            p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["hit_prefixes"],
            p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["n_prefixes"]
            - p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["hit_prefixes"],
        ),
        "Gplus_vs_Lcoll": fisher_exact_2x2(
            p3_out["cohorts"]["grogan_only_Gplus_m11"]["hit_prefixes"],
            p3_out["cohorts"]["grogan_only_Gplus_m11"]["n_prefixes"]
            - p3_out["cohorts"]["grogan_only_Gplus_m11"]["hit_prefixes"],
            p3_out["cohorts"]["lopp_only_Lcoll_m11"]["hit_prefixes"],
            p3_out["cohorts"]["lopp_only_Lcoll_m11"]["n_prefixes"]
            - p3_out["cohorts"]["lopp_only_Lcoll_m11"]["hit_prefixes"],
        ),
        "Lhelix_vs_Lcoll": fisher_exact_2x2(
            p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["hit_prefixes"],
            p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["n_prefixes"]
            - p3_out["cohorts"]["grogan_excl_Lhelix_m11"]["hit_prefixes"],
            p3_out["cohorts"]["lopp_only_Lcoll_m11"]["hit_prefixes"],
            p3_out["cohorts"]["lopp_only_Lcoll_m11"]["n_prefixes"]
            - p3_out["cohorts"]["lopp_only_Lcoll_m11"]["hit_prefixes"],
        ),
    }
    experiments["P3_DISPUTED_ARB"] = p3_out

    # 4. P4_BEATTY_2ND
    p4c = by_exp_cohort["P4_BEATTY_2ND"]
    p4_jumps: dict[str, Any] = {}
    all_m11_recs: list[dict[str, Any]] = []
    all_m12_recs: list[dict[str, Any]] = []
    for jmp in range(9, 17):
        cm11, cm12 = f"jump_{jmp}_m11", f"jump_{jmp}_m12"
        all_m11_recs.extend(p4c[cm11])
        all_m12_recs.extend(p4c[cm12])
        s11 = cohort_summary(p4c[cm11])
        s12 = cohort_summary(p4c[cm12])
        tot_j = s11["d1_hits"] + s12["d1_hits"]
        p4_jumps[str(jmp)] = {
            "m11": s11,
            "m12": s12,
            "m12_share": round(s12["d1_hits"] / tot_j, 4) if tot_j > 0 else None,
            "paired_m12_vs_m11": paired_arm_analysis(p4c, cm12, cm11),
        }
    experiments["P4_BEATTY_2ND"] = {
        "by_jump": p4_jumps,
        "pooled_m11": cohort_summary(all_m11_recs),
        "pooled_m12": cohort_summary(all_m12_recs),
        "pooled_m12_vs_m11": poisson_rate_ratio_test(
            sum(r["n_d1"] for r in all_m12_recs),
            sum(r["n_hashes"] for r in all_m12_recs),
            sum(r["n_d1"] for r in all_m11_recs),
            sum(r["n_hashes"] for r in all_m11_recs),
        ),
    }

    # 5. P5_STOCK_DISSOC
    p5c = by_exp_cohort["P5_STOCK_DISSOC"]
    p5_cohorts = {c: cohort_summary(rs) for c, rs in sorted(p5c.items())}
    # Arm S has 2 tasks per block (k=2 and k=3), so also compute per-task-pair McNemar on (height, k)
    def paired_arm_s(c_minus: str, c_plus: str) -> dict[str, Any]:
        rm = p5c[c_minus]
        rp = p5c[c_plus]
        # task_id looks like P5_stock_armS_h30118_k2_minus -> key = (height, k)
        def key_fn(r: dict[str, Any]) -> str:
            return r["task_id"].rsplit("_", 1)[0]
        mm = {key_fn(r): r for r in rm}
        mp = {key_fn(r): r for r in rp}
        keys = sorted(set(mm.keys()) & set(mp.keys()))
        b_10 = sum(1 for k in keys if mm[k]["n_d1"] > 0 and mp[k]["n_d1"] == 0)
        c_01 = sum(1 for k in keys if mm[k]["n_d1"] == 0 and mp[k]["n_d1"] > 0)
        # Also block-level (union across k=2,3)
        by_h_m = defaultdict(int)
        by_h_p = defaultdict(int)
        for r in rm:
            by_h_m[r["height"]] += r["n_d1"]
        for r in rp:
            by_h_p[r["height"]] += r["n_d1"]
        hs = sorted(set(by_h_m.keys()) & set(by_h_p.keys()))
        hb_10 = sum(1 for h in hs if by_h_m[h] > 0 and by_h_p[h] == 0)
        hc_01 = sum(1 for h in hs if by_h_m[h] == 0 and by_h_p[h] > 0)
        return {
            "n_task_pairs": len(keys),
            "task_pair_mcnemar": mcnemar_exact(b_10, c_01),
            "n_unique_blocks": len(hs),
            "blocks_with_minus_hit": sum(1 for h in hs if by_h_m[h] > 0),
            "blocks_with_plus_hit": sum(1 for h in hs if by_h_p[h] > 0),
            "block_level_mcnemar": mcnemar_exact(hb_10, hc_01),
            "poisson_rate_ratio": poisson_rate_ratio_test(
                sum(r["n_d1"] for r in rm),
                sum(r["n_hashes"] for r in rm),
                sum(r["n_d1"] for r in rp),
                sum(r["n_hashes"] for r in rp),
            ),
            "minus_hit_tasks": [r["task_id"] for r in rm if r["n_d1"] > 0],
            "plus_hit_tasks": [r["task_id"] for r in rp if r["n_d1"] > 0],
        }

    experiments["P5_STOCK_DISSOC"] = {
        "cohorts": p5_cohorts,
        "stock_armP_m11_vs_p11": paired_arm_analysis(p5c, "stock_armP_m11", "stock_armP_p11"),
        "stock_armS_minus_vs_plus": paired_arm_s("stock_armS_minus", "stock_armS_plus"),
        "patoshi_armS_minus_vs_plus": paired_arm_s("patoshi_armS_minus", "patoshi_armS_plus"),
        "armS_stock_vs_patoshi_minus_rate_ratio": poisson_rate_ratio_test(
            p5_cohorts["stock_armS_minus"]["d1_hits"],
            p5_cohorts["stock_armS_minus"]["total_hashes"],
            p5_cohorts["patoshi_armS_minus"]["d1_hits"],
            p5_cohorts["patoshi_armS_minus"]["total_hashes"],
        ),
    }

    # 6a. P6_PARENT_XFER
    p6x = by_exp_cohort["P6_PARENT_XFER"]
    experiments["P6_PARENT_XFER"] = {
        "cohorts": {c: cohort_summary(rs) for c, rs in sorted(p6x.items())},
        "comparisons": {
            "late_imm_m11_vs_p11": paired_arm_analysis(p6x, "late_imm_parent_m11", "late_imm_parent_p11"),
            "late_gp_m11_vs_p11": paired_arm_analysis(p6x, "late_grandparent_pat_m11", "late_grandparent_pat_p11"),
            "late_gp_m11_vs_imm_m11": paired_arm_analysis(p6x, "late_grandparent_pat_m11", "late_imm_parent_m11"),
            "early_imm_m11_vs_p11": paired_arm_analysis(p6x, "early_imm_parent_m11", "early_imm_parent_p11"),
            "early_gp_m11_vs_p11": paired_arm_analysis(p6x, "early_grandparent_pat_m11", "early_grandparent_pat_p11"),
            "early_gp_m11_vs_imm_m11": paired_arm_analysis(p6x, "early_grandparent_pat_m11", "early_imm_parent_m11"),
        },
    }

    # 6b. P6_REAL_WINNERS (1,024 real winning prefixes at (0,0))
    p6w = by_exp["P6_REAL_WINNERS"]
    real_nonces = load_real_winner_nonces()
    recovered_own = 0
    missing_own = []
    extra_hits_total = 0
    extra_same_lane = 0
    extra_other_lane = 0
    extra_rem_lt_win = 0
    extra_rem_gt_win = 0
    extra_nbe_lt_win = 0
    extra_nbe_gt_win = 0
    extra_other_lane_rem_lt = 0
    extra_other_lane_rem_gt = 0
    extra_same_lane_rem_lt = 0
    extra_same_lane_rem_gt = 0
    extra_lane_dist = Counter()
    blocks_with_extra = 0

    for r in p6w:
        h = r["height"]
        win_info = real_nonces.get(h)
        if win_info is None:
            continue
        win_nbe = win_info["n_be"]
        win_lane = win_info["lane"]
        win_rem = win_info["rem"]
        if win_nbe in r["d1_n_be"]:
            recovered_own += 1
        else:
            missing_own.append(h)
        extras = [nb for nb in r["d1_n_be"] if nb != win_nbe]
        if extras:
            blocks_with_extra += 1
        for nb in extras:
            extra_hits_total += 1
            lane = nb // W_LANE
            rem = nb % W_LANE
            extra_lane_dist[lane] += 1
            if lane == win_lane:
                extra_same_lane += 1
                if rem < win_rem:
                    extra_same_lane_rem_lt += 1
                elif rem > win_rem:
                    extra_same_lane_rem_gt += 1
            else:
                extra_other_lane += 1
                if rem < win_rem:
                    extra_other_lane_rem_lt += 1
                elif rem > win_rem:
                    extra_other_lane_rem_gt += 1
            if rem < win_rem:
                extra_rem_lt_win += 1
            elif rem > win_rem:
                extra_rem_gt_win += 1
            if nb < win_nbe:
                extra_nbe_lt_win += 1
            elif nb > win_nbe:
                extra_nbe_gt_win += 1

    # Under unbiased null across remaining (5*W - 1) nonces per block:
    e_extra_null = sum(r["n_hashes"] - 1 for r in p6w) * P_D1_EXACT
    # Expected fraction of rem < win_rem depends on average win_rem / W across the 1,024 blocks!
    win_rems_frac = [
        real_nonces[r["height"]]["rem"] / W_LANE for r in p6w if r["height"] in real_nonces
    ]
    mean_win_rem_frac = sum(win_rems_frac) / len(win_rems_frac) if win_rems_frac else 0.5
    e_extra_lt_if_untruncated = e_extra_null * mean_win_rem_frac
    e_extra_gt_if_untruncated = e_extra_null * (1.0 - mean_win_rem_frac)

    experiments["P6_REAL_WINNERS"] = {
        "n_blocks": len(p6w),
        "recovered_own_winning_nonce": recovered_own,
        "missing_own_winning_nonce_heights": missing_own,
        "total_d1_hits_incl_own": sum(r["n_d1"] for r in p6w),
        "extra_sibling_hits": extra_hits_total,
        "blocks_with_extra_sibling_hit": blocks_with_extra,
        "expected_extra_null_untruncated": round(e_extra_null, 4),
        "ratio_extra_over_null": round(extra_hits_total / e_extra_null, 4) if e_extra_null > 0 else None,
        "poisson_p_two_sided_extra": poisson_two_sided_p(extra_hits_total, e_extra_null),
        "mean_win_rem_fraction_of_W": round(mean_win_rem_frac, 5),
        "extra_same_lane": extra_same_lane,
        "extra_other_lane": extra_other_lane,
        "extra_rem_lt_win": extra_rem_lt_win,
        "extra_rem_gt_win": extra_rem_gt_win,
        "expected_extra_rem_lt_untruncated": round(e_extra_lt_if_untruncated, 4),
        "expected_extra_rem_gt_untruncated": round(e_extra_gt_if_untruncated, 4),
        "binom_p_rem_lt_given_mean_frac": binom_two_sided_p(
            extra_rem_lt_win, extra_rem_lt_win + extra_rem_gt_win, mean_win_rem_frac
        ),
        "extra_same_lane_rem_lt": extra_same_lane_rem_lt,
        "extra_same_lane_rem_gt": extra_same_lane_rem_gt,
        "extra_other_lane_rem_lt": extra_other_lane_rem_lt,
        "extra_other_lane_rem_gt": extra_other_lane_rem_gt,
        "binom_p_other_lane_rem_lt": binom_two_sided_p(
            extra_other_lane_rem_lt,
            extra_other_lane_rem_lt + extra_other_lane_rem_gt,
            mean_win_rem_frac,
        ),
        "extra_nbe_lt_win": extra_nbe_lt_win,
        "extra_nbe_gt_win": extra_nbe_gt_win,
        "extra_lane_dist": {str(k): v for k, v in sorted(extra_lane_dist.items())},
    }

    if missing_own:
        raise SystemExit(
            f"FATAL: P6_REAL_WINNERS failed to recover own winning nonce on {len(missing_own)} blocks: {missing_own[:5]}"
        )

    out_payload = {
        "verification": {
            "frozen_manifest_verified": True,
            "total_plan_tasks": len(plan_rows),
            "total_verified_tasks": stats["n_records"],
            "total_sha256d_hashes": sum(r["n_hashes"] for r in plan_rows),
            "total_cand_high32_zero": stats["total_cand_high32_zero"],
            "total_d1_exact_witnesses": stats["total_d1_exact"],
            "near_miss_high32_zero_above_d1": stats["near_miss_high32_zero_above_d1"],
            "canaries_matched": f"{canary_res['matched']}/{canary_res['total_canaries']}",
            "p6_real_winners_own_nonce_recovered": f"{recovered_own}/{len(p6w)}",
            "witnesses_csv": str(WITNESS_OUT),
        },
        "experiments": experiments,
    }

    tmp_res = RESULTS_OUT.with_suffix(".json.tmp")
    tmp_res.write_text(json.dumps(out_payload, indent=2) + "\n")
    tmp_res.replace(RESULTS_OUT)

    print(
        f"[FULL ANALYSIS PASS] {stats['n_records']}/{len(plan_rows)} tasks verified, "
        f"canaries {canary_res['matched']}/{canary_res['total_canaries']}, "
        f"real winners own-nonce {recovered_own}/{len(p6w)}, "
        f"{stats['total_d1_exact']} exact D1 witnesses written to {WITNESS_OUT.name}, "
        f"stats written to {RESULTS_OUT.name}."
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--verify-pilot", type=Path, help="Verify 298 pilot tasks & 16/16 canaries")
    g.add_argument("--analyze-full", type=Path, help="Verify all 5,647 tasks and run full stats")
    args = ap.parse_args()
    if args.verify_pilot is not None:
        run_verify_pilot(args.verify_pilot)
    else:
        run_analyze_full(args.analyze_full)


if __name__ == "__main__":
    main()
