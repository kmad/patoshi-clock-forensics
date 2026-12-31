#!/usr/bin/env python3
"""Spend-blind early-miner state-machine census, co-spend validation and reference-clock drift.

Reads only:
  data/sample.dat, data/long.bin, data/blocks_0_70000.csv, data/lopp.php,
  results/late_candidates.csv, extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz

Writes only inside extensions/early_miner_census/:
  census_results.json, top_external_sessions.csv
"""

from __future__ import annotations

import bisect
import collections
import csv
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path
from struct import unpack_from

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
LEDGER = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"
W = 163_840_000
FIVE = {0, 2, 3, 4, 5}
N = 59_572  # heights 0..59,571


def sha256d(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def utc(ts: int | float) -> str:
    return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def parse_lopp() -> set[int]:
    text = (DATA / "lopp.php").read_text(encoding="utf-8")
    match = re.search(r"\$patoshiBlocks = array\(([^)]+)\)", text)
    assert match is not None
    return {int(x.strip()) for x in match.group(1).split(",") if x.strip()}


def parse_coinbase_script(script: bytes) -> tuple[list[bytes], int | None]:
    pushes: list[bytes] = []
    i = 0
    while i < len(script):
        op = script[i]
        i += 1
        if op < 0x4C:
            pushes.append(script[i:i + op])
            i += op
        elif op == 0x4C:
            length = script[i]
            i += 1
            pushes.append(script[i:i + length])
            i += length
        else:
            break
    extra = int.from_bytes(pushes[1], "little") if len(pushes) > 1 else None
    return pushes, extra


def parse_sample_and_verify() -> dict:
    """Parse every raw block and transaction in sample.dat; verify against CSV/long.bin."""
    csv_blocks = pd.read_csv(DATA / "blocks_0_70000.csv", keep_default_na=False)
    csv_by_h = {
        int(r["height"]): r for r in csv_blocks[csv_blocks.height <= 59571].to_dict("records")
    }
    longraw = (DATA / "long.bin").read_bytes()
    header_to_height = {
        longraw[i * 80:i * 80 + 80]: i for i in range(70001)
    }
    raw = (DATA / "sample.dat").read_bytes()

    t = np.zeros(N, dtype=np.int64)
    n_le = np.zeros(N, dtype=np.uint64)
    e = np.zeros(N, dtype=np.int64)
    ntx = np.zeros(N, dtype=np.int64)
    bits = np.zeros(N, dtype=np.uint64)
    hashes = [""] * N
    seen = set()
    cb_out: dict[tuple[bytes, int], int] = {}
    ordinary: list[tuple[int, bytes, list[tuple[bytes, int]]]] = []
    n_coinbase = 0
    n_ordinary = 0
    n_txs = 0
    p = 0
    while p + 8 <= len(raw):
        magic, size = unpack_from("<4sI", raw, p)
        if magic != bytes.fromhex("f9beb4d9"):
            break
        if p + 8 + size > len(raw):
            break
        block = raw[p + 8:p + 8 + size]
        p += size + 8
        header = block[:80]
        hh = header_to_height.get(header)
        assert hh is not None and hh < N, "Unmatched raw block header"
        assert hh not in seen, f"Duplicate raw block {hh}"
        seen.add(hh)
        stamp = int.from_bytes(header[68:72], "little")
        bits_h = int.from_bytes(header[72:76], "little")
        nonce_h = int.from_bytes(header[76:80], "little")
        row = csv_by_h[hh]
        assert stamp == int(row["time"]), f"time mismatch {hh}"
        assert nonce_h == int(row["nonce"]), f"nonce mismatch {hh}"
        assert bits_h == int(row["bits"], 16), f"bits mismatch {hh}"
        assert size == int(row["size"]), f"size mismatch {hh}"
        hashes[hh] = sha256d(header)[::-1].hex()
        assert hashes[hh] == row["hash"], f"hash mismatch {hh}"

        f = block
        pos = 80

        def read_count() -> int:
            nonlocal pos
            b = f[pos]
            pos += 1
            if b < 253:
                return b
            k = 1 << (b - 252)
            val = int.from_bytes(f[pos:pos + k], "little")
            pos += k
            return val

        m = read_count()
        txids: list[bytes] = []
        cb_script = None
        for j in range(m):
            start = pos
            pos += 4
            nin = read_count()
            ins: list[tuple[bytes, int]] = []
            for _ in range(nin):
                prev_tx = bytes(f[pos:pos + 32])
                pos += 32
                vout = int.from_bytes(f[pos:pos + 4], "little")
                pos += 4
                sl = read_count()
                if j == 0:
                    cb_script = bytes(f[pos:pos + sl])
                pos += sl
                pos += 4
                ins.append((prev_tx, vout))
            nout = read_count()
            out_count = nout
            for _ in range(nout):
                pos += 8
                sl = read_count()
                pos += sl
            pos += 4
            txraw = bytes(f[start:pos])
            txid = sha256d(txraw)
            txids.append(txid)
            n_txs += 1
            if j == 0:
                n_coinbase += 1
                assert out_count >= 1
                for vo in range(out_count):
                    cb_out[(txid, vo)] = hh
            else:
                n_ordinary += 1
                ordinary.append((hh, txid, ins))
        assert pos == len(block), f"raw block length mismatch {hh}"
        # Merkle root check.
        level = list(txids)
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            level = [sha256d(a + b) for a, b in zip(level[::2], level[1::2])]
        assert level[0] == header[36:68], f"Merkle mismatch {hh}"
        assert m == int(row["ntx"]), f"ntx mismatch {hh}"
        _, extra = parse_coinbase_script(cb_script or b"")
        assert extra == int(row["extranonce"]), f"extranonce mismatch {hh}"
        t[hh] = stamp
        n_le[hh] = nonce_h
        e[hh] = extra
        ntx[hh] = m
        bits[hh] = bits_h

    assert len(seen) == N and seen == set(range(N)), (len(seen), len(seen - set(range(N))))
    return {
        "t": t,
        "n_le": n_le,
        "e": e,
        "ntx": ntx,
        "bits": bits,
        "cb_out": cb_out,
        "ordinary": ordinary,
        "stats": {
            "blocks_parsed": len(seen),
            "coinbase_txs": n_coinbase,
            "ordinary_txs": n_ordinary,
            "total_txs": n_txs,
            "header_hash_matches_csv": N,
            "merkle_roots_verified": N,
            "header_fields_and_extranonce_verified": N,
            "sample_bytes_consumed": p,
            "sample_bytes_total": len(raw),
            "trailing_bytes_after_last_complete_block": len(raw) - p,
            "trailing_bytes_note": "sample.dat is 16 MiB and ends with a 44-byte partial next-block prefix; all 59,572 complete blocks 0..59,571 were parsed and verified.",
        },
    }


def build_features(parsed: dict) -> dict:
    t = parsed["t"]
    n_le = parsed["n_le"]
    e = parsed["e"]
    ntx = parsed["ntx"]
    inner = np.array(
        [int.from_bytes(int(x).to_bytes(4, "little"), "big") for x in n_le], dtype=np.uint64
    )
    lane = (inner // W).astype(int)
    outside = ~np.isin(lane, list(FIVE))
    ctx = np.zeros(N, dtype=np.int64)
    running = 0
    for i in range(N):
        ctx[i] = running
        running += int(ntx[i])
    I = (ctx - e).astype(np.int64)
    dt_chain = np.ones(N, dtype=np.int64)
    dt_chain[1:] = t[1:] - t[:-1]
    dt_for_v = np.maximum(1, dt_chain)
    v = n_le.astype(float) / dt_for_v
    logv = np.log10(v + 1.0)
    return {
        "inner": inner,
        "lane": lane,
        "outside": outside,
        "ctx": ctx,
        "I": I,
        "dt_chain": dt_chain,
        "v": v,
        "logv": logv,
    }


def track_sessions(
    outidx: np.ndarray,
    e: np.ndarray,
    I: np.ndarray,
    logv: np.ndarray,
    tol_I: float = 5.0,
    v_tol: float = 0.5,
    max_gap_h: int = 1000,
    slope_window: int = 5,
    min_pts_slope: int = 3,
) -> tuple[np.ndarray, list[dict]]:
    """Spend-blind multi-target tracker over outside-5-lane stock-bitcoind candidates."""
    tid = np.full(N, -1, dtype=np.int32)
    tracks: list[dict] = []
    active: list[int] = []
    next_id = 0
    for hh_raw in outidx:
        hh = int(hh_raw)
        eh = int(e[hh])
        Ih = int(I[hh])
        lv = float(logv[hh])
        new_active: list[int] = []
        best = None
        best_score = None
        for k in active:
            tr = tracks[k]
            dh = hh - tr["last_h"]
            if dh > max_gap_h:
                continue
            new_active.append(k)
            if eh <= tr["last_e"]:
                continue
            pred = tr["last_I"] + tr["slope"] * dh
            dI = abs(Ih - pred)
            if dI > tol_I:
                continue
            dv = abs(lv - tr["v_med"])
            if dv > v_tol:
                continue
            score = dI / tol_I + dv / v_tol
            if best_score is None or score < best_score:
                best_score = score
                best = k
        if best is not None:
            tr = tracks[best]
            tr["last_h"] = hh
            tr["last_e"] = eh
            tr["last_I"] = Ih
            tr["pts"].append((hh, Ih))
            if len(tr["pts"]) >= min_pts_slope:
                sub = tr["pts"][-slope_window:]
                if len(sub) >= 2:
                    mh = sum(x[0] for x in sub) / len(sub)
                    mI = sum(x[1] for x in sub) / len(sub)
                    den = sum((x[0] - mh) ** 2 for x in sub)
                    tr["slope"] = (
                        sum((x[0] - mh) * (x[1] - mI) for x in sub) / den if den > 0 else 0.0
                    )
            tr["v_vals"].append(lv)
            if len(tr["v_vals"]) > 50:
                tr["v_vals"] = tr["v_vals"][-50:]
            tr["v_med"] = float(np.median(tr["v_vals"]))
            tr["count"] += 1
            tid[hh] = best
        else:
            k = next_id
            next_id += 1
            tracks.append(
                {
                    "last_h": hh,
                    "last_e": eh,
                    "last_I": Ih,
                    "slope": 0.0,
                    "pts": [(hh, Ih)],
                    "v_vals": [lv],
                    "v_med": lv,
                    "count": 1,
                }
            )
            tid[hh] = k
            new_active.append(k)
        active = new_active
    return tid, tracks


def build_cospend_graph(parsed: dict, outside: np.ndarray) -> dict:
    cb_out = parsed["cb_out"]
    ordinary = parsed["ordinary"]
    pair_keys: set[int] = set()
    multi_tx_count = 0
    max_inputs = 0
    for hh, txid, ins in ordinary:
        heights = sorted({cb_out[(prev, vout)] for prev, vout in ins if (prev, vout) in cb_out})
        if len(heights) >= 2:
            multi_tx_count += 1
            max_inputs = max(max_inputs, len(heights))
            for i in range(len(heights)):
                a = heights[i]
                for j in range(i + 1, len(heights)):
                    b = heights[j]
                    if a != b:
                        pair_keys.add(a * N + b)
    total_pairs = len(pair_keys)
    out_keys = []
    for key in pair_keys:
        a, b = divmod(key, N)
        if outside[a] and outside[b]:
            out_keys.append(key)
    edge_a = np.array([k // N for k in out_keys], dtype=np.int32)
    edge_b = np.array([k % N for k in out_keys], dtype=np.int32)
    involved = set(edge_a.tolist()) | set(edge_b.tolist())
    return {
        "n_ordinary_txs": len(ordinary),
        "n_multi_coinbase_txs": multi_tx_count,
        "max_coinbase_inputs_in_one_tx": max_inputs,
        "unique_cospend_pairs_all_heights": total_pairs,
        "unique_cospend_pairs_outside_outside": len(out_keys),
        "unique_outside_heights_in_cospend_edges": len(involved),
        "outside_edge_a": edge_a,
        "outside_edge_b": edge_b,
    }


def evaluate_tracks(
    tid: np.ndarray,
    outside: np.ndarray,
    graph: dict,
    min_blocks: int = 15,
) -> dict:
    counts = collections.Counter(int(tid[i]) for i in np.where(outside)[0] if tid[i] >= 0)
    good = {k for k, c in counts.items() if c >= min_blocks}
    tracked = np.array([i for i in np.where(outside)[0] if int(tid[i]) in good], dtype=np.int32)
    track_counts = collections.Counter(int(tid[i]) for i in tracked)
    P_same = sum(c * (c - 1) // 2 for c in track_counts.values())
    P_total = len(tracked) * (len(tracked) - 1) // 2
    P_diff = P_total - P_same
    ea = graph["outside_edge_a"]
    eb = graph["outside_edge_b"]
    mask = np.isin(ea, tracked) & np.isin(eb, tracked)
    ea_t = ea[mask]
    eb_t = eb[mask]
    same = tid[ea_t] == tid[eb_t]
    C_same = int(same.sum())
    C_diff = int((~same).sum())
    precision = C_same / P_same if P_same else 0.0
    recall_tracked = C_same / (C_same + C_diff) if (C_same + C_diff) else 0.0
    recall_global = C_same / graph["unique_cospend_pairs_outside_outside"]
    a = C_same
    b = P_same - C_same
    c = C_diff
    d = P_diff - C_diff
    or_haldane = ((a + 0.5) * (d + 0.5)) / ((b + 0.5) * (c + 0.5))
    or_raw = (a * d) / (b * c) if b > 0 and c > 0 else None
    return {
        "n_sessions_ge_min": len(good),
        "tracked_blocks": int(len(tracked)),
        "same_track_pairs": int(P_same),
        "different_track_pairs": int(P_diff),
        "cospend_pairs_same_track": C_same,
        "cospend_pairs_different_track": C_diff,
        "cospend_pairs_tracked_total": C_same + C_diff,
        "pairwise_cospend_precision": round(precision, 6),
        "pairwise_cospend_recall_among_tracked": round(recall_tracked, 6),
        "pairwise_cospend_recall_global_outside": round(recall_global, 6),
        "odds_ratio_haldane": round(or_haldane, 4),
        "odds_ratio_raw": round(or_raw, 4) if or_raw is not None else None,
        "tracked_heights": tracked,
        "track_counts": track_counts,
    }


def stratified_permutation(
    tid: np.ndarray,
    tracked: np.ndarray,
    ea_t: np.ndarray,
    eb_t: np.ndarray,
    P_same: int,
    P_diff: int,
    C_same_obs: int,
    C_diff_obs: int,
    n_perm: int = 1000,
    stratum_width: int = 500,
    seed: int = 20261230,
) -> dict:
    """±250-height-stratified permutation: 500-height strata, permute track labels within each."""
    strata: dict[int, list[int]] = collections.defaultdict(list)
    for hh in tracked:
        strata[int(hh) // stratum_width].append(int(hh))
    strata_arrays = [np.array(v, dtype=np.int32) for v in strata.values() if len(v) > 1]
    rng = np.random.default_rng(seed)

    def or_from_cs(cs: int, cd: int) -> float:
        return ((cs + 0.5) * (P_diff - cd + 0.5)) / ((P_same - cs + 0.5) * (cd + 0.5))

    obs_or = or_from_cs(C_same_obs, C_diff_obs)
    null_or = np.empty(n_perm)
    null_cs = np.empty(n_perm, dtype=np.int64)
    for pi in range(n_perm):
        tperm = tid.copy()
        for arr in strata_arrays:
            labels = tperm[arr]
            tperm[arr] = labels[rng.permutation(len(arr))]
        same = tperm[ea_t] == tperm[eb_t]
        cs = int(same.sum())
        cd = int(len(ea_t) - cs)
        null_cs[pi] = cs
        null_or[pi] = or_from_cs(cs, cd)
    p_or = float((1 + np.sum(null_or >= obs_or)) / (n_perm + 1))
    p_cs = float((1 + np.sum(null_cs >= C_same_obs)) / (n_perm + 1))
    return {
        "strata": f"{stratum_width}-height bins (±{stratum_width // 2} around bin center)",
        "n_strata": len(strata_arrays),
        "n_permutations": n_perm,
        "seed": seed,
        "observed_odds_ratio_haldane": round(obs_or, 4),
        "null_odds_ratio_mean": round(float(null_or.mean()), 4),
        "null_odds_ratio_sd": round(float(null_or.std()), 4),
        "null_odds_ratio_min": round(float(null_or.min()), 4),
        "null_odds_ratio_max": round(float(null_or.max()), 4),
        "p_odds_ratio_ge_observed": p_or,
        "observed_same_track_cospend_pairs": C_same_obs,
        "null_same_track_cospend_pairs_mean": round(float(null_cs.mean()), 2),
        "null_same_track_cospend_pairs_sd": round(float(null_cs.std()), 2),
        "null_same_track_cospend_pairs_max": int(null_cs.max()),
        "p_same_track_pairs_ge_observed": p_cs,
        "z_same_track_pairs": round(
            float((C_same_obs - null_cs.mean()) / null_cs.std()), 2
        )
        if null_cs.std() > 0
        else None,
    }


def make_session_rows(
    tid: np.ndarray,
    tracks: list[dict],
    t: np.ndarray,
    e: np.ndarray,
    I: np.ndarray,
    v: np.ndarray,
    lane: np.ndarray,
    ntx: np.ndarray,
    min_blocks: int = 15,
    top_reference_n: int = 50,
) -> tuple[list[dict], dict]:
    members: dict[int, list[int]] = collections.defaultdict(list)
    for hh in np.where(tid >= 0)[0]:
        members[int(tid[hh])].append(int(hh))
    sessions = [(k, sorted(hs)) for k, hs in members.items() if len(hs) >= min_blocks]
    sessions.sort(key=lambda kv: (-len(kv[1]), kv[1][0]))
    rows = []
    for rank, (k, hs) in enumerate(sessions, 1):
        es = e[hs]
        Is = I[hs]
        vs = v[hs]
        # linear I slope per 1000 heights
        xs = np.array(hs, dtype=float)
        ys = np.array(Is, dtype=float)
        if len(xs) > 1 and xs.var() > 0:
            slope_I = float(np.polyfit(xs, ys, 1)[0] * 1000.0)
        else:
            slope_I = 0.0
        rows.append(
            {
                "rank": rank,
                "session_id": k,
                "n_blocks": len(hs),
                "height_first": hs[0],
                "height_last": hs[-1],
                "height_span": hs[-1] - hs[0],
                "utc_first": utc(t[hs[0]]),
                "utc_last": utc(t[hs[-1]]),
                "span_days": round((t[hs[-1]] - t[hs[0]]) / 86400.0, 3),
                "extraNonce_first": int(es[0]),
                "extraNonce_last": int(es[-1]),
                "extraNonce_monotonic": bool(np.all(np.diff(es) > 0)),
                "I_min": int(Is.min()),
                "I_max": int(Is.max()),
                "I_span": int(Is.max() - Is.min()),
                "I_slope_per_1000h": round(slope_I, 4),
                "v_median_H_per_s": round(float(np.median(vs)), 1),
                "v_median_MHs": round(float(np.median(vs)) / 1e6, 4),
                "v_iqr_MHs": [
                    round(float(np.quantile(vs, 0.25)) / 1e6, 4),
                    round(float(np.quantile(vs, 0.75)) / 1e6, 4),
                ],
                "lanes_covered": int(len(set(int(lane[h]) for h in hs))),
                "ntx_sum": int(sum(int(ntx[h]) for h in hs)),
                "is_top_reference_session": bool(rank <= top_reference_n),
                "is_top20_reference": bool(rank <= 20),
                "heights": ";".join(map(str, hs)),
            }
        )
    return rows, {"n_sessions_ge_min": len(rows), "members": members, "sessions": sessions}


def delta_clock_map(
    pat_blocks: list[int],
    ref_sessions: list[tuple[int, list[int]]],
    t: np.ndarray,
    max_span: int = 25,
) -> dict[int, tuple[float, int, int]]:
    """Return h -> (delta_clock, reference_session_id, bracket_span)."""
    out: dict[int, tuple[float, int, int]] = {}
    for hh in pat_blocks:
        best = None
        for sid, hs in ref_sessions:
            pos = bisect.bisect_left(hs, hh)
            if pos == 0 or pos == len(hs):
                continue
            hl = hs[pos - 1]
            hr = hs[pos]
            span = hr - hl
            if span <= max_span and (best is None or span < best[0]):
                best = (span, hl, hr, sid)
        if best is not None:
            span, hl, hr, sid = best
            t_interp = ((hr - hh) * t[hl] + (hh - hl) * t[hr]) / (hr - hl)
            out[hh] = (float(t[hh] - t_interp), sid, span)
    return out


def drift_summary(
    dc: dict[int, tuple[float, int, int]],
    pat_runs: list[list[int]],
    t: np.ndarray,
) -> dict:
    rows = []
    total_sxy = 0.0
    total_sxx = 0.0
    var_num = 0.0
    for run in pat_runs:
        pts = [
            ((t[hh] - t[run[0]]) / 86400.0, dc[hh][0], hh)
            for hh in run
            if hh in dc
        ]
        if len(pts) < 10:
            continue
        span_days = pts[-1][0] - pts[0][0]
        if span_days < 1.5:
            continue
        xs = np.array([p[0] for p in pts], dtype=float)
        ys = np.array([p[1] for p in pts], dtype=float)
        mx = xs.mean()
        my = ys.mean()
        sxx = float(((xs - mx) ** 2).sum())
        if sxx <= 0.5:
            continue
        sxy = float(((xs - mx) * (ys - my)).sum())
        slope = sxy / sxx
        intercept = my - slope * mx
        rss = float(((ys - (intercept + slope * xs)) ** 2).sum())
        dof = max(1, len(xs) - 2)
        sigma2 = rss / dof
        var_slope = sigma2 / sxx
        total_sxy += sxy
        total_sxx += sxx
        var_num += sxx * sigma2
        rows.append(
            {
                "height_start": int(run[0]),
                "height_end": int(run[-1]),
                "span_days": round(float(span_days), 3),
                "n_points": int(len(pts)),
                "drift_s_per_day": round(float(slope), 3),
                "se_s_per_day": round(float(math.sqrt(var_slope)), 3),
                "mean_offset_s": round(float(my), 1),
                "sxx_days2": round(sxx, 4),
                "rss_s2": round(rss, 2),
            }
        )
    pooled = total_sxy / total_sxx if total_sxx > 0 else None
    pooled_se = math.sqrt(var_num) / total_sxx if total_sxx > 0 else None
    # Run-level bootstrap of the Sxx-weighted pooled slope.
    rng = np.random.default_rng(20261230)
    boots = []
    if rows:
        sxx_arr = np.array([r["sxx_days2"] for r in rows])
        sl_arr = np.array([r["drift_s_per_day"] for r in rows])
        for _ in range(2000):
            idx = rng.integers(0, len(rows), len(rows))
            wsum = sxx_arr[idx].sum()
            boots.append(float((sxx_arr[idx] * sl_arr[idx]).sum() / wsum) if wsum > 0 else 0.0)
    arr = np.array([r["drift_s_per_day"] for r in rows]) if rows else np.array([])
    return {
        "n_multi_day_runs_analyzed": len(rows),
        "pooled_within_run_drift_s_per_day": round(float(pooled), 3) if pooled is not None else None,
        "pooled_wls_se_s_per_day": round(float(pooled_se), 3) if pooled_se is not None else None,
        "pooled_wls_95ci_normal": [
            round(float(pooled - 1.96 * pooled_se), 3),
            round(float(pooled + 1.96 * pooled_se), 3),
        ]
        if pooled is not None and pooled_se is not None
        else None,
        "run_bootstrap_95ci": [
            round(float(np.quantile(boots, 0.025)), 3),
            round(float(np.quantile(boots, 0.975)), 3),
        ]
        if boots
        else None,
        "median_run_drift_s_per_day": round(float(np.median(arr)), 3) if len(arr) else None,
        "run_drift_iqr": [
            round(float(np.quantile(arr, 0.25)), 3),
            round(float(np.quantile(arr, 0.75)), 3),
        ]
        if len(arr)
        else None,
        "run_drift_min": round(float(arr.min()), 3) if len(arr) else None,
        "run_drift_max": round(float(arr.max()), 3) if len(arr) else None,
        "n_positive_drift_runs": int((arr > 0).sum()) if len(arr) else 0,
        "n_negative_drift_runs": int((arr < 0).sum()) if len(arr) else 0,
        "runs": rows,
    }


def reset_step_analysis(
    pat_blocks: list[int],
    dc: dict[int, tuple[float, int, int]],
    e: np.ndarray,
    t: np.ndarray,
) -> dict:
    reset_rows = []
    interior_rows = []
    for a, b in zip(pat_blocks, pat_blocks[1:]):
        if a not in dc or b not in dc:
            continue
        if dc[a][1] != dc[b][1]:
            continue  # same fixed reference session for both endpoints
        dt_s = int(t[b] - t[a])
        d_dc = dc[b][0] - dc[a][0]
        dt_days = dt_s / 86400.0
        row = {
            "a": int(a),
            "b": int(b),
            "dt_seconds": dt_s,
            "dt_days": dt_days,
            "delta_clock_change_s": float(d_dc),
            "e_a": int(e[a]),
            "e_b": int(e[b]),
            "span_a": int(dc[a][2]),
            "span_b": int(dc[b][2]),
            "reference_session": int(dc[a][1]),
        }
        if e[a] > 25 and e[b] <= 25:
            reset_rows.append(row)
        elif e[b] > e[a] and 0 <= dt_s <= 14400 and dt_s >= 3000:
            interior_rows.append(row)

    def stats_rows(rows: list[dict]) -> dict:
        if not rows:
            return {"n": 0}
        vals = np.array([r["delta_clock_change_s"] for r in rows])
        return {
            "n": len(rows),
            "median_s": round(float(np.median(vals)), 2),
            "mean_s": round(float(vals.mean()), 2),
            "quantiles_0_25_50_75_100": np.quantile(vals, [0, 0.25, 0.5, 0.75, 1])
            .round(2)
            .tolist(),
        }

    def regression_rows(interior: list[dict], reset: list[dict]) -> dict:
        all_rows = interior + reset
        reg = {}
        if len(all_rows) < 10 or not reset:
            return reg
        y = np.array([r["delta_clock_change_s"] for r in all_rows], dtype=float)
        X = np.column_stack(
            [
                np.ones(len(all_rows)),
                [r["dt_days"] for r in all_rows],
                [1.0 if r in reset else 0.0 for r in all_rows],
                [r["span_a"] for r in all_rows],
                [r["span_b"] for r in all_rows],
            ]
        )
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ beta
        dof = max(1, len(y) - X.shape[1])
        sigma2 = float((resid**2).sum() / dof)
        cov = sigma2 * np.linalg.inv(X.T @ X)
        se = np.sqrt(np.diag(cov))
        names = ["intercept", "dt_days_slope", "reset_step", "span_a_coef", "span_b_coef"]
        for i, name in enumerate(names):
            tval = beta[i] / se[i] if se[i] > 0 else 0.0
            p0 = float(2 * (1 - stats.t.cdf(abs(tval), dof)))
            wald_200 = float(((beta[i] - 200.0) / se[i])) if name == "reset_step" and se[i] > 0 else None
            p200 = (
                float(2 * (1 - stats.t.cdf(abs(wald_200), dof))) if wald_200 is not None else None
            )
            reg[name] = {
                "estimate": round(float(beta[i]), 3),
                "se": round(float(se[i]), 3),
                "t_vs_0": round(float(tval), 3),
                "p_vs_0": p0,
                "p_vs_200": p200 if name == "reset_step" else None,
            }
        reg["n_rows"] = len(all_rows)
        reg["n_reset"] = len(reset)
        reg["n_interior"] = len(interior)
        reg["residual_sd_s"] = round(math.sqrt(sigma2), 2)
        return reg

    def matched_rows(interior: list[dict], reset: list[dict]) -> dict:
        matched = []
        if reset and interior:
            int_dts = np.array([r["dt_seconds"] for r in interior], dtype=float)
            int_vals = np.array([r["delta_clock_change_s"] for r in interior], dtype=float)
            for r in reset:
                idx = int(np.argmin(np.abs(int_dts - r["dt_seconds"])))
                matched.append(r["delta_clock_change_s"] - int_vals[idx])
        mw = None
        if reset and interior:
            mw = float(
                stats.mannwhitneyu(
                    [r["delta_clock_change_s"] for r in reset],
                    [r["delta_clock_change_s"] for r in interior],
                    alternative="two-sided",
                ).pvalue
            )
        return {
            "n_matched": len(matched),
            "median_difference_s": round(float(np.median(matched)), 2) if matched else None,
            "mean_difference_s": round(float(np.mean(matched)), 2) if matched else None,
            "mannwhitney_two_sided_p": mw,
        }

    # Short-gap comparison: resets and interior gaps both in 3000..14400 s.
    reset_short = [r for r in reset_rows if 3000 <= r["dt_seconds"] <= 14400]
    reg_short = regression_rows(interior_rows, reset_short)
    matched_short = matched_rows(interior_rows, reset_short)
    reg_all = regression_rows(interior_rows, reset_rows)
    matched_all = matched_rows(interior_rows, reset_rows)

    def test_200(reset: list[dict], reg: dict) -> dict:
        vals = np.array([r["delta_clock_change_s"] for r in reset]) if reset else np.array([])
        drift_coef = reg.get("dt_days_slope", {}).get("estimate", 0.0) if reg else 0.0
        expected = np.array(
            [r["delta_clock_change_s"] - drift_coef * r["dt_days"] for r in reset]
        ) if reset else np.array([])
        return {
            "reset_jump_n": len(vals),
            "reset_jumps_within_190_210_abs_s": int(
                np.sum((np.abs(vals) >= 190.0) & (np.abs(vals) <= 210.0))
            )
            if len(vals)
            else 0,
            "reset_residuals_within_10s_of_200s": int(
                np.sum(np.abs(np.abs(expected) - 200.0) <= 10.0)
            )
            if len(expected)
            else 0,
            "reset_step_p_vs_200": reg.get("reset_step", {}).get("p_vs_200"),
            "reset_step_estimate_s": reg.get("reset_step", {}).get("estimate"),
            "reset_step_se_s": reg.get("reset_step", {}).get("se"),
        }

    return {
        "definition": {
            "reset": "consecutive Patoshi blocks with e_a>25 and e_b<=25, same fixed reference session",
            "interior": "consecutive Patoshi blocks with e_b>e_a, 3000<=dt<=14400 s, not reset, same fixed reference session",
            "primary_test_window": "3000<=dt<=14400 s for both reset and interior gaps (matched-duration window)",
        },
        "all_gap_reset_jumps": stats_rows(reset_rows),
        "all_gap_interior_jumps": stats_rows(interior_rows),
        "short_gap_reset_jumps_3000_14400": stats_rows(reset_short),
        "short_gap_interior_jumps_3000_14400": stats_rows(interior_rows),
        "primary_short_gap_matched_comparison": matched_short,
        "primary_short_gap_regression": reg_short,
        "primary_short_gap_200s_test": test_200(reset_short, reg_short),
        "all_gap_matched_comparison": matched_all,
        "all_gap_regression": reg_all,
        "all_gap_200s_test": test_200(reset_rows, reg_all),
        "source_audit_note": "Local Bitcoin v0.1.5..v0.3.20 util.cpp has static vector vTimeOffsets and nTimeOffset median, with no vTimeOffsets==200 constant or cap; the 200-second reboot-step hypothesis is tested empirically as a reset step-jump.",
        "reset_rows_short": reset_short[:50],
        "reset_rows_all_sample": reset_rows[:20],
    }


def sawtooth_tests(
    pat_blocks: list[int],
    ref_sessions: list[tuple[int, list[int]]],
    t: np.ndarray,
    max_span: int = 25,
) -> dict:
    """Per-reference-session and pooled tests of continuous slew vs 7-day w32time sawtooth."""
    per_session = []
    pooled_resid = []
    pooled_t = []
    pooled_sid = []
    phases_days = []
    for sid, hs in ref_sessions:
        pts = []
        for hh in pat_blocks:
            pos = bisect.bisect_left(hs, hh)
            if pos == 0 or pos == len(hs):
                continue
            hl = hs[pos - 1]
            hr = hs[pos]
            span = hr - hl
            if span <= max_span:
                t_interp = ((hr - hh) * t[hl] + (hh - hl) * t[hr]) / (hr - hl)
                pts.append((t[hh], float(t[hh] - t_interp)))
        if len(pts) < 80:
            continue
        pts.sort()
        ts = np.array([p[0] for p in pts], dtype=float)
        ys = np.array([p[1] for p in pts], dtype=float)
        tdays = (ts - ts[0]) / 86400.0
        if tdays[-1] < 14.0:
            continue
        A = np.column_stack([tdays, np.ones_like(tdays)])
        coef, *_ = np.linalg.lstsq(A, ys, rcond=None)
        resid = ys - A @ coef
        rss0 = float((resid**2).sum())
        w7 = 2 * np.pi / 7.0
        B7 = np.column_stack(
            [tdays, np.ones_like(tdays), np.sin(w7 * tdays), np.cos(w7 * tdays)]
        )
        c7, *_ = np.linalg.lstsq(B7, ys, rcond=None)
        rss7 = float(((ys - B7 @ c7) ** 2).sum())
        r2_7 = (rss0 - rss7) / rss0 if rss0 > 0 else 0.0
        df1 = 2
        df2 = max(1, len(ys) - 4)
        f7 = ((rss0 - rss7) / df1) / (rss7 / df2) if rss7 > 0 else None
        p7 = float(1 - stats.f.cdf(f7, df1, df2)) if f7 is not None else None
        periods = np.linspace(2.0, 14.0, 241)
        r2s = []
        for per in periods:
            w = 2 * np.pi / per
            B = np.column_stack(
                [tdays, np.ones_like(tdays), np.sin(w * tdays), np.cos(w * tdays)]
            )
            cc, *_ = np.linalg.lstsq(B, ys, rcond=None)
            r2s.append(1.0 - float(((ys - B @ cc) ** 2).sum()) / rss0)
        r2s = np.array(r2s)
        best_i = int(np.argmax(r2s))
        best_period = float(periods[best_i])
        best_r2 = float(r2s[best_i])
        r2_7_rank_pct = float(np.mean(r2s >= r2_7))
        # Sawtooth model with optimized phase (period fixed at 7 days).
        best_saw = None
        for phase in np.linspace(0, 7, 71):
            saw = ((tdays - phase) % 7.0) / 7.0
            Bs = np.column_stack([tdays, np.ones_like(tdays), saw])
            cs, *_ = np.linalg.lstsq(Bs, ys, rcond=None)
            rss_s = float(((ys - Bs @ cs) ** 2).sum())
            if best_saw is None or rss_s < best_saw[0]:
                best_saw = (rss_s, phase, cs)
        rss_s, phase_s, cs_s = best_saw
        r2_saw = (rss0 - rss_s) / rss0 if rss0 > 0 else 0.0
        n_obs = len(ys)
        bic_lin = n_obs * math.log(max(rss0 / n_obs, 1e-12)) + 2 * math.log(n_obs)
        bic_saw = n_obs * math.log(max(rss_s / n_obs, 1e-12)) + 3 * math.log(n_obs)
        phases_days.append(float(phase_s))
        per_session.append(
            {
                "reference_session_id": int(sid),
                "n_points": int(n_obs),
                "span_days": round(float(tdays[-1]), 2),
                "linear_drift_s_per_day": round(float(coef[0]), 3),
                "linear_rms_s": round(float(np.sqrt(rss0 / n_obs)), 1),
                "seven_day_harmonic_r2": round(float(r2_7), 5),
                "seven_day_f": round(float(f7), 3) if f7 is not None else None,
                "seven_day_p_f": p7,
                "seven_day_amplitude_s": round(float(math.hypot(c7[2], c7[3])), 2),
                "seven_day_r2_percentile_among_periods_2_14": round(r2_7_rank_pct, 3),
                "best_period_days_2_14": round(best_period, 3),
                "best_period_r2": round(best_r2, 5),
                "sawtooth_7day_r2": round(float(r2_saw), 5),
                "sawtooth_7day_best_phase_days": round(float(phase_s), 3),
                "sawtooth_7day_amplitude_s": round(float(cs_s[2]), 2),
                "sawtooth_7day_delta_bic_linear_minus_sawtooth": round(
                    float(bic_lin - bic_saw), 3
                ),
            }
        )
        pooled_resid.extend(resid.tolist())
        pooled_t.extend(tdays.tolist())
        pooled_sid.extend([int(sid)] * n_obs)
    pooled = {}
    if len(pooled_resid) >= 100:
        t_arr = np.array(pooled_t, dtype=float)
        y_arr = np.array(pooled_resid, dtype=float)
        w7 = 2 * np.pi / 7.0
        B = np.column_stack([np.ones_like(t_arr), np.sin(w7 * t_arr), np.cos(w7 * t_arr)])
        coef, *_ = np.linalg.lstsq(B, y_arr, rcond=None)
        pred = B @ coef
        rss0 = float((y_arr**2).sum())
        rss1 = float(((y_arr - pred) ** 2).sum())
        r2_7 = (rss0 - rss1) / rss0 if rss0 > 0 else 0.0
        df1 = 2
        df2 = max(1, len(y_arr) - 3)
        f7 = ((rss0 - rss1) / df1) / (rss1 / df2) if rss1 > 0 else None
        p7 = float(1 - stats.f.cdf(f7, df1, df2)) if f7 is not None else None
        periods = np.linspace(2.0, 14.0, 241)
        r2s = []
        for per in periods:
            w = 2 * np.pi / per
            Bp = np.column_stack(
                [np.ones_like(t_arr), np.sin(w * t_arr), np.cos(w * t_arr)]
            )
            cc, *_ = np.linalg.lstsq(Bp, y_arr, rcond=None)
            r2s.append(1.0 - float(((y_arr - Bp @ cc) ** 2).sum()) / rss0)
        r2s = np.array(r2s)
        best_i = int(np.argmax(r2s))
        r2_7_rank_pct = float(np.mean(r2s >= r2_7))
        # Block permutation null (chunks of 10 consecutive points within session) preserves short-range autocorrelation.
        rng = np.random.default_rng(20261230)
        chunks = []
        for sid_val in sorted(set(pooled_sid)):
            idxs = [i for i, s in enumerate(pooled_sid) if s == sid_val]
            for k in range(0, len(idxs), 10):
                chunks.append(idxs[k:k + 10])
        null_r2 = []
        for _ in range(1000):
            order = []
            for ci in rng.permutation(len(chunks)):
                order.extend(chunks[ci])
            yp = y_arr[np.array(order, dtype=int)]
            cp, *_ = np.linalg.lstsq(B, yp, rcond=None)
            rp = float(((yp - B @ cp) ** 2).sum())
            null_r2.append((rss0 - rp) / rss0 if rss0 > 0 else 0.0)
        p_block = float((1 + np.sum(np.array(null_r2) >= r2_7)) / 1001)
        # Pooled 7-day sawtooth fit with optimized phase.
        best_saw = None
        for phase in np.linspace(0, 7, 71):
            saw = ((t_arr - phase) % 7.0) / 7.0
            Bs = np.column_stack([np.ones_like(t_arr), saw])
            cs, *_ = np.linalg.lstsq(Bs, y_arr, rcond=None)
            rss_s = float(((y_arr - Bs @ cs) ** 2).sum())
            if best_saw is None or rss_s < best_saw[0]:
                best_saw = (rss_s, phase, cs)
        rss_s, phase_s, cs_s = best_saw
        r2_saw = (rss0 - rss_s) / rss0 if rss0 > 0 else 0.0
        pooled = {
            "n_points": int(len(y_arr)),
            "n_sessions": int(len(set(pooled_sid))),
            "seven_day_harmonic_r2": round(float(r2_7), 5),
            "seven_day_f": round(float(f7), 3) if f7 is not None else None,
            "seven_day_p_f_iid": p7,
            "seven_day_block_permutation_p_1000": p_block,
            "seven_day_amplitude_s": round(float(math.hypot(coef[1], coef[2])), 2),
            "seven_day_r2_percentile_among_periods_2_14": round(r2_7_rank_pct, 3),
            "best_period_days_2_14": round(float(periods[best_i]), 3),
            "best_period_r2": round(float(r2s[best_i]), 5),
            "block_permutation_null_r2_mean": round(float(np.mean(null_r2)), 5),
            "block_permutation_null_r2_sd": round(float(np.std(null_r2)), 5),
            "sawtooth_7day_r2": round(float(r2_saw), 5),
            "sawtooth_7day_best_phase_days": round(float(phase_s), 3),
            "sawtooth_7day_amplitude_s": round(float(cs_s[1]), 2),
        }
    # Rayleigh test for coherence of per-session 7-day sawtooth phases.
    phase_coherence = None
    if len(phases_days) >= 3:
        angles = np.array(phases_days) * 2 * np.pi / 7.0
        R = float(np.abs(np.mean(np.exp(1j * angles))))
        phase_coherence = {
            "n_sessions": len(phases_days),
            "best_phases_days": [round(x, 3) for x in phases_days],
            "mean_resultant_length_R": round(R, 4),
            "rayleigh_p_approx": float(math.exp(-len(phases_days) * R * R)),
        }
    return {
        "per_session": per_session,
        "pooled_detrended_7day_harmonic": pooled,
        "phase_coherence_across_sessions": phase_coherence,
        "n_series_significant_7day_p_f_lt_0.05": sum(
            1 for x in per_session if x["seven_day_p_f"] is not None and x["seven_day_p_f"] < 0.05
        ),
    }

def main() -> None:
    parsed = parse_sample_and_verify()
    feat = build_features(parsed)
    t = parsed["t"]
    e = parsed["e"]
    n_le = parsed["n_le"]
    ntx = parsed["ntx"]
    outside = feat["outside"]
    I = feat["I"]
    v = feat["v"]
    logv = feat["logv"]
    lane = feat["lane"]
    outidx = np.where(outside)[0]
    assert len(outidx) == 30024

    # 1. Spend-blind multi-target session tracker.
    tid, tracks = track_sessions(outidx, e, I, logv)
    session_rows, session_meta = make_session_rows(
        tid, tracks, t, e, I, v, lane, ntx, min_blocks=15, top_reference_n=50
    )
    assert session_meta["n_sessions_ge_min"] == 395
    # Write top_external_sessions.csv (all sessions >=15, ranked by block count).
    csv_path = HERE / "top_external_sessions.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(session_rows[0].keys()))
        writer.writeheader()
        writer.writerows(session_rows)

    # 2. Co-spend graph and out-of-sample validation.
    graph = build_cospend_graph(parsed, outside)
    eval_primary = evaluate_tracks(tid, outside, graph, min_blocks=15)
    tracked = eval_primary["tracked_heights"]
    ea = graph["outside_edge_a"]
    eb = graph["outside_edge_b"]
    mask = np.isin(ea, tracked) & np.isin(eb, tracked)
    ea_t = ea[mask]
    eb_t = eb[mask]
    perm = stratified_permutation(
        tid,
        tracked,
        ea_t,
        eb_t,
        eval_primary["same_track_pairs"],
        eval_primary["different_track_pairs"],
        eval_primary["cospend_pairs_same_track"],
        eval_primary["cospend_pairs_different_track"],
        n_perm=1000,
        stratum_width=500,
        seed=20261230,
    )

    # Tracker-parameter sensitivity (validation metrics only).
    tracker_sensitivity = {}
    for name, params in {
        "strict_tolI3_vtol0.4": dict(tol_I=3.0, v_tol=0.4),
        "primary_tolI5_vtol0.5": dict(tol_I=5.0, v_tol=0.5),
        "loose_tolI10_vtol0.7": dict(tol_I=10.0, v_tol=0.7),
    }.items():
        if name == "primary_tolI5_vtol0.5":
            tid_s = tid
        else:
            tid_s, _ = track_sessions(outidx, e, I, logv, **params)
        ev = evaluate_tracks(tid_s, outside, graph, min_blocks=15)
        tracker_sensitivity[name] = {
            "params": params,
            "n_sessions_ge15": ev["n_sessions_ge_min"],
            "tracked_blocks": ev["tracked_blocks"],
            "pairwise_cospend_precision": ev["pairwise_cospend_precision"],
            "pairwise_cospend_recall_among_tracked": ev[
                "pairwise_cospend_recall_among_tracked"
            ],
            "pairwise_cospend_recall_global_outside": ev[
                "pairwise_cospend_recall_global_outside"
            ],
            "odds_ratio_haldane": ev["odds_ratio_haldane"],
        }

    # Grogan master overlap check.
    master = pd.read_csv(LEDGER / "satoshi_blocks_master.csv.gz")
    master = master[master.height < N]
    master_outside = [
        int(row.height) for row in master.itertuples() if outside[int(row.height)]
    ]
    master_ext = master[master.external_cluster_id.notna()]
    master_ext_outside = [
        int(row.height) for row in master_ext.itertuples() if outside[int(row.height)]
    ]

    # 3. Exp B3: fixed-reference-miner quartz clock drift test.
    lopp = parse_lopp()
    late = pd.read_csv(RESULTS / "late_candidates.csv")
    late_set = set(
        late.loc[(late.blind | late.timed) & (late.height >= 50000), "height"].astype(int)
    )
    pat_b3 = sorted((lopp | late_set) & set(range(2000, 54317)))
    pat_runs: list[list[int]] = []
    cur = [pat_b3[0]]
    for a, b in zip(pat_b3, pat_b3[1:]):
        if e[b] > e[a] and (t[b] - t[a]) <= 14400:
            cur.append(b)
        else:
            pat_runs.append(cur)
            cur = [b]
    pat_runs.append(cur)

    sessions_sorted = session_meta["sessions"]  # sorted by n desc
    ref_sessions_primary = sessions_sorted[:50]
    ref_sessions_20 = sessions_sorted[:20]
    dc_primary = delta_clock_map(pat_b3, ref_sessions_primary, t, max_span=25)
    drift_primary = drift_summary(dc_primary, pat_runs, t)
    reset_primary = reset_step_analysis(pat_b3, dc_primary, e, t)
    drift_sensitivity = {}
    for label, (K, maxspan) in {
        "top10_span25": (10, 25),
        "top20_span25": (20, 25),
        "top50_span10": (50, 10),
        "top50_span15": (50, 15),
        "top50_span25_primary": (50, 25),
        "top50_span50": (50, 50),
        "top100_span25": (100, 25),
    }.items():
        dc_s = (
            dc_primary
            if label == "top50_span25_primary"
            else delta_clock_map(pat_b3, sessions_sorted[:K], t, max_span=maxspan)
        )
        ds = drift_summary(dc_s, pat_runs, t)
        drift_sensitivity[label] = {
            "K_reference_sessions": K,
            "max_bracket_span_heights": maxspan,
            "n_patoshi_blocks_with_delta_clock": len(dc_s),
            "n_multi_day_runs_analyzed": ds["n_multi_day_runs_analyzed"],
            "pooled_within_run_drift_s_per_day": ds["pooled_within_run_drift_s_per_day"],
            "pooled_wls_se_s_per_day": ds["pooled_wls_se_s_per_day"],
            "pooled_wls_95ci_normal": ds["pooled_wls_95ci_normal"],
            "run_bootstrap_95ci": ds["run_bootstrap_95ci"],
            "median_run_drift_s_per_day": ds["median_run_drift_s_per_day"],
            "run_drift_iqr": ds["run_drift_iqr"],
        }
    sawtooth = sawtooth_tests(pat_b3, ref_sessions_20, t, max_span=25)

    # Outside-lane invariant and hash-rate distributions.
    I_out = I[outidx]
    v_out = v[outidx]
    dt_out = feat["dt_chain"][outidx]
    outside_stats = {
        "I_quantiles_0_10_25_50_75_90_99_100": np.quantile(
            I_out, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
        ).astype(int).tolist(),
        "I_unique_values": int(len(np.unique(I_out))),
        "v_H_per_s_quantiles_0_10_25_50_75_90_99_100": np.quantile(
            v_out, [0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 1]
        ).round(1).tolist(),
        "v_median_MHs": round(float(np.median(v_out)) / 1e6, 4),
        "dt_chain_negative_count": int((dt_out < 0).sum()),
        "dt_chain_zero_count": int((dt_out == 0).sum()),
        "blocks_not_in_sessions_ge_15": int(outside.sum()) - eval_primary["tracked_blocks"],
    }

    # Reference session summary for JSON (top 20).
    top_ref_rows = [
        {k: r[k] for k in ["rank", "session_id", "n_blocks", "height_first", "height_last", "span_days", "v_median_MHs", "I_span", "extraNonce_monotonic"]}
        for r in session_rows[:20]
    ]

    results = {
        "meta": {
            "range": "heights 0..59,571 (59,572 raw blocks)",
            "read_only_inputs": [
                "data/sample.dat",
                "data/long.bin",
                "data/blocks_0_70000.csv",
                "data/lopp.php",
                "results/late_candidates.csv",
                "extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz",
            ],
            "writes": [
                "extensions/early_miner_census/run_census.py",
                "extensions/early_miner_census/census_results.json",
                "extensions/early_miner_census/top_external_sessions.csv",
                "extensions/early_miner_census/REPORT.md",
            ],
            "outside_5_lanes_definition": "big-endian nonce lane = floor(byteswap32(nonce_le)/163840000) not in {0,2,3,4,5}",
            "C_tx_before_definition": "sum of ntx for all heights < h (from parsed raw blocks)",
            "I_definition": "C_tx_before(h) - extranonce(h)",
            "v_definition": "nonce_le / max(1, t[h]-t[h-1])",
            "tracker_is_spend_blind": True,
            "tracker_uses_labels_or_spend_status": False,
            "tracker_params_primary": {
                "tol_I": 5.0,
                "v_tol_log10": 0.5,
                "max_gap_h": 1000,
                "slope_window": 5,
                "min_pts_slope": 3,
                "min_session_blocks": 15,
            },
        },
        "raw_block_parse": parsed["stats"],
        "outside_lane_census": {
            "n_outside_5_lane_blocks_0_59571": int(outside.sum()),
            "n_inside_5_lane_blocks": int((~outside).sum()),
            "n_sessions_ge_15": session_meta["n_sessions_ge_min"],
            "blocks_in_sessions_ge_15": eval_primary["tracked_blocks"],
            "fraction_outside_blocks_in_sessions_ge_15": round(
                eval_primary["tracked_blocks"] / int(outside.sum()), 6
            ),
            "n_sessions_ge_50_blocks": sum(1 for r in session_rows if r["n_blocks"] >= 50),
            "outside_block_feature_distributions": outside_stats,
            "longest_session_blocks": session_rows[0]["n_blocks"],
            "longest_session_span_days": max(r["span_days"] for r in session_rows),
            "top_20_reference_sessions": top_ref_rows,
            "sessions_csv": "extensions/early_miner_census/top_external_sessions.csv",
        },
        "cospend_validation": {
            "raw_graph": {
                "n_ordinary_txs": graph["n_ordinary_txs"],
                "n_multi_coinbase_txs": graph["n_multi_coinbase_txs"],
                "max_coinbase_inputs_in_one_tx": graph["max_coinbase_inputs_in_one_tx"],
                "unique_cospend_pairs_all_heights": graph["unique_cospend_pairs_all_heights"],
                "unique_cospend_pairs_outside_outside": graph[
                    "unique_cospend_pairs_outside_outside"
                ],
                "unique_outside_heights_in_cospend_edges": graph[
                    "unique_outside_heights_in_cospend_edges"
                ],
            },
            "grogan_master_overlap": {
                "master_rows_lt_59572": int(len(master)),
                "master_outside_5_lane_rows": len(master_outside),
                "master_external_cluster_rows": int(len(master_ext)),
                "master_external_cluster_outside_5_lane_rows": len(master_ext_outside),
                "note": "All Grogan master rows <59,572 lie inside the five Patoshi lanes, so Grogan spent_status/external_cluster_id provide zero outside-lane pair labels; raw sample.dat co-spend graph is the outside-lane ground truth.",
            },
            "primary_tracker_validation": {
                "n_sessions_ge_15": eval_primary["n_sessions_ge_min"],
                "tracked_blocks": eval_primary["tracked_blocks"],
                "same_track_pairs": eval_primary["same_track_pairs"],
                "different_track_pairs": eval_primary["different_track_pairs"],
                "cospend_pairs_same_track": eval_primary["cospend_pairs_same_track"],
                "cospend_pairs_different_track": eval_primary["cospend_pairs_different_track"],
                "cospend_pairs_tracked_total": eval_primary["cospend_pairs_tracked_total"],
                "pairwise_cospend_precision": eval_primary["pairwise_cospend_precision"],
                "pairwise_cospend_recall_among_tracked": eval_primary[
                    "pairwise_cospend_recall_among_tracked"
                ],
                "pairwise_cospend_recall_global_outside": eval_primary[
                    "pairwise_cospend_recall_global_outside"
                ],
                "odds_ratio_haldane": eval_primary["odds_ratio_haldane"],
                "odds_ratio_raw": eval_primary["odds_ratio_raw"],
                "stratified_permutation": perm,
            },
            "tracker_sensitivity": tracker_sensitivity,
        },
        "exp_b3_fixed_reference_clock_drift": {
            "patoshi_b3_set": "Lopp ∪ late blind/timed, heights 2000..54316",
            "n_patoshi_blocks": len(pat_b3),
            "n_patoshi_runs": len(pat_runs),
            "reference_sessions_primary": "top 50 long-running external sessions ranked by n_blocks (>=48 blocks; top_external_sessions.csv rank<=50)",
            "reference_bracket_max_span_heights": 25,
            "delta_clock_definition": "t_Pat(h) - linear height interpolation of the same fixed reference session's bracketing blocks",
            "within_run_drift_primary": drift_primary,
            "drift_sensitivity": drift_sensitivity,
            "reboot_step_jump_test_primary": reset_primary,
            "ntpd_slew_vs_7day_w32time_sawtooth": sawtooth,
            "source_audit_note": "Local Bitcoin v0.1.5..v0.3.20 util.cpp has static vector vTimeOffsets and nTimeOffset median, with no vTimeOffsets==200 constant or cap; the 200-second reboot-step hypothesis is tested empirically as a reset step-jump.",
        },
    }

    out_path = HERE / "census_results.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({out_path.stat().st_size} bytes)")
    print(f"wrote {csv_path} ({csv_path.stat().st_size} bytes)")
    print("sessions>=15:", session_meta["n_sessions_ge_min"], "tracked:", eval_primary["tracked_blocks"])
    print("validation:", {k: eval_primary[k] for k in ["pairwise_cospend_precision", "pairwise_cospend_recall_among_tracked", "pairwise_cospend_recall_global_outside", "odds_ratio_haldane"]})
    print("permutation:", perm)
    print("drift primary:", {k: drift_primary[k] for k in ["n_multi_day_runs_analyzed", "pooled_within_run_drift_s_per_day", "pooled_wls_se_s_per_day", "pooled_wls_95ci_normal", "median_run_drift_s_per_day"]})
    print("reset:", {k: reset_primary[k] for k in ["short_gap_reset_jumps_3000_14400", "short_gap_interior_jumps_3000_14400", "primary_short_gap_matched_comparison", "primary_short_gap_200s_test"]})
    print("sawtooth pooled:", sawtooth["pooled_detrended_7day_harmonic"])


if __name__ == "__main__":
    main()
