#!/usr/bin/env python3
"""
Deterministic plan generator & frozen manifest builder for the Colab CUDA SHA-256d Suite.
Pure Python 3.12 stdlib. Strictly read-only on data/, results/, review/, src/, and ledger data.
Writes ONLY inside extensions/colab_sha256d_suite/:
  - gpu_tasks_plan.csv        (every prefix, scan_mode, range_lo, range_hi, pilot flag)
  - canaries_ground_truth.json (16 pre-verified positive & empty ground-truth prefixes in pilot=1)
  - plans_frozen.sha256        (SHA-256 digest manifest)
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import struct
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
REV = ROOT / "review"
RES = ROOT / "results"
LEDGER = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"

W = 163_840_000
D1_BITS = 0x1D00FFFF
D1_TARGET = 0xFFFF << 208
FIVE = {0, 2, 3, 4, 5}


def sha256d(b: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(b).digest()).digest()


def bswap32(x: int) -> int:
    return int.from_bytes(int(x).to_bytes(4, "little"), "big")


def sig_num(i: int) -> bytes:
    assert i >= 0
    payload = i.to_bytes((i.bit_length() + 7) // 8, "little")
    if payload and payload[-1] >= 128:
        payload += b"\x00"
    return payload


def push_data(payload: bytes) -> bytes:
    assert len(payload) < 76
    return bytes([len(payload)]) + payload


def build_coinbase_tx(bits: int, extranonce: int, value_sats: int, spk: bytes) -> bytes:
    script = push_data(sig_num(bits)) + push_data(sig_num(extranonce))
    return (
        b"\x01\x00\x00\x00\x01"
        + bytes(32)
        + b"\xff\xff\xff\xff"
        + bytes([len(script)])
        + script
        + b"\xff\xff\xff\xff\x01"
        + struct.pack("<QB", value_sats, len(spk))
        + spk
        + b"\x00\x00\x00\x00"
    )


def merkle_root(tx_hashes_wire: list[bytes]) -> bytes:
    layer = list(tx_hashes_wire)
    assert layer
    while len(layer) > 1:
        if len(layer) % 2 == 1:
            layer.append(layer[-1])
        layer = [sha256d(a + b) for a, b in zip(layer[::2], layer[1::2])]
    return layer[0]


def make_prefix76(
    version: int, prev_hash_wire: bytes, merkle_wire: bytes, ntime: int, nbits: int
) -> bytes:
    assert len(prev_hash_wire) == 32 and len(merkle_wire) == 32
    assert version == 1 and nbits == D1_BITS
    assert 1231006505 <= ntime < 1262304000
    return (
        struct.pack("<I", version)
        + prev_hash_wire
        + merkle_wire
        + struct.pack("<II", ntime, nbits)
    )


def det_rank(tag: str, height: int) -> str:
    return hashlib.sha256(f"{tag}/{height}".encode("ascii")).hexdigest()


def read_compact(f: io.BytesIO) -> int:
    b0 = f.read(1)[0]
    if b0 < 253:
        return b0
    if b0 == 253:
        return struct.unpack("<H", f.read(2))[0]
    if b0 == 254:
        return struct.unpack("<I", f.read(4))[0]
    return struct.unpack("<Q", f.read(8))[0]


def parse_sample_dat_d1(max_h: int = 32255) -> dict[int, list[bytes]]:
    """Return raw ordinary transactions vtx[1..] for multi-tx blocks in 0..max_h."""
    raw_headers = (DATA / "headers.bin").read_bytes()
    multi_txs: dict[int, list[bytes]] = {}
    with (DATA / "sample.dat").open("rb") as fp:
        for h in range(max_h + 1):
            magic, size = struct.unpack("<4sI", fp.read(8))
            assert magic == bytes.fromhex("f9beb4d9")
            body = fp.read(size)
            assert body[:80] == raw_headers[h * 80 : (h + 1) * 80]
            f = io.BytesIO(body[80:])
            ntx = read_compact(f)
            if ntx > 1:
                tx_raws = []
                for _ in range(ntx):
                    start = f.tell()
                    f.read(4)  # version
                    vin = read_compact(f)
                    for _ in range(vin):
                        f.read(36)
                        slen = read_compact(f)
                        f.read(slen + 4)
                    vout = read_compact(f)
                    for _ in range(vout):
                        f.read(8)
                        pklen = read_compact(f)
                        f.read(pklen)
                    f.read(4)  # locktime
                    end = f.tell()
                    tx_raws.append(body[80 + start : 80 + end])
                assert 80 + f.tell() == size
                assert merkle_root([sha256d(t) for t in tx_raws]) == body[36:68]
                multi_txs[h] = tx_raws[1:]
    return multi_txs


def main() -> None:
    raw_headers = (DATA / "headers.bin").read_bytes()
    blocks = []
    ctx_running = 0
    with (DATA / "blocks_0_70000.csv").open() as f:
        for r in csv.DictReader(f):
            h = int(r["height"])
            if h > 33000:
                break
            n_le = int(r["nonce"])
            n_be = bswap32(n_le)
            ntx = int(r["ntx"])
            b = {
                "h": h,
                "hash_wire": bytes.fromhex(r["hash"])[::-1],
                "version": int(r["version"]),
                "t": int(r["time"]),
                "mtp": int(r["mediantime"]),
                "bits": int(r["bits"], 16),
                "n_le": n_le,
                "n_be": n_be,
                "lane": n_be // W,
                "hdr79": n_le >> 24,
                "ntx": ntx,
                "en": int(r["extranonce"]),
                "val": int(Decimal(r["cb_value"]) * 100_000_000),
                "spk": bytes.fromhex(r["cb_spk"]),
                "ctx_before": ctx_running,
            }
            ctx_running += ntx
            # Verify canonical header reconstruction on all D=1 single-tx blocks > 0
            if 1 <= h <= 32255 and ntx == 1:
                cb0 = build_coinbase_tx(b["bits"], b["en"], b["val"], b["spk"])
                hdr0 = (
                    make_prefix76(
                        b["version"],
                        blocks[h - 1]["hash_wire"],
                        sha256d(cb0),
                        b["t"],
                        b["bits"],
                    )
                    + struct.pack(">I", n_be)
                )
                assert hdr0 == raw_headers[h * 80 : (h + 1) * 80], f"Mismatch at {h}"
            blocks.append(b)

    multi_txs = parse_sample_dat_d1(32255)

    # Load sets: Lopp, Grogan main, primary_256, clock_224, two_step_252, twin_267
    lopp_heights = sorted(
        {
            int(r["start"])
            for r in csv.DictReader((RES / "intervals.csv").open())
        }
        | {
            int(r["end"])
            for r in csv.DictReader((RES / "intervals.csv").open())
        }
    )
    lopp_set = set(lopp_heights)

    grogan_main = set()
    with gzip.open(LEDGER / "satoshi_blocks_master.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["label"] in ("PATOSHI_HIGH", "PATOSHI_MED"):
                grogan_main.add(int(r["height"]))

    primary_h = {
        int(r["height"])
        for r in csv.DictReader((REV / "primary_by_height.csv").open())
    }
    clock_h = {
        int(r["height"]) for r in csv.DictReader((REV / "clock_plan.csv").open())
    }
    twostep_h = {
        int(r["height"]) for r in csv.DictReader((REV / "two_step_plan.csv").open())
    }
    twin_h = {
        int(r["height"]) for r in csv.DictReader((REV / "twin_plan.csv").open())
    }
    used_era1 = primary_h | clock_h | twostep_h

    tasks: list[dict] = []
    canaries_truth: dict[str, list[int]] = {}

    def add_task(
        task_id: str,
        exp: str,
        height: int,
        cohort: str,
        prefix76: bytes,
        scan_mode: str = "BE_5LANES",
        range_lo: int = 0,
        range_hi: int = 5 * W,
        force_pilot: int = 0,
    ) -> None:
        assert len(prefix76) == 76
        tasks.append(
            {
                "task_id": task_id,
                "exp": exp,
                "pilot": force_pilot,
                "height": height,
                "cohort": cohort,
                "prefix76_hex": prefix76.hex(),
                "scan_mode": scan_mode,
                "range_lo": range_lo,
                "range_hi": range_hi,
            }
        )

    # -------------------------------------------------------------------------
    # 0. CANARY GROUND-TRUTH TASKS (16 tasks: 3 six_headers + 13 reference.jsonl)
    # -------------------------------------------------------------------------
    six_truth = {
        4124: sorted([0 * W + 93_614_563, 5 * W + 645_657]),
        4758: sorted([0 * W + 155_618_454, 5 * W + 105_311_789]),
        15481: sorted([0 * W + 132_923_262, 5 * W + 101_867_611]),
    }
    # Load all hits on 4124, 4758, 15481 from results/witnesses.csv (in case >2 lanes hit!)
    wit_by_h = defaultdict(list)
    with (RES / "witnesses.csv").open() as f:
        for r in csv.DictReader(f):
            if r["experiment"] == "primary" and int(r["delta"]) == 0 and int(r["offset"]) == 0:
                wit_by_h[int(r["height"])].append(int(r["inner"]))
    for h_s in (4124, 4758, 15481):
        p76 = raw_headers[h_s * 80 : h_s * 80 + 76]
        tid = f"CANARY_sixhdr_h{h_s}"
        expected = sorted(wit_by_h[h_s])
        for x in six_truth[h_s]:
            assert x in expected
        canaries_truth[tid] = expected
        add_task(tid, "CANARY", h_s, "six_headers_real", p76, "BE_5LANES", 0, 5 * W, 1)

    ref_recs = [json.loads(line) for line in (REV / "reference.jsonl").open()]
    for rec in ref_recs[:13]:
        h_r = int(rec["height"])
        d_r = int(rec["delta"])
        off_r = int(rec["offset"])
        b = blocks[h_r]
        cb = build_coinbase_tx(b["bits"], b["en"] + d_r, b["val"], b["spk"])
        p76 = make_prefix76(
            b["version"], blocks[h_r - 1]["hash_wire"], sha256d(cb), b["t"] + off_r, b["bits"]
        )
        tid = f"CANARY_ref_h{h_r}_d{d_r}_o{off_r}"
        # Only 5-lane reference records
        if rec["lanes"] == [0, 2, 3, 4, 5]:
            canaries_truth[tid] = sorted(int(x) for x in rec["hits"])
            add_task(tid, "CANARY", h_r, "openssl_ref", p76, "BE_5LANES", 0, 5 * W, 1)

    # -------------------------------------------------------------------------
    # P1. EXP B1b: Multi-Tx Merkle Timestamping (WITH vtx[1..] vs WITHOUT vtx[1..])
    # -------------------------------------------------------------------------
    pat_union_d1 = sorted((grogan_main | lopp_set) & set(range(1, 32256)))
    prev_pat_map = {}
    for a, b_h in zip(pat_union_d1, pat_union_d1[1:]):
        prev_pat_map[b_h] = a

    for h in pat_union_d1:
        b = blocks[h]
        if b["ntx"] < 2 or b["en"] < 2 or h not in prev_pat_map:
            continue
        de = b["en"] - blocks[prev_pat_map[h]]["en"]
        if not (2 <= de <= 200):
            continue
        if b["t"] - 12 <= b["mtp"]:
            continue
        ord_raws = multi_txs[h]
        ord_hashes = [sha256d(tx) for tx in ord_raws]
        # Fee-adjusted vs 50 BTC reward: if WITH_TX has fees, keep b["val"]; WITHOUT_TX has 50 BTC!
        cb_with = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
        mr_with = merkle_root([sha256d(cb_with)] + ord_hashes)
        cb_without = build_coinbase_tx(b["bits"], b["en"] - 1, 5_000_000_000, b["spk"])
        mr_without = sha256d(cb_without)

        for off, label in [(-11, "with_tx_m11"), (-12, "with_tx_m12"), (11, "with_tx_p11")]:
            p76 = make_prefix76(
                b["version"], blocks[h - 1]["hash_wire"], mr_with, b["t"] + off, b["bits"]
            )
            add_task(f"P1_mtx_h{h}_{label}", "P1_MULTITX", h, label, p76)
        for off, label in [(-11, "without_tx_m11"), (11, "without_tx_p11")]:
            p76 = make_prefix76(
                b["version"], blocks[h - 1]["hash_wire"], mr_without, b["t"] + off, b["bits"]
            )
            add_task(f"P1_mtx_h{h}_{label}", "P1_MULTITX", h, label, p76)

    # -------------------------------------------------------------------------
    # P2. EXP A1.3: Era 2/3 (21,309..25,023) e<=256 vs e>=257 S0 Crossover + dE=1 Sleep Floor
    # -------------------------------------------------------------------------
    xover_low = []
    xover_high = []
    for h in range(21309, 25024):
        b, bp = blocks[h], blocks[h - 1]
        if b["ntx"] != 1 or b["t"] - 12 <= b["mtp"]:
            continue
        if b["lane"] in {0, 2, 3} and bp["lane"] in {0, 2, 3}:
            de = b["en"] - bp["en"]
            if 2 <= b["en"] <= 256 and 2 <= de <= 40:
                xover_low.append(h)
            elif b["en"] >= 257 and 2 <= de <= 5:
                xover_high.append(h)

    xover_high.sort(key=lambda x: det_rank("P2_S0_HIGH", x))
    xover_high = sorted(xover_high[:200])

    for h in xover_low:
        b = blocks[h]
        cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
        p76 = make_prefix76(b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] - 11, b["bits"])
        add_task(f"P2_xover_low_h{h}_m11", "P2_S0_XOVER", h, "e_le_256_m11", p76, "BE_5CONTIG", 0, 5 * W)
    for h in xover_high:
        b = blocks[h]
        cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
        p76 = make_prefix76(b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] - 11, b["bits"])
        add_task(f"P2_xover_high_h{h}_m11", "P2_S0_XOVER", h, "e_ge_257_m11", p76, "BE_5CONTIG", 0, 5 * W)

    # dE == 1 post-sleep boundary test in Era 1 (label-free hdr79 >= 64 adjacent pairs)
    de1_pool = [
        h
        for h in range(2000, 16000)
        if blocks[h]["ntx"] == 1
        and blocks[h]["en"] >= 2
        and blocks[h]["lane"] in FIVE
        and blocks[h - 1]["lane"] in FIVE
        and blocks[h]["hdr79"] >= 64
        and blocks[h - 1]["hdr79"] >= 64
        and (blocks[h]["en"] - blocks[h - 1]["en"]) == 1
        and blocks[h]["t"] - 12 > blocks[h]["mtp"]
    ]
    de1_pool.sort(key=lambda x: det_rank("P2_DE1", x))
    for h in sorted(de1_pool[:160]):
        b = blocks[h]
        cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
        for off, tag in [(-11, "de1_m11"), (11, "de1_p11")]:
            p76 = make_prefix76(b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] + off, b["bits"])
            add_task(f"P2_de1_h{h}_{tag}", "P2_DE1_FLOOR", h, tag, p76)

    # -------------------------------------------------------------------------
    # P3. EXP B6: Spend-Blind SHA-256d Arbitration of All Disputed Grogan vs Lopp D=1 Blocks
    # -------------------------------------------------------------------------
    with (LEDGER / "bensig_reconciliation_diff.csv").open() as f:
        for r in csv.DictReader(f):
            h = int(r["height"])
            if not (1 <= h <= 32255):
                continue
            b = blocks[h]
            if b["ntx"] != 1 or b["en"] < 2 or b["t"] - 12 <= b["mtp"]:
                continue
            comp = r["comparison"]
            if comp == "only_in_ours":
                grp = "grogan_only_Gplus"
            elif comp == "only_in_bensig" and 1400 <= h <= 1916:
                grp = "grogan_excl_Lhelix"
            elif comp == "only_in_bensig" and h >= 2000:
                grp = "lopp_only_Lcoll"
            else:
                grp = "lopp_only_early"
            cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
            for off, sfx in [(-11, "m11"), (11, "p11")]:
                p76 = make_prefix76(
                    b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] + off, b["bits"]
                )
                add_task(f"P3_disp_h{h}_{grp}_{sfx}", "P3_DISPUTED_ARB", h, f"{grp}_{sfx}", p76)

    # -------------------------------------------------------------------------
    # P4. EXP A1.2: Out-of-Sample 2nd Beatty Harmonic Spectroscopy (jumps 9..16)
    # -------------------------------------------------------------------------
    by_jump: dict[int, list[int]] = defaultdict(list)
    for h in range(2000, 18005):
        if h in used_era1:
            continue
        b, bp = blocks[h], blocks[h - 1]
        if (
            b["ntx"] == 1
            and bp["ntx"] == 1
            and h in lopp_set
            and (h - 1) in lopp_set
            and b["en"] >= 2
            and b["t"] - 13 > b["mtp"]
        ):
            jmp = b["en"] - bp["en"]
            if 9 <= jmp <= 16:
                by_jump[jmp].append(h)

    for jmp in range(9, 17):
        cand = sorted(by_jump[jmp], key=lambda x: det_rank(f"P4_BEATTY_{jmp}", x))[:36]
        for h in sorted(cand):
            b = blocks[h]
            cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
            for off, sfx in [(-11, "m11"), (-12, "m12")]:
                p76 = make_prefix76(
                    b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] + off, b["bits"]
                )
                add_task(
                    f"P4_beatty_j{jmp}_h{h}_{sfx}",
                    "P4_BEATTY_2ND",
                    h,
                    f"jump_{jmp}_{sfx}",
                    p76,
                )

    # -------------------------------------------------------------------------
    # P5. EXP A4.1: D=1 2x2 Crossover Double Dissociation on Stock Miners vs Patoshi
    # -------------------------------------------------------------------------
    run704_heights = set()
    with (
        ROOT
        / "extensions"
        / "lane_transitions_and_december"
        / "december_external_miner_track_RUN0704.csv"
    ).open() as f:
        for r in csv.DictReader(f):
            hh = int(r["height"])
            if not (30241 <= hh <= 30259):
                run704_heights.add(hh)

    # Outside-5-lane stock cohorts ranked by C_tx(h) - en density
    inv_groups: dict[int, list[int]] = defaultdict(list)
    for h in range(200, 32256):
        b = blocks[h]
        if b["lane"] not in FIVE and b["ntx"] == 1 and b["en"] >= 2 and b["t"] - 15 > b["mtp"]:
            inv_groups[b["ctx_before"] - b["en"]].append(h)

    # Merge nearby invariants (within +-1) for long stock sessions
    top_invs = [inv for inv, hs in Counter({k: len(v) for k, v in inv_groups.items()}).most_common(40)]
    stock_pool = []
    seen_s = set()
    for h in sorted(run704_heights):
        b = blocks[h]
        if b["ntx"] == 1 and b["en"] >= 2 and b["t"] - 15 > b["mtp"]:
            stock_pool.append((h, "RUN_0704"))
            seen_s.add(h)
    for inv in top_invs:
        for h in inv_groups[inv]:
            if h not in seen_s and len(stock_pool) < 256:
                stock_pool.append((h, f"stock_I{inv}"))
                seen_s.add(h)

    # Arm P on all 256 D=1 Stock blocks
    for h, tag in stock_pool:
        b = blocks[h]
        cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
        for off, sfx in [(-11, "m11"), (11, "p11")]:
            p76 = make_prefix76(
                b["version"], blocks[h - 1]["hash_wire"], sha256d(cb), b["t"] + off, b["bits"]
            )
            add_task(f"P5_stock_armP_h{h}_{sfx}", "P5_STOCK_DISSOC", h, f"stock_armP_{sfx}", p76)

    # Arm S (Stock 1 Hz nTime-rolling LE diagonal at SAME extranonce e[h], k = 1, 2, 3 seconds back vs forward!)
    # On stock blocks where dt = t[h] - t[h-1] in [10..900] and v_hat = n_le / dt in [150_000 .. 8_000_000]
    stock_diag_count = 0
    for h, _tag in stock_pool:
        b = blocks[h]
        dt = b["t"] - blocks[h - 1]["t"]
        if not (12 <= dt <= 900):
            continue
        v_hat = b["n_le"] / dt
        if not (150_000 <= v_hat <= 8_000_000):
            continue
        if b["n_le"] < int(4.5 * v_hat) or b["t"] - 5 <= b["mtp"]:
            continue
        cb_same = build_coinbase_tx(b["bits"], b["en"], b["val"], b["spk"])
        mr_same = sha256d(cb_same)
        # Test k = 2 and k = 3 seconds earlier vs +2 and +3 seconds later over [n_le - (k+1)*v_hat, n_le - (k-1)*v_hat)
        for k_sec in (2, 3):
            lo_le = max(0, int(b["n_le"] - (k_sec + 1.0) * v_hat))
            hi_le = max(lo_le + 1000, int(b["n_le"] - (k_sec - 1.0) * v_hat))
            if hi_le > lo_le and hi_le <= b["n_le"]:
                for sign, sfx in [(-1, "minus"), (1, "plus")]:
                    p76 = make_prefix76(
                        b["version"],
                        blocks[h - 1]["hash_wire"],
                        mr_same,
                        b["t"] + sign * k_sec,
                        b["bits"],
                    )
                    add_task(
                        f"P5_stock_armS_h{h}_k{k_sec}_{sfx}",
                        "P5_STOCK_DISSOC",
                        h,
                        f"stock_armS_{sfx}",
                        p76,
                        "LE_RANGE",
                        lo_le,
                        hi_le,
                    )
        stock_diag_count += 1
        if stock_diag_count >= 120:
            break

    # Arm S crossover negative control on 100 Era-1 Patoshi hdr79 >= 64 blocks (same 4M LE window/sec around n_le!)
    pat_diag_cands = [
        h
        for h in primary_h
        if blocks[h]["hdr79"] >= 64
        and blocks[h]["n_le"] >= 40_000_000
        and blocks[h]["t"] - 5 > blocks[h]["mtp"]
    ][:100]
    for h in sorted(pat_diag_cands):
        b = blocks[h]
        cb_same = build_coinbase_tx(b["bits"], b["en"], b["val"], b["spk"])
        mr_same = sha256d(cb_same)
        v_sim = 4_000_000  # 8M hashes per k_sec arm
        for k_sec in (2, 3):
            lo_le = b["n_le"] - (k_sec + 1) * v_sim
            hi_le = b["n_le"] - (k_sec - 1) * v_sim
            for sign, sfx in [(-1, "minus"), (1, "plus")]:
                p76 = make_prefix76(
                    b["version"],
                    blocks[h - 1]["hash_wire"],
                    mr_same,
                    b["t"] + sign * k_sec,
                    b["bits"],
                )
                add_task(
                    f"P5_pat_armS_h{h}_k{k_sec}_{sfx}",
                    "P5_STOCK_DISSOC",
                    h,
                    f"patoshi_armS_{sfx}",
                    p76,
                    "LE_RANGE",
                    lo_le,
                    hi_le,
                )

    # -------------------------------------------------------------------------
    # P6. EXP A3.1 (Grandparent vs Parent Transfer) & EXP A2.2 (1,024 Real Winners (0,0))
    # -------------------------------------------------------------------------
    late_peers = []
    early_peers = []
    for idx in range(1, len(lopp_heights)):
        a, b_h = lopp_heights[idx - 1], lopp_heights[idx]
        if not (2000 <= b_h <= 32255):
            continue
        b = blocks[b_h]
        if b["ntx"] != 1 or b["en"] < 2 or (b_h - 1) in lopp_set:
            continue
        de = b["en"] - blocks[a]["en"]
        if not (2 <= de <= 60):
            continue
        if b["t"] - 12 <= b["mtp"]:
            continue
        gap_p = b["t"] - blocks[b_h - 1]["t"]
        if 0 <= gap_p <= 25:
            late_peers.append((a, b_h, "late_25s"))
        elif b_h - a == 2 and blocks[b_h - 1]["lane"] not in FIVE:
            if de >= 12 and blocks[b_h - 1]["n_le"] >= 100_000_000:
                late_peers.append((a, b_h, "late_hiduty"))
            elif gap_p >= 400 and 2 <= de <= 5:
                early_peers.append((a, b_h, "early_sleep"))

    late_peers = late_peers[:120]
    early_peers = sorted(early_peers, key=lambda x: det_rank("P6_EARLY", x[1]))[:120]

    for grp_tag, sub_list in [("late", late_peers), ("early", early_peers)]:
        for a, b_h, _sub in sub_list:
            b = blocks[b_h]
            cb = build_coinbase_tx(b["bits"], b["en"] - 1, b["val"], b["spk"])
            mr = sha256d(cb)
            for par_h, par_name in [(b_h - 1, "imm_parent"), (a, "grandparent_pat")]:
                for off, sfx in [(-11, "m11"), (11, "p11")]:
                    p76 = make_prefix76(
                        b["version"], blocks[par_h]["hash_wire"], mr, b["t"] + off, b["bits"]
                    )
                    add_task(
                        f"P6_xfer_{grp_tag}_h{b_h}_{par_name}_{sfx}",
                        "P6_PARENT_XFER",
                        b_h,
                        f"{grp_tag}_{par_name}_{sfx}",
                        p76,
                    )

    # 1,024 fresh hdr79 >= 64 single-tx 5-lane D1 winners at (0, 0)
    win_pool = [
        h
        for h in range(1, 18005)
        if h not in primary_h
        and blocks[h]["ntx"] == 1
        and blocks[h]["lane"] in FIVE
        and blocks[h]["hdr79"] >= 64
        and blocks[h]["bits"] == D1_BITS
        and 1231006505 <= blocks[h]["t"] < 1262304000
    ]
    win_pool.sort(key=lambda x: det_rank("P6_WINNERS_00", x))
    for h in sorted(win_pool[:1024]):
        p76 = raw_headers[h * 80 : h * 80 + 76]
        add_task(f"P6_win00_h{h}", "P6_REAL_WINNERS", h, "real_winner_0_0", p76)

    # Mark exactly ~5% of non-CANARY tasks deterministically as pilot=1 so pilot tests every experiment!
    non_canary_indices = [i for i, t in enumerate(tasks) if t["exp"] != "CANARY"]
    for idx_pos, t_idx in enumerate(non_canary_indices):
        if idx_pos % 20 == 0:
            tasks[t_idx]["pilot"] = 1

    # Verify unique task_ids
    tids = [t["task_id"] for t in tasks]
    assert len(tids) == len(set(tids)), "Duplicate task_id!"

    plan_path = HERE / "gpu_tasks_plan.csv"
    with plan_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(tasks[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(tasks)

    canary_path = HERE / "canaries_ground_truth.json"
    canary_path.write_text(json.dumps(canaries_truth, indent=2) + "\n")

    manifest_lines = []
    for p in (plan_path, canary_path):
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        manifest_lines.append(f"{digest}  {p.name}\n")
    (HERE / "plans_frozen.sha256").write_text("".join(manifest_lines))

    by_exp = Counter(t["exp"] for t in tasks)
    pilot_n = sum(t["pilot"] for t in tasks)
    tot_hashes = sum(int(t["range_hi"]) - int(t["range_lo"]) for t in tasks)
    print(
        json.dumps(
            {
                "total_tasks": len(tasks),
                "pilot_tasks": pilot_n,
                "pilot_pct": round(100.0 * pilot_n / len(tasks), 2),
                "total_sha256d_hashes": tot_hashes,
                "total_hashes_trillions": round(tot_hashes / 1e12, 3),
                "tasks_by_experiment": dict(by_exp),
                "canaries_n": len(canaries_truth),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
