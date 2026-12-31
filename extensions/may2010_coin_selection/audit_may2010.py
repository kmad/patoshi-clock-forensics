#!/usr/bin/env python3
"""Offline, deterministic S11/S12 audit. Python 3.12 stdlib. No mining or seed search.

From the Patoshi root:
  ../harvey-labs/.venv/bin/python -B -S extensions/may2010_coin_selection/audit_may2010.py
Add --check for a read-only byte check and --verify-source to check Bitcoin's local Git blobs.
Only this script's directory receives generated files. SQLite is deserialized in RAM.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import itertools as it
import json
import math
import os
import re
import sqlite3
import struct
import subprocess
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
LEDGER = HERE.parent / "satoshi-bitcoin-ledger" / "data"
BITCOIN = ROOT.parent / "btc" / "bitcoin"
SAT, REWARD = 100_000_000, 5_000_000_000
END, H11, H12 = 55_000, 56_173, 56_180
S11 = "499d0f5d452891ebe18a8c23cc0a554459a0ba3341ef021f3fae15926a977ffd"
S12 = "028ad2c836163295e4723a49dd418ee8fb55a14613b1186675f01124b60fb763"
BENSIG_SHA = "f649579e286085325a881bec1168e88bbb6f5d67e10b7ef8cb5c65e916a34a2e"
SELECTOR_SHA = "b6180bd36fe8e48f88a956e1544960ec17c3360e1149d8d79ae8a6a2319f9c8e"
PIN = {
    "sample.dat": "4f755fb7874c537ee061ab77ef0d3a347f9b2e520e345df3f44c7e0f5054ee57",
    "long.bin": "7d5ee1f9d9ffbda7d2f42fd0bae843d48f9cb76025e433f70fd6b80ceac56720",
    "lopp.php": "0063a387a4e9b29769d56bf20b5990e3a0e02f6dc37aad15a997dd4bd556ec84",
    "gpoet.csv": "226185b6b2783453a8885ae8c7944b3f41106891a9a77e2de60facd403c0be3f",
    "blocks_0_55000.sqlite.gz": "4ce029e4216a1496b47a0712cbf1f8e13c97e78a623ddb7cb86b09a00f952f95",
    "satoshi_blocks_master.csv.gz": "3f7d68c29b630a1f8da22380bd96ce6f7d925ec0bd38c105050ef809c67ce3db",
    "bensig_reconciliation_diff.csv": "7d25a4648515128339d147b07c7757e9d824a1b0af8176222e054e08728b3eab",
    "satoshi_summary_exact.json": "e2cc77e912312b61425bb2188fff4240dd7c93add499582a521c9ba3e4b603ad",
    "spent_rewards_audit.csv": "6cddc7897e0bd2c616b6e2148168707cac72bf4a7a7be140243b5600cc885109",
    "additions_audit.csv": "58adfecdc261fe777a4d657bfeea88a53d48665bcbd8e8bdfacbce71827e709b",
}
SOURCES = {
    "v0.1.5": "8dca7864f793072701f810e4c5ea12a6e1087085",
    "v0.2.0": "e2c2648c14f4b87d331dbc30f0f2bd4aab9ce7e6",
    "v0.2.7": "c2430126d75318508836a24f90d3524320190465",
    "2010-03-05": "966cca4bd4a6d869583fb47f5f66ed4672c007ff",
    "v0.2.8": "2d98de1b3ae2ade8b1e5493bc63c0c1d776deeb1",
    "v0.3.0": "d77eac25b2ecd8e6ff5619cfa57d0ebc0682ed09",
    "2010-07-25": "3b7cd5d89a226426df9c723d1f9ddfe08b7d1def",
    "2010-11-09": "e2a186af10d81a0e27b2e7c34783711d65caeae7",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def sha256d(b):
    # Ordinary transaction and header integrity checks only.
    return hashlib.sha256(hashlib.sha256(b).digest()).digest()


def utc(t):
    return datetime.fromtimestamp(t, tz=timezone.utc).isoformat(" ").replace("+00:00", "Z")


def verify_source():
    """Inspect historical objects without a checkout, worktree update or network."""
    # Bypass the macOS xcrun wrapper so it will not leave a tool-discovery cache.
    cli = Path("/Library/Developer/CommandLineTools/usr/bin/git")
    git = str(cli) if cli.is_file() else "git"

    def blob(which, name):
        b = subprocess.check_output(
            [git, "--no-optional-locks", "-C", str(BITCOIN), "cat-file", "blob",
             SOURCES[which] + ":" + name],
            env=dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
                     GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0", TMPDIR=str(HERE)),
        )
        return b.decode("latin-1").replace("\r", "")

    reference = None
    for version in list(SOURCES)[:6]:
        src = blob(version, "main.cpp")
        i = src.index("bool SelectCoins(")
        j = src.index("\n}", i) + 2
        sel = src[i:j].replace("_I64_MAX", "INT64_MAX")
        if reference is None:
            reference = sel
        require(sel == reference, f"Selector changed at {version}")
        require("SelectCoinsMinConf" not in src, version)
        for literal in ("mapWallet.begin()", "pair<int64, CWalletTx*>", "pcoin->fSpent",
                        "sort(vValue.rbegin(), vValue.rend())", "nRep < 1000",
                        "nPass == 0 ? rand() % 2", "nTotal < nBest", "n == nTargetValue"):
            require(literal in sel, version + " " + literal)
        if version == "v0.2.7":
            require("set<CWalletTx*> setCoins;" in src and
                    "wtxNew.vin.push_back(CTxIn(pcoin->GetHash(), nOut))" in src and
                    "(COINBASE_MATURITY+20)" in src, "wallet/commit")
    for name, patterns in {
        "main.h": ["COINBASE_MATURITY = 100", "IsCoinBase() && GetBlocksToMaturity() > 0"],
        "uint256.h": ["base_uint::WIDTH-1; i >= 0; i--", "a.pn[i] < b.pn[i]",
                      "((unsigned char*)pn)[sizeof(pn) - i - 1]", "s.write((char*)pn, sizeof(pn))"],
        "db.cpp": ["DB_BTREE", "CWalletDB::LoadWallet", "CWalletTx& wtx = mapWallet[hash]"],
        "db.h": ['Write(make_pair(string("tx"), hash), wtx)', "fFlags=DB_NEXT"],
        "serialize.h": ["Serialize(os, item.first", "Serialize(os, item.second"],
    }.items():
        src = blob("v0.2.7", name)
        require(all(t in src for t in patterns) and "set_bt_compare" not in src, name)
    require("random_shuffle(vCoins.begin()" in blob("2010-07-25", "main.cpp"), "shuffle")
    require("bool SelectCoinsMinConf(" in blob("2010-11-09", "main.cpp"), "min-conf")
    require(digest(reference.encode()) == SELECTOR_SHA, "Normalized selector checksum")
    print("Checked Bitcoin source objects. Normalized selector SHA256", SELECTOR_SHA)


def indexed_csv(file):
    rows = {}
    with (gzip.open(file, "rt") if file.suffix == ".gz" else file.open()) as f:
        for row in csv.DictReader(f):
            h = int(row["height"])
            require(h not in rows, f"Duplicate height {h} in {file}")
            rows[h] = row
    return rows


def load_ledger():
    for name, pin in PIN.items():
        path = (DATA if name in {"sample.dat", "long.bin", "lopp.php", "gpoet.csv"} else LEDGER) / name
        with path.open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == pin, f"Input changed: {name}")
    raw = gzip.decompress((LEDGER / "blocks_0_55000.sqlite.gz").read_bytes())
    require(digest(raw) == "37b21ccb7d922e1d98d9874df87c5968f7d2d24cee7ad0a79113adc5bdedcf27",
            "Uncompressed SQLite checksum")
    # The checkpointed archive has WAL read/write version flags. sqlite3_deserialize
    # cannot attach a WAL. Change the two flags only on a disposable in-RAM copy.
    require(raw[18:20] == b"\x02\x02", "Expected WAL flags")
    con = sqlite3.connect(":memory:")
    try:
        con.deserialize(raw[:18] + b"\x01\x01" + raw[20:])
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA query_only=ON")
        con.row_factory = sqlite3.Row
        blocks = [r for r in con.execute("SELECT * FROM blocks ORDER BY height")]
        early = Counter(tuple(r) for r in con.execute(
            "SELECT prev_txid,prev_vout,spend_height,spend_txid,spend_ntime FROM early_spends"))
    finally:
        con.close()
    require([b["height"] for b in blocks] == list(range(END + 1)), "Heights")
    require(len(early) == early.total() == 16912, "Ledger input count")
    master = indexed_csv(LEDGER / "satoshi_blocks_master.csv.gz")
    diff = indexed_csv(LEDGER / "bensig_reconciliation_diff.csv")
    audit = indexed_csv(LEDGER / "spent_rewards_audit.csv")
    evidence = json.loads((LEDGER / "satoshi_summary_exact.json").read_text())["evidence"]
    gpoet = indexed_csv(DATA / "gpoet.csv")
    main = {h for h, r in master.items() if r["label"] in {"PATOSHI_HIGH", "PATOSHI_MED"}}
    added = {h for h, r in diff.items() if r["comparison"] == "only_in_ours"}
    dropped = {h for h, r in diff.items() if r["comparison"] == "only_in_bensig"}
    ben = (main - added) | dropped
    require((len(main), len(added), len(dropped), len(ben)) == (22368, 572, 157, 21953)
            and added <= main and not dropped & main and 0 not in main | ben, "Populations")
    original = "Block Height,Output Index,Address/Pubkey,Amount (BTC),Script Type\n"
    original += "".join(f"{h},0,{blocks[h]['cb_spk'][2:-2]},{blocks[h]['cb_value']/SAT},p2pk\n"
                        for h in sorted(ben))
    require(digest(original.encode()) == BENSIG_SHA, "BenSig CSV")
    php = (DATA / "lopp.php").read_text()
    lopp = list(map(int, re.search(r"\$patoshiBlocks = array\(([^)]+)\)", php)[1].split(",")))
    require(lopp == sorted(ben), "BenSig and local Lopp heights differ")
    for h in main:
        b, r = blocks[h], master[h]
        require(r["utc"] == utc(b["ntime"]) and int(r["extraNonce"]) == b["extranonce"]
                and int(Decimal(r["btc_reward"]) * SAT) == b["cb_value"]
                and r["stripe"] == "S" + str(slot(b))
                and (r["spent_status"] == "spent") == (h in audit), f"Master #{h}")
    for h, r in diff.items():
        require(r["cb_txid"] == blocks[h]["cb_txid"] and int(r["bensig"]) == (h in ben)
                and int(r["ours"]) == (h in main), f"Diff #{h}")
    for h, r in audit.items():
        require(r["cb_txid"] == blocks[h]["cb_txid"] and (r["in_bensig"] == "True") == (h in ben)
                and (r["cohort"] == "main") == (h in main), f"Spend #{h}")
    for h, r in gpoet.items():
        if h <= END:
            require(r["coinbase_txid"] == blocks[h]["cb_txid"], f"GPoet txid #{h}")
    return blocks, early, master, main, ben, audit, evidence, gpoet


def slot(b):
    return int.from_bytes(b["nnonce"].to_bytes(4, "little"), "big") // 163_840_000


def reversed_key(txid):
    """Wire bytes as a lexicographic key, NOT the uint256 numeric comparator."""
    return bytes.fromhex(txid)[::-1]


def get_ranks(blocks, ids):
    wire = sorted(ids, key=lambda h: reversed_key(blocks[h]["cb_txid"]), reverse=True)
    numeric = sorted(ids, key=lambda h: int(blocks[h]["cb_txid"], 16))
    return ({h: k for k, h in enumerate(wire, 1)}, {h: k for k, h in enumerate(numeric, 1)})


def ranks_and_checks(blocks, main, ben, audit):
    ranks = {k: get_ranks(blocks, heights) for k, heights in (
        ("all", range(1, END + 1)), ("grogan", main), ("bensig", ben))}
    a, _ = ranks["all"]
    require(len({b["cb_txid"] for b in blocks}) == END + 1, "Duplicate txids")
    for h, r in audit.items():
        if h in main:
            w, n = ranks["grogan"]
            require(int(r["reverse_rank"]) + w[h] == len(main) + 1 and
                    int(r["display_rank"]) == n[h], f"Rank check #{h}")
    # Independent integer encoding also catches an accidental nibble reversal.
    require(list(a) == sorted(a, key=lambda h: int.from_bytes(
        bytes.fromhex(blocks[h]["cb_txid"]), "little"), reverse=True), "Wire ordering")
    return ranks



def take(f, n):
    b = f.read(n)
    require(len(b) == n, "Truncated block")
    return b


def compact(f):
    t = take(f, 1)[0]
    if t < 253:
        return t
    n = int.from_bytes(take(f, {253: 2, 254: 4, 255: 8}[t]), "little")
    require(n >= {253: 253, 254: 65536, 255: 1 << 32}[t], "Non-minimal CompactSize")
    return n


@dataclass
class Tx:
    raw: bytes
    hash: bytes
    inputs: list
    outputs: list

    @property
    def txid(self):
        return self.hash[::-1].hex()


def read_tx(f, body):
    start = f.tell()
    take(f, 4)
    n = compact(f)
    require(n > 0, "Unexpected segwit or empty input vector")
    inputs = []
    for _ in range(n):
        prev = take(f, 32)[::-1].hex()
        ix = int.from_bytes(take(f, 4), "little")
        sig = take(f, compact(f))
        seq = int.from_bytes(take(f, 4), "little")
        inputs.append((prev, ix, sig, seq))
    outputs = []
    for _ in range(compact(f)):
        outputs.append((int.from_bytes(take(f, 8), "little"), take(f, compact(f))))
    take(f, 4)
    raw = body[start:f.tell()]
    return Tx(raw, sha256d(raw), inputs, outputs)


def merkle(layer):
    while len(layer) > 1:
        if len(layer) % 2:
            layer = layer + [layer[-1]]
        layer = [sha256d(a + b) for a, b in zip(layer[::2], layer[1::2])]
    return layer[0]


def order_control(tx, hs, h):
    ids = [i[0] for i in tx.inputs]
    keys = list(map(reversed_key, ids))
    return dict(height=h, txid=tx.txid, k=len(hs), outputs=len(tx.outputs),
                one_equal_output=bool(len(tx.outputs) == 1 and tx.outputs[0][0] == len(hs)*REWARD),
                wire_asc=keys == sorted(keys), wire_desc=keys == sorted(keys, reverse=True),
                numeric_asc=ids == sorted(ids), height_asc=hs == sorted(hs),
                height_desc=hs == sorted(hs, reverse=True),
                all_ff=all(v[0] == 255 for v in keys), source_heights=" ".join(map(str, hs)))


def full_mature_check(rewards, spent, focus):
    """Sensitivity outside the requested 55,000-height ranking frame."""
    results = {}
    for code, block, chosen in [
        ("union_before_S11", H11, set(focus[S11][1] + focus[S12][1])),
        ("S12_before_its_block", H12, set(focus[S12][1])),
    ]:
        last_key = min(reversed_key(t) for t, (h, _) in rewards.items() if h in chosen)
        extended, ahead = [], []
        for txid, (h, amount) in rewards.items():
            if not 1 <= h <= block-120 or amount != REWARD:
                continue
            key = reversed_key(txid)
            prior = spent.get(h, (block,))[0] < block
            if h > END and key > last_key:
                ahead.append(dict(height=h, txid=txid, prior_spend=spent[h][0] if prior else None))
            if not prior:
                extended.append((key, h))
        extended.sort(reverse=True)
        positions = [j for j, (_, h) in enumerate(extended, 1) if h in chosen]
        require(len(positions) == len(chosen), "Extended rank coverage")
        results[code] = dict(
            last_mature_height=block-120, exact_50_available=len(extended),
            available_above_55000=sum(h > END for _, h in extended),
            mature_above_55000_ahead_of_last_selected_including_spent=ahead,
            ranks=positions, p_max_rank_le_observed=hg(len(extended), positions[-1], len(chosen), len(chosen)))
    return results


def verify_chain(blocks, early):
    """Independent raw bytes through S12. Collect first spends and ordered controls.

    sample.dat is used only through height 56,180. long.bin supplies a separate
    sequence of 80-byte headers. This is not full consensus or script validation.
    """
    previous = bytes(32)
    seen, rewards, spent, focus, controls = Counter(), {}, {}, {}, []
    ledger_links = Counter()
    with (DATA / "sample.dat").open("rb") as f, (DATA / "long.bin").open("rb") as head:
        for h in range(H12 + 1):
            magic, length = struct.unpack("<4sI", take(f, 8))
            require(magic == bytes.fromhex("f9beb4d9"), f"Block magic #{h}")
            body = take(f, length)
            stream = io.BytesIO(body)
            header = take(stream, 80)
            require(header == take(head, 80) and header[4:36] == previous, f"Header #{h}")
            previous = sha256d(header)
            stamp = int.from_bytes(header[68:72], "little")
            txs = [read_tx(stream, body) for _ in range(compact(stream))]
            require(stream.tell() == length and merkle([t.hash for t in txs]) == header[36:68],
                    f"Merkle/size #{h}")
            seen["blocks"] += 1
            seen["transactions"] += len(txs)
            cb = txs[0]
            require(len(cb.inputs) == len(cb.outputs) == 1 and
                    cb.inputs[0][:2] == ("0"*64, 0xffffffff) and cb.txid not in rewards,
                    f"Coinbase #{h}")
            rewards[cb.txid] = h, cb.outputs[0][0]
            if h <= END:
                b = blocks[h]
                require((b["hash"], b["ntime"], b["block_size"], b["tx_count"], b["cb_txid"],
                         b["cb_scriptsig"], b["cb_value"], b["cb_spk"], b["nnonce"]) ==
                        (previous[::-1].hex(), stamp, length, len(txs), cb.txid,
                         cb.inputs[0][2].hex(), cb.outputs[0][0], cb.outputs[0][1].hex(),
                         int.from_bytes(header[76:80], "little")), f"Coinbase/SQLite #{h}")
                require(bytes(b[f"hdr{i}"] for i in range(76, 80)) == header[76:80],
                        f"Nonce bytes #{h}")
                if h:
                    script = cb.inputs[0][2]
                    require(script[5] in (1, 2) and
                            int.from_bytes(script[6:6+script[5]], "little") == b["extranonce"],
                            f"Counter #{h}")
                    seen["ranked_rewards"] += 1
            for index, tx in enumerate(txs[1:], 1):
                hs = []
                for prev, ix, _, _ in tx.inputs:
                    if h <= END:
                        ledger_links[(prev, ix, h, tx.txid, stamp)] += 1
                    if prev in rewards:
                        source, amount = rewards[prev]
                        require(ix == 0 and source not in spent and h - source >= 100,
                                f"Prevout #{source} spent at #{h}")
                        spent[source] = h, tx.txid
                        if amount == REWARD:
                            hs.append(source)
                if tx.txid in (S11, S12):
                    require(len(hs) == len(tx.inputs), "May inputs must all be exact 50 BTC rewards")
                    focus[tx.txid] = (tx, hs, h, stamp, previous[::-1].hex(),
                                      header[36:68][::-1].hex(), index, len(txs))
                if h < H11 and len(tx.inputs) == len(hs) >= 2:
                    controls.append(order_control(tx, hs, h))
    require(ledger_links == early, "Raw/SQLite input mismatch")
    require(set(focus) == {S11, S12}, "May transaction coverage")
    seen["sqlite_input_rows_matched"] = ledger_links.total()
    checks = dict(seen)
    checks["extended_maturity_check"] = full_mature_check(rewards, spent, focus)
    return spent, focus, controls, checks


def may_records(blocks, audit, evidence, ranks, spent, focus):
    result = {}
    for name, txid, bh, k in [("S11", S11, H11, 10), ("S12", S12, H12, 2)]:
        tx, hs, h, stamp, block_hash, root, index, count = focus[txid]
        series, can = evidence["series"][name], evidence["canonical"][txid]
        rec = can["json"]
        require(tx.raw.hex() == can["hex"] and series["txid"] == tx.txid == txid == rec["txid"]
                and series["height"] == h == bh == rec["status"]["block_height"]
                and rec["status"]["block_time"] == stamp and series["utc"] == utc(stamp)
                and rec["status"]["block_hash"] == block_hash, f"{name} archive/chain")
        require(len(hs) == k and len(set(hs)) == k and series["sources"] == [f"#{i}" for i in hs]
                and {i for i, a in audit.items() if a["series"] == name} == set(hs)
                and series["inputs"] == [x[0]+":0" for x in tx.inputs], f"{name} sources")
        for i, (prev, ix, sig, seq), archived in zip(hs, tx.inputs, rec["vin"], strict=True):
            a = audit[i]
            require(prev == a["cb_txid"] == archived["txid"] and ix == archived["vout"] == 0
                    and sig.hex() == archived["scriptsig"] and seq == archived["sequence"]
                    and archived["prevout"]["scriptpubkey"] == blocks[i]["cb_spk"]
                    and archived["prevout"]["value"] == blocks[i]["cb_value"] == REWARD
                    and a["txid"] == txid and int(a["vin"]) == k and a["spend_date"] == utc(stamp)
                    and spent[i] == (h, txid) and int(a["spend_height"]) == h,
                    f"{name} prevout #{i}")
        require(len(tx.outputs) == len(series["outputs"]) == len(rec["vout"]) == 1 and
                tx.outputs[0] == (k*REWARD, bytes.fromhex(rec["vout"][0]["scriptpubkey"]))
                and rec["vout"][0]["value"] == k*REWARD and rec["fee"] == 0 and
                Decimal(series["outputs"][0]["btc"])*SAT == k*REWARD, f"{name} outputs")
        wire = {label: [rd[0].get(i) for i in hs] for label, rd in ranks.items()}
        num = {label: [rd[1].get(i) for i in hs] for label, rd in ranks.items()}
        require(all(p[0].endswith("ff") for p in tx.inputs), "ff suffix")
        result[name] = dict(
            height=h, block_timestamp_utc=utc(stamp), block_hash=block_hash, merkle_root=root,
            tx_index_zero_based=index, block_tx_count=count, txid=txid, serialized_bytes=len(tx.raw),
            funding_heights_in_vin_order=hs, funding_txids=[v[0] for v in tx.inputs],
            input_count=k, output_btc=k*50, fee_sats=k*REWARD-sum(y[0] for y in tx.outputs),
            output_count=len(tx.outputs), destination=rec["vout"][0]["scriptpubkey_address"],
            output_script=tx.outputs[0][1].hex(), wire_desc_ranks_in_vin_order=wire,
            numeric_asc_ranks_in_vin_order=num, wire_ascending=wire["all"] == sorted(wire["all"], reverse=True),
            min_preblock_depth=h-max(hs), all_original_vout_zero=True,
            archive_hex_equals_raw=True)
    result["header_time_difference_seconds"] = focus[S12][3] - focus[S11][3]
    result["height_difference"] = H12-H11
    require(result["header_time_difference_seconds"] == 3805, "Interval")
    for i, row in audit.items():
        observed = spent.get(i)
        if int(row["spend_height"]) <= H12:
            require(observed == (int(row["spend_height"]), row["txid"]), f"Spend #{i}")
        else:
            require(observed is None, f"Later spend #{i}")
    return result


def describe_controls(rows):
    def group(samples):
        keys = ["wire_asc", "wire_desc", "numeric_asc", "height_asc", "height_desc",
                "one_equal_output", "all_ff"]
        counts = {k: sum(r[k] for r in samples) for k in keys}
        # Expected count, no assumption of independence between transactions.
        expectation = math.fsum(1 / math.factorial(r["k"]) for r in samples)
        return dict(n=len(samples), counts=counts, expected_wire_asc_uniform=expectation)
    return {
        "frame": "All ordinary transactions before block 56173 with >=2 inputs, all original 50 BTC coinbase outputs. Includes heights above 55000. No address clustering.",
        "all": group(rows),
        "by_size": {name: group([r for r in rows if lo <= r["k"] <= hi])
                    for name, lo, hi in [("2", 2, 2), ("3-4", 3, 4), ("5-9", 5, 9),
                                         ("10+", 10, 100000), ("10", 10, 10)]},
        "one_equal_output_10plus": group([r for r in rows if r["k"] >= 10 and r["one_equal_output"]]),
        "warning": "Vin order is empirically structured. 1/k! is a reference under uniform ordering, not a wallet-identification probability.",
    }



# Exact finite-sample tests. All counts are integers up to the reported decimal.
def probability(n, d):
    require(0 <= n <= d and d > 0, "Probability")
    return {"numerator": n, "denominator": d, "p": n/d}


def hg(N, K, n, x):
    """Upper-tail random subset probability P(X >= x), with inclusive ties."""
    require(0 <= K <= N and 0 <= n <= N, "Hypergeometric margins")
    return probability(sum(math.comb(K, i) * math.comb(N-K, n-i)
                           for i in range(max(x, n+K-N, 0), min(K, n)+1)), math.comb(N, n))


def fisher(x, nx, y, ny):
    """One-sided enrichment in group x, plus the probability-ordered two-sided test."""
    require(0 <= x <= nx and 0 <= y <= ny and nx+ny > 0, "Fisher table")
    tot = x + y
    weights = [math.comb(tot, i) * math.comb(nx+ny-tot, nx-i)
               for i in range(min(tot, nx)+1)]
    den = math.comb(nx+ny, nx)
    require(sum(weights) == den, "Vandermonde")
    return dict(table_yes_no=[[x, nx-x], [y, ny-y]],
                greater=probability(sum(weights[x:]), den),
                less=probability(sum(weights[:x+1]), den),
                two_sided=probability(sum(w for w in weights if w <= weights[x]), den))


def fair_at_least(trials, k):
    return probability(sum(math.comb(trials, j) for j in range(k, trials+1)), 1 << trials)


def rank_tests(blocks, ranks, spent, records):
    t11, t12 = (set(records[k]["funding_heights_in_vin_order"]) for k in ("S11", "S12"))
    both = t11 | t12
    tests = {}
    for name, (raw, num) in ranks.items():
        # Static historical inventories as requested, then a spendable-amount
        # sensitivity. Neither substitutes for the unobserved wallet membership.
        available = [h for h in raw if blocks[h]["cb_value"] == REWARD and h <= H11-120
                     and spent.get(h, (H11,))[0] >= H11]
        for pool_name, pool in (("static", list(raw)), ("available_50_before_S11", available)):
            N = len(pool)
            suffixes = Counter(blocks[h]["cb_txid"][-2:] for h in pool)
            wire = {h: i for i, h in enumerate(pool, 1)}
            ordered = sorted(pool, key=num.__getitem__)
            numrank = {h: i for i, h in enumerate(ordered, 1)}
            out = dict(N=N, ending_ff=suffixes["ff"], selected={}, earliest_height=min(pool),
                       through_height=max(pool))
            for code, selected in (("S11", t11), ("S12", t12), ("union", both)):
                hits = selected & wire.keys()
                n = len(hits)
                wr = sorted(wire[h] for h in hits)
                nm = sorted(numrank[h] for h in hits)
                out["selected"][code] = dict(
                    n=n, excluded_heights=sorted(selected-hits), ranks=wr,
                    numeric_asc_ranks=nm,
                    p_max_rank_le_observed=hg(N, wr[-1], n, n),
                    p_numeric_max_rank_le_observed=hg(N, nm[-1], n, n),
                    p_all_suffix_ff=hg(N, suffixes["ff"], n, n),
                    p_max_rank_given_all_suffix_ff=hg(suffixes["ff"], wr[-1], n, n),
                    p_any_one_common_suffix=probability(
                        sum(math.comb(c, n) for c in suffixes.values()), math.comb(N, n)),
                    top40_count=sum(v <= 40 for v in wr),
                    p_top40_at_least=hg(N, 40, n, sum(v <= 40 for v in wr)))
            left = [h for h in pool if h not in t11]
            residual = [i for i, h in enumerate(left, 1) if h in t12]
            ff_left = suffixes["ff"] - len(t11 & wire.keys())
            out["S12_after_S11"] = dict(
                N=len(left), ending_ff=ff_left, ranks=residual,
                p_max_rank_le_observed=hg(len(left), max(residual), 2, 2),
                p_max_rank_given_all_suffix_ff=hg(ff_left, max(residual), 2, 2))
            tests.setdefault(name, {})[pool_name] = out
    return {
        "null": "Uniform subsets of fixed input count in each specified inventory. BenSig conditional on the 11 matching inputs. Nos. in the available pool are RE-RANKED after filtering. S12 is also shown on a residual pool.",
        "limits": "Diagnostic tails, not independent discoveries. Fixed order convention, chosen transfers and correlated mining lists. No correction for publication or search over other wallets / orderings.",
        "populations": tests,
        "uniform_vin_order_given_inputs": probability(1, math.factorial(len(t11))*math.factorial(len(t12))),
        "S12_both_top3_if_random_partition_of_selected": hg(len(both), 3, len(t12), 2),
        "S12_first_two_if_uniform_among_eight_remaining_in_top18": hg(8, 2, 2, 2),
    }


def witness_counts(blocks):
    """Replay Grogan's additions screen across all heights with no spend features."""
    # clock[h] is the number of transactions in blocks strictly before h.
    clock, prior, by_key = [], 0, defaultdict(list)
    for h, b in enumerate(blocks):
        key = prior - b["extranonce"]
        clock.append(key)
        prior += b["tx_count"]
        if h > 0 and slot(b) not in (0, 2, 3, 4, 5):
            by_key[key].append(h)

    def neighbors(h, radius=100, tol=2):
        hs = []
        for k in range(clock[h]-tol, clock[h]+tol+1):
            items = by_key.get(k, [])
            hs.extend(items[bisect_left(items, h-radius):bisect_right(items, h+radius)])
        return sorted(hs)
    additions = indexed_csv(LEDGER / "additions_audit.csv")
    for h, row in additions.items():
        require(neighbors(h) == list(map(int, row["stock_witnesses"].split())),
                f"Stock witness mismatch #{h}")
    return neighbors


def candidate_rows(blocks, ranks, master, gpoet, audit, spent, neighbors, records):
    """All 55,000 rows in wire-descending order. The first row is rank 1."""
    all_r, all_num = ranks["all"]
    main_r, main_num = ranks["grogan"]
    ben_r, ben_num = ranks["bensig"]
    which = {h: k for k in ("S11", "S12") for h in records[k]["funding_heights_in_vin_order"]}
    rows = []
    for h in all_r:
        b = blocks[h]
        m, a, gp = master.get(h, {}), audit.get(h, {}), gpoet.get(h, {})
        sh, tx = spent.get(h, (None, None))
        cohort = ("grogan" if h in main_r else "bensig_only" if h in ben_r else
                  "borderline" if m else "other")
        role = which.get(h, "spent_before" if sh and sh < H11 else
                         "other_spend_in_interval" if sh else "not_spent_through_S12")
        rows.append(dict(rank_all=all_r[h], rank_grogan=main_r.get(h), rank_bensig=ben_r.get(h),
                         height=h, cb_txid=b["cb_txid"], reversed_hex=reversed_key(b["cb_txid"]).hex(),
                         numeric_asc_all=all_num[h], numeric_asc_grogan=main_num.get(h),
                         numeric_asc_bensig=ben_num.get(h), satoshis=b["cb_value"],
                         block_utc=utc(b["ntime"]), status_through_56180=role,
                         first_spend_through_56180=sh, spender_through_56180=tx,
                         cohort=cohort, grogan_label=m.get("label"), run=m.get("run_id"),
                         snapshot_status=m.get("spent_status"), audit_grade=a.get("grade"),
                         gpoet_tier=gp.get("tier"), gpoet_track=gp.get("track_id"),
                         slot=slot(b), extra_nonce=b["extranonce"], hdr79=b["hdr79"],
                         stock_witnesses=len(neighbors(h)) if h in main_r or h in ben_r else None))
    return rows


def union_profile(rows, n, key):
    head = [r for r in rows if r[key] and r[key] <= n]
    return dict(count=len(head), heights_in_order=[r["height"] for r in head],
                status_counts=dict(sorted(Counter(r["status_through_56180"] for r in head).items())),
                by_role={role: [r["height"] for r in head if r["status_through_56180"] == role]
                         for role in sorted({r["status_through_56180"] for r in head})},
                ranks_without_either_spend=[r[key] for r in head
                                            if r["status_through_56180"] not in ("S11", "S12")])


def exact_top_tests(top):
    """All 18 choose 6 partitions. Includes a re-optimized height threshold."""
    n = len(top)
    observed = frozenset(i for i, r in enumerate(top) if r["status_through_56180"] not in ("S11", "S12"))
    k = len(observed)
    require((n, k) == (18, 6), "Expected 18/6")
    heights = [r["height"] for r in top]
    by_height = sorted(range(n), key=heights.__getitem__, reverse=True)
    ht_rank = {i: n-j for j, i in enumerate(by_height)}
    # All upper-tail tables have the same denominator C(18,6).
    tails = [[hg(n, size, k, x)["numerator"] for x in range(k+1)] for size in range(n+1)]
    groups = Counter(r["slot"] for r in top)
    strata = {s: j for j, s in enumerate(sorted(groups))}
    slot_i = [strata[r["slot"]] for r in top]
    sizes = [groups[s] for s in sorted(groups)]
    scale = math.lcm(*sizes)
    # The Pearson test with fixed margins differs by an affine transformation
    # from sum(skip_s^2 / total_s). Scale to compare exact integers including ties.
    def metrics(missing):
        x = 0
        pbest = math.comb(n, k)
        for size, i in enumerate(by_height, 1):
            x += i in missing
            if size < n:
                pbest = min(pbest, tails[size][x])
        w = sum(ht_rank[i] for i in missing)
        bins = [0]*len(sizes)
        for i in missing:
            bins[slot_i[i]] += 1
        lane_stat = sum(v*v*(scale//z) for v, z in zip(bins, sizes))
        return (-pbest, w, abs(2*w-k*(n+1)), lane_stat)
    observed_stats = metrics(observed)
    exceed = [0]*4
    total = 0
    for chosen in it.combinations(range(n), k):
        new = metrics(frozenset(chosen))
        for j, stat in enumerate(new):
            exceed[j] += stat >= observed_stats[j]
        total += 1
    require(total == math.comb(n, k), "Permutation count")
    threshold = max(heights[i] for i in range(n) if i not in observed)
    late = [i for i in by_height if heights[i] > threshold]
    best_splits = [dict(last_included=heights[by_height[size]], newer=size,
                        newer_skips=len(set(by_height[:size]) & observed))
                   for size in range(1, n) if
                   tails[size][len(set(by_height[:size]) & observed)] == -observed_stats[0]]
    counts = {str(s): {"skip": sum(top[i]["slot"] == s for i in observed), "total": m}
              for s, m in sorted(groups.items())}
    return dict(
        null="All partitions of 6 skipped versus 12 used among the fixed top 18 equally likely.",
        cutoff_height=threshold, post_cutoff_skips=sorted(heights[i] for i in late),
        on_or_below_skips=sorted(heights[i] for i in observed if heights[i] <= threshold),
        cutoff_fisher=fisher(len(late), k, 0, n-k),
        p_newest_streak_at_least_observed=hg(n, k, len(late), len(late)),
        best_split=best_splits, min_nominal_one_sided=probability(-observed_stats[0], total),
        p_min_fisher_scanning_all_height_splits=probability(exceed[0], total),
        skipped_height_rank_sum=observed_stats[1],
        p_higher_height_rank_sum=probability(exceed[1], total),
        p_two_sided_height_rank_sum=probability(exceed[2], total),
        slot_counts=counts, p_omnibus_slot_pearson=probability(exceed[3], total))



def helix_optima(q, en, stamp, a, b, tenths=111, maxstep=None):
    """Count minimum-cost two-track covers with a,b together or apart.

    The most recent endpoint is j-1, the other endpoint 'old'. Fix the
    first vertex to track 0 to remove the exchange symmetry. Save a's color
    until b, then save whether they match. Only minimum scores per state
    are needed since all future costs depend on those state variables.
    """
    require(q[0] < a < b <= q[-1], "Helix markers")
    states = {(-1, 0, -1, -1): (0, 1)}
    for j in range(1, len(q)):
        now = q[j]
        nxt = {}
        for (old, latest, mark, same), (cost, n) in states.items():
            for prev, new_old, which in ((j-1, old, latest), (old, j-1, 1-latest)):
                newcost = cost
                if prev != -1:
                    h = q[prev]
                    step = en[now] - en[h]
                    if step <= 0 or (maxstep is not None and step > maxstep):
                        continue
                    residual = 10*(stamp[now]-stamp[h]) - tenths*step
                    newcost += not 2990 <= residual <= 15010
                relation = int(which == mark) if now == b else same
                key = (new_old, which, which if now == a else mark, relation)
                best, ways = nxt.get(key, (math.inf, 0))
                if newcost < best:
                    nxt[key] = newcost, n
                elif newcost == best:
                    nxt[key] = best, ways+n
        states = nxt
    out = {}
    for value, tag in [(1, "same"), (0, "opposite")]:
        eligible = [(cost, n) for (old, _, _, rel), (cost, n) in states.items()
                    if old >= 0 and rel == value]
        best = min((x[0] for x in eligible), default=None)
        out[tag] = {"min_misses": best, "covers": sum(n for c, n in eligible if c == best)}
    return out


def helix(blocks, main, ben, top):
    q = sorted(h for h in ben if 1400 <= h <= 1916)
    en = [b["extranonce"] for b in blocks]
    stamp = [b["ntime"] for b in blocks]
    adj = defaultdict(list)
    for i, j in it.combinations(q, 2):
        if en[i] >= en[j]:
            adj[i].append(j)
            adj[j].append(i)
    group, color = {}, {}
    count = 0
    for h in q:
        if h in group:
            continue
        count += 1
        stack = [h]
        group[h], color[h] = count, 0
        while stack:
            v = stack.pop()
            for w in adj[v]:
                if w not in group:
                    group[w], color[w] = count, 1-color[v]
                    stack.append(w)
                require(group[w] == count and color[v] != color[w], "Graph not bipartite")
    pair = sorted(r["height"] for r in top if 1400 <= r["height"] <= 1916)
    require(pair == [1603, 1760] and len(q) == 458 and count == 69, "Helix graph")
    a, b = pair
    total = 1 << (count-1)
    same = total//2 if group[a] != group[b] else (total if color[a] == color[b] else 0)
    cover = helix_optima(q, en, stamp, a, b)
    best = min(c["min_misses"] for c in cover.values() if c["min_misses"] is not None)
    require(best == 2 and sum(c["covers"] for c in cover.values() if c["min_misses"] == best)
            == 1 << 30, "Time-constrained DP")
    nhelix = sum(1400 <= h <= 1916 for h in main)
    forced = {}
    for h in pair:
        strand = [i for i in q if group[i] == group[h] and color[i] == color[h]]
        ix = strand.index(h)
        require(0 < ix < len(strand)-1, "Marker at component boundary")
        left, _, right = strand[ix-1:ix+2]
        require(all(group[z] == group[h] for z in q if left <= z <= right),
                "Interleaved component at marker")
        forced[h] = [
            dict(start=i, end=j, rise=en[j]-en[i],
                 residual_seconds=(10*(stamp[j]-stamp[i])-111*(en[j]-en[i]))/10)
            for i, j in ((left, h), (h, right))]
    return dict(
        frame=[1400, 1916], bensig_equals_lopp=len(q), grogan_heights_in_frame=nhelix,
        forced_neighbor_links=forced,
        components=count, incompatible_pairs=sum(len(v) for v in adj.values())//2,
        markers=[dict(height=h, component=group[h],
                      component_size=sum(x == group[h] for x in group.values()),
                      counter=en[h], track_gpoet=next(r["gpoet_track"] for r in top if r["height"] == h))
                 for h in pair],
        time_blind_unordered_covers=dict(same=same, opposite=total-same),
        timing_optima=cover,
        timing_rule="Minimize links outside 299..1501 s after subtracting 11.1 s per counter step (src/helix.py). Counts are combinatorial, not posterior probabilities.",
        p_at_least_two_in_18_by_interval=hg(len(main), nhelix, len(top), 2),
        skipped_vs_used_in_window=fisher(1, 6, 1, 12),
        p_one_skip_and_one_used_given_two=probability(6*12, math.comb(18, 2)),
        note="Only one used and one skipped in the window. No identified track labels outside it.")


def external_tests(rows, top, audit, neighbors):
    skip = [r for r in top if r["status_through_56180"] not in ("S11", "S12")]
    used = [r for r in top if r not in skip]
    main = [r for r in rows if r["rank_grogan"]]
    c = [r for r in main if r["audit_grade"] == "C"]
    ab = [r for r in main if r["audit_grade"] in ("A", "B")]
    require(len(c) == 13 and len(ab) == 20, "Grade controls")
    screens = {
        "medium": lambda r: r["grogan_label"] == "PATOSHI_MED",
        "not_bensig_lopp": lambda r: r["rank_bensig"] is None,
        "not_gpoet_A": lambda r: r["gpoet_tier"] != "A",
        "low_hdr79_lt16": lambda r: r["hdr79"] < 16,
        "has_stock_witness": lambda r: r["stock_witnesses"] > 0,
    }
    tests = {}
    for name, pred in screens.items():
        totals = {k: sum(pred(r) for r in sample) for k, sample in
                  (("skip", skip), ("used", used), ("grade_C", c), ("grade_AB", ab), ("main", main))}
        tests[name] = dict(counts=totals, skipped_vs_used=fisher(totals["skip"], 6, totals["used"], 12),
                           C_vs_skipped=fisher(totals["grade_C"], 13, totals["skip"], 6),
                           p_skip_ge_from_main=hg(len(main), totals["main"], len(skip), totals["skip"]))
    sensitivity = []
    for radius, tol in ((50, 1), (100, 2), (200, 4)):
        yes = {k: sorted(r["height"] for r in sample if neighbors(r["height"], radius, tol))
               for k, sample in (("skip", skip), ("used", used), ("grade_C", c), ("grade_AB", ab))}
        sensitivity.append(dict(height_radius=radius, clock_tolerance=tol, positive_heights=yes))
    return dict(
        group_sizes=dict(skip=len(skip), used=len(used), grade_C=len(c), grade_AB=len(ab), main=len(main)),
        screens=tests, stock_witness_sensitivity=sensitivity,
        C_distinct_spenders=len({audit[r["height"]]["txid"] for r in c}),
        same_run_and_gpoet_track_across_groups=[
            [r["height"], u["height"]] for r in skip for u in used
            if r["run"] == u["run"] and r["gpoet_track"] and r["gpoet_track"] == u["gpoet_track"]],
        warning="Grade C is an ascertained comparison of spent rewards co-spent outside the lanes. No comparable co-input data exist for the six. Mining labels overlap and can share errors. 'Collision' means coincidental classification, not a TXID collision.")


def single_input_controls(blocks, ranks, audit, evidence):
    """Illustrate the different branch of SelectCoins. Not a wallet reconstruction."""
    out = {}
    for k in ("S01", "S06", "S08", "S09", "S13", "S15"):
        item = evidence["series"][k]
        height = item["height"]
        h, = [h for h, row in audit.items() if row["series"] == k]
        eligible = [i for i in ranks["grogan"][1] if i <= height-120 and
                    (i not in audit or int(audit[i]["spend_height"]) >= height)]
        exact50 = [i for i in eligible if blocks[i]["cb_value"] == REWARD]
        out[k] = dict(height=height, input_height=h, first_eligible_50=exact50[0],
                      eligible_50_count=len(exact50), numeric_rank_50=exact50.index(h)+1,
                      numeric_rank_all_values=eligible.index(h)+1,
                      wire_rank_full=ranks["grogan"][0][h])
    return dict(records=out,
                caveat="Static Grogan proxy through 55000, recorded earlier spends removed, maturity at preceding block. S01/S06 are smaller payments, so lowest-larger branch is conditional on other credits. July uses archived evidence only; additional mining after 55000, change and actual inventory unknown.")



def conditional_partitions(top):
    """Consider conditioning on the observed maximum, then also the S11
    and S12 stopping positions. Recalibrate the same score under each law.
    """
    x = [r["height"] for r in top]
    order = sorted(range(18), key=x.__getitem__, reverse=True)
    used = [r["status_through_56180"] in ("S11", "S12") for r in top]
    cut = max(h for h, yes in zip(x, used) if yes)
    actual = {i for i, yes in enumerate(used) if not yes}
    observed_s12 = [i for i, r in enumerate(top) if r["status_through_56180"] == "S12"]
    tails = [[hg(18, n, 6, v)["numerator"] for v in range(7)] for n in range(18)]

    def scores(skips):
        value, n = math.comb(18, 6), 0
        for k, i in enumerate(order[:-1], 1):
            n += i in skips
            value = min(value, tails[k][n])
        return (sum(x[i] > cut for i in skips), -value,
                sum(1400 <= x[i] <= 1916 for i in skips))

    obs = scores(actual)
    groups = defaultdict(Counter)

    def record(key, score):
        group = groups[key]
        group["N"] += 1
        for j, label in enumerate(("post_cutoff_skips", "scan_min_fisher_score", "helix_skips")):
            group[label] += score[j] >= obs[j]

    # A uniform 12-subset, given max rank exactly 18, must include rank 18.
    for skips in it.combinations(range(17), 6):
        record("uniform_given_max_18", scores(set(skips)))

    for earlier in it.combinations(range(17), 9):
        missed = [i for i in range(17) if i not in earlier]
        score = scores(set(missed[2:]))
        record("J11_18_J12_2", score)
        if missed[:2] == observed_s12:
            record("also_fix_S12_at_1_and_3", score)
    require(groups["uniform_given_max_18"]["N"] == math.comb(17, 6)
            and groups["J11_18_J12_2"]["N"] == math.comb(17, 9)
            and groups["also_fix_S12_at_1_and_3"]["N"] == math.comb(14, 8), "Conditional masks")
    return {key: {name: probability(v, counts["N"]) for name, v in counts.items() if name != "N"}
            for key, counts in groups.items()}


@dataclass(frozen=True)
class Credit:
    key: str
    amount: int
    # Synthetic address ORDER only. No original memory addresses are available.
    ptr: int


def selector(credits, target, bit):
    """Python analogue of v0.2.7 SelectCoins with a supplied pass-zero bit tape.

    Inputs already pass the ownership, finality, maturity and spent checks.
    Numeric order is display-hex ascending. Pointer order models the common
    flat-address implementation of pair and set; it is not guaranteed by C++.
    """
    small, larger = [], None
    for c in sorted(credits, key=lambda x: x.key):
        if c.amount <= 0:
            continue
        if c.amount == target:
            return [c], 0
        if c.amount < target:
            small.append(c)
        elif larger is None or c.amount < larger.amount:
            larger = c
    best = sum(t.amount for t in small)
    if best < target:
        return ([larger] if larger else []), 0
    small.sort(key=lambda c: (c.amount, c.ptr), reverse=True)
    best_coins = set(small)
    rounds = 0
    while rounds < 1000 and best != target:
        rounds += 1
        total, reached, chosen = 0, False, set()
        for pass_no in (0, 1):
            if reached:
                break
            for c in small:
                if (bit(rounds, c) if pass_no == 0 else c not in chosen):
                    chosen.add(c)
                    total += c.amount
                    if total >= target:
                        reached = True
                        if total < best:
                            best, best_coins = total, chosen.copy()
                        # The inner loop actually continues. Strict improvement
                        # means a subsequent exact tie cannot replace the first.
                        chosen.remove(c)
                        total -= c.amount
    if larger is not None and larger.amount <= best:
        return [larger], rounds
    return sorted(best_coins, key=lambda c: c.ptr), rounds


def constructive_replay(blocks, ranks, spent, evidence, records):
    """Exhibit feasibility, never infer the actual rand() sequence."""
    m = ranks["grogan"][0]
    pool = [Credit(blocks[h]["cb_txid"], blocks[h]["cb_value"], -m[h]) for h in m
            if h <= H11-120 and spent.get(h, (H11,))[0] >= H11]
    irregular = {h: blocks[h]["cb_value"] for h in m if blocks[h]["cb_value"] != REWARD}
    change = {k: int(Decimal(evidence["series"][k]["outputs"][1]["btc"])*SAT)
              for k in ("S05", "S06", "S14")}
    extras = list(irregular.values()) + list(change.values())
    require(not any(sum(sub) % REWARD == 0 for n in range(1, len(extras)+1)
                    for sub in it.combinations(extras, n)), "Irregular subset has an exact multiple")
    # These smaller credits cannot combine with a nonempty irregular subset to
    # reach a multiple of 50. Relative addresses are irrelevant across values.
    pool += [Credit(evidence["series"][k]["txid"], value, j+1)
             for j, (k, value) in enumerate(change.items())]
    runs = {}
    for code in ("S11", "S12"):
        expected = records[code]["funding_txids"]
        limit = max(records[code]["wire_desc_ranks_in_vin_order"]["grogan"])
        called = Counter()

        def bit(rep, c):
            called[rep] += 1
            # First iteration includes the fee rewards and misses the exact target.
            # Second iteration zeros those, then enforces the observed prefix;
            # deliberately include every later 50 to test that ties are preserved.
            return rep == 1 or (c.amount == REWARD and (c.key in expected or -c.ptr > limit))

        chosen, rounds = selector(pool, len(expected)*REWARD, bit)
        require([c.key for c in chosen] == expected and rounds == 2 and
                called[2] == called[1] == len(pool), "Constructive " + code)
        runs[code] = dict(wallet_credits=len(pool), first_pass_draws_per_round=called[1],
                          rounds=rounds, vin_order_verified=True, synthetic_ptr_ranks=[-c.ptr for c in chosen])
        chosen = set(chosen)
        pool = [c for c in pool if c not in chosen]
    return dict(note="Constructed pass-zero decisions, not predictions. Sorted by value then a hypothetical monotone address order. Example includes 4 rewards with fees and 3 archived change credits. All seven nonstandard credits have no nonempty subset summing to a multiple of 50.",
                fee_rewards_satoshis=irregular, change_satoshis=change, runs=runs,
                per_round_probability_exclude_all_four=probability(1, 16),
                p_no_clean_round_in_1000_iid=(15/16)**1000,
                upper_bound_too_few_50_heads_any_round=1000*sum(math.comb(100, i) for i in range(10))/2**100,
                bound_explanation="Each round has at least 100 exact-50 credits. Fewer than ten heads among all implies fewer than ten among the first 100, then union bound across 1000. The 100 BTC case needs only two.")


def fair_mask(pool, selected):
    positions = [j for j, h in enumerate(pool, 1) if h in selected]
    require(len(positions) == len(selected), "Missing wallet item")
    last, k = positions[-1], len(selected)
    return dict(positions=positions, prefix="".join("1" if h in selected else "0" for h in pool[:last]),
                trials_to_kth_hit=last, k=k, p_at_most_trials=fair_at_least(last, k),
                p_exact_trials=probability(math.comb(last-1, k-1), 2**last),
                p_specific_prefix=probability(1, 2**last))


def two_spend_pattern(pool, order, sets):
    out = {}
    for name in order:
        out[name] = fair_mask(pool, sets[name])
        pool = [h for h in pool if h not in sets[name]]
    n = sum(out[name]["trials_to_kth_hit"] for name in order)
    k = sum(out[name]["k"] for name in order)
    out["p_exact_pair_of_prefixes"] = probability(1, 2**n)
    out["p_total_trials_at_most_observed"] = fair_at_least(n, k)
    return out


def inventory_sensitivity(blocks, pool, records):
    """Which of the six gaps, if any, have to be wallet members?

    Keep all 12 actual inputs and a tail beyond the last hit. Enumerate
    every possible membership pattern for the six. Match by constructing
    only the required prefix decisions, remaining decisions arbitrary.
    """
    used = {h for code in ("S11", "S12") for h in records[code]["funding_heights_in_vin_order"]}
    gaps = [h for h in pool[:18] if h not in used]
    require(len(gaps) == 6 and len(pool) > 18, "Gaps")
    base = {h: Credit(blocks[h]["cb_txid"], REWARD, -j)
            for j, h in enumerate(pool[:30], 1)}
    examples = []
    for present in range(7):
        matches = 0
        for subset in it.combinations(gaps, present):
            available = [c for h, c in base.items() if h not in gaps or h in subset]
            bit_count = 0
            for name in ("S11", "S12"):
                ids = records[name]["funding_txids"]
                end = min(c.ptr for c in available if c.key in ids)
                bit_count += sum(c.ptr >= end for c in available)
                chosen, rounds = selector(available, REWARD*len(ids),
                                          lambda _, c: c.key in ids or c.ptr < end)
                require(rounds == 1 and [c.key for c in chosen] == ids, "Membership construction")
                available = [c for c in available if c not in chosen]
            require(bit_count == 14 + present, "Membership prefix")
            matches += 1
        examples.append(dict(gaps_present=present, inventories_matched=matches,
                             p_specific_prefixes_per_inventory=probability(1, 2**(14+present))))
    return dict(total_matched=sum(e["inventories_matched"] for e in examples), by_count=examples,
                scope="Hypothetical equal-value pool with a tail. All 12 actual inputs present. Vary only the six unused Grogan top-18 rewards. Each pattern is feasible with a different constructed bit tape. No membership priors or equal likelihood implied.")


def mechanism(blocks, ranks, spent, top, records, evidence):
    m = ranks["grogan"][0]
    sets = {k: set(records[k]["funding_heights_in_vin_order"]) for k in ("S11", "S12")}
    pool = [h for h in m if blocks[h]["cb_value"] == REWARD and h <= H11-120
            and spent.get(h, (H11,))[0] >= H11]
    require(pool[:18] == [r["height"] for r in top], "Top18 availability")
    forward = two_spend_pattern(pool, ("S11", "S12"), sets)
    reverse = two_spend_pattern(pool, ("S12", "S11"), sets)
    cut = max(sets["S11"] | sets["S12"])
    truncated = two_spend_pattern([h for h in pool if h <= cut], ("S11", "S12"), sets)
    j, k = forward["S11"]["trials_to_kth_hit"], forward["S11"]["k"]
    q, ell = forward["S12"]["trials_to_kth_hit"], forward["S12"]["k"]
    require((j, k, q, ell) == (18, 10, 2, 2), "Expected observed stopping indices")
    # Under fair independent trials, the first k hits are fixed by a length-J
    # prefix. The other 8 available coins within the window are S12 candidates.
    first, second = fair_at_least(j, k), fair_at_least(j-k, ell)
    post = [h for h in pool[:j] if h > cut]
    # If the cutoff excludes a spend, likelihood is zero. Above the maximum
    # selected height, deleting one miss before the end halves the tape space.
    endpoints = sorted([cut] + post)
    profile = []
    for lo, hi in zip(endpoints, endpoints[1:] + [END+1]):
        ratio = 2**sum(h > lo for h in post)
        profile.append(dict(inclusive_cutoff_range=[lo, hi-1], relative_prefix_likelihood=ratio))
    return dict(
        model="Assume one available pool ordered by descending serialized hash among equal credits, and independent fair trials on a successful round. Conditions on values, targets, branch, common ordering and sufficient equal credits; neither the allocator nor rand() is observed.",
        forward=forward, reverse_creation_sensitivity=reverse,
        p_both_spends_within_18=probability(first["numerator"]*second["numerator"],
                                            first["denominator"]*second["denominator"]),
        p_S11_skip_fixed_1_and_3=probability(1, 4),
        p_S11_skip_fixed_1_and_3_given_J18=probability(math.comb(j-3, k-1), math.comb(j-1, k-1)),
        p_S12_first_two_remaining_given_S11=probability(1, 4),
        # If S11 omits 1,3 but takes 2 (010), S12 needs 11; if S11
        # omits all three (000), S12 needs 101. Marginalize over rank 2.
        p_S11_takes_2_and_S12_takes_1_and_3=probability(1, 32),
        p_S12_takes_1_and_3_after_S11_marginal_over_2=probability(3, 64),
        note="Ranks 1 and 3 were noticed after observing S12. Prefix masses and fixed-pattern examples are NOT significance levels. The inspected code scans the full vector; J refers to the decisive prefix, not the loop length.",
        cutoff_sensitivity=dict(max_used_height=cut, cutoff_mask=truncated,
                                p_uniform_12_max_height_at_most_observed_main=hg(
                                    len(m), sum(h <= cut for h in m), 12, 12),
                                p_uniform_12_max_height_at_most_observed_available50=hg(
                                    len(pool), sum(h <= cut for h in pool), 12, 12),
                                impossible_below=cut, relative_to_full=profile,
                                note="Likelihood ratios condition on fair successful exact-50 rounds, unchanged order and no other missing coins. Profiled on this sample, not Bayes factors."),
        conditional_skip_tests=conditional_partitions(top),
        unobserved_membership=inventory_sensitivity(blocks, pool, records),
        constructive_replay=constructive_replay(blocks, ranks, spent, evidence, records))



def conditional_membership(rows, max_rank):
    """Condition on the global extreme rank and remove prior spends.

    All observations in the window pay exactly 50. This diagnostic asks
    about mining-list overlap holding the rank window fixed, not ownership.
    """
    window = rows[:max_rank]
    avail = [r for r in window if r["status_through_56180"] != "spent_before"]
    require(all(r["satoshis"] == REWARD and H11-r["height"] >= 120 for r in window), "Amounts")
    used = [r for r in avail if r["status_through_56180"] in ("S11", "S12")]
    out = {}
    for key in ("rank_grogan", "rank_bensig"):
        N, K = len(avail), sum(bool(r[key]) for r in avail)
        n, x = len(used), sum(bool(r[key]) for r in used)
        latest = window[-1]
        endpoint = {}
        if latest in used:
            # Useful if the threshold is the maximum observed global rank.
            hit = int(bool(latest[key]))
            endpoint = {"p_also_fix_last_row_used": hg(N-1, K-hit, n-1, x-hit)}
        out[key] = dict(N=N, in_list=K, used=n, used_in_list=x,
                        p_at_least=hg(N, K, n, x), **endpoint)
    return out


def stratified_witness(rows):
    """Exact C-vs-skipped comparison within historical lane eras."""
    strata = []
    # The same four descriptive eras used in the ledger's gross count.
    for lo, hi in [(1, 18004), (18005, 21296), (21297, 25735), (25736, 54316)]:
        scope = [r for r in rows if r["rank_grogan"] and lo <= r["height"] <= hi]
        c = [r for r in scope if r["audit_grade"] == "C"]
        missed = [r for r in scope if r["rank_grogan"] <= 18 and r["status_through_56180"]
                  not in ("S11", "S12")]
        pos = sum(r["stock_witnesses"] > 0 for r in c)
        require(not any(r["stock_witnesses"] for r in missed), "Skip screen")
        strata.append(dict(heights=[lo, hi], grade_C=len(c), skips=len(missed), positive_C=pos,
                           positive_skips=0, positive_only_in_C=hg(len(c)+len(missed), len(c), pos, pos)))
    # Observed maximum possible enrichment, so the tail equals the probability
    # of putting all positives in C in every stratum under within-era permutation.
    p = math.prod(Fraction(z["positive_only_in_C"]["numerator"], z["positive_only_in_C"]["denominator"])
                  for z in strata)
    return dict(strata=strata, p=probability(p.numerator, p.denominator),
                warning="Same ascertainment and group-dependence caveats as unstratified comparison.")


def alternative_orders(blocks, ranks, spent, records):
    """How many exact-50 candidates would the alternative orders need to scan?"""
    wire, numeric = ranks["grogan"]
    ids = [i for i in wire if blocks[i]["cb_value"] == REWARD and spent.get(i, (H11,))[0] >= H11]
    options = {
        "raw_desc": ids, "raw_asc": ids[::-1],
        "numeric_asc": sorted(ids, key=numeric.__getitem__),
        "numeric_desc": sorted(ids, key=numeric.__getitem__, reverse=True),
        "newest_first": sorted(ids, reverse=True), "oldest_first": sorted(ids),
    }
    out = {}
    for label, pool in options.items():
        result = {}
        for name in ("S11", "S12"):
            targets = records[name]["funding_heights_in_vin_order"]
            index = {i: j for j, i in enumerate(pool, 1)}
            pos = [index[h] for h in targets]
            result[name] = dict(positions_in_vin_order=pos, trials_to_last_hit=max(pos),
                                reverse_of_search_order=(pos == sorted(pos, reverse=True)))
            pool = [i for i in pool if i not in targets]
        out[label] = result
    return out


def csv_bytes(rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode()


def compute():
    blocks, early, master, main, ben, audit, evidence, gpoet = load_ledger()
    ranks = ranks_and_checks(blocks, main, ben, audit)
    spent, focus, controls, checks = verify_chain(blocks, early)
    records = may_records(blocks, audit, evidence, ranks, spent, focus)
    neighbors = witness_counts(blocks)
    rows = candidate_rows(blocks, ranks, master, gpoet, audit, spent, neighbors, records)
    top = [r for r in rows if r["rank_grogan"] and r["rank_grogan"] <= 18]
    selected = [r for r in rows if r["status_through_56180"] in ("S11", "S12")]
    skips = [r for r in top if r not in selected]
    require(len(selected) == 12 and [r["rank_grogan"] for r in skips] == [6, 9, 10, 12, 14, 15]
            and all(r["snapshot_status"] == "unspent" for r in skips)
            and all(r["wire_ascending"] for r in (records["S11"], records["S12"])), "Rank result")
    max_rank = max(r["rank_all"] for r in selected)
    require(max_rank == 59, "Global window")
    checks.update(dict(
        genesis_verified_excluded=True, highest_verified_height=H12,
        prior_spent_ranked=sum(r["status_through_56180"] == "spent_before" for r in rows),
        snapshot_date=evidence["snapshot_date"], verified_main_reverse_ranks=len(main & audit.keys()),
        main_vs_ben=dict(common=len(main & ben), grogan_only=len(main-ben), bensig_only=len(ben-main)),
        bensig_original_sha256=BENSIG_SHA, bensig_same_heights_as_lopp=True,
        stock_witness_additions_crosschecked=572,
        scope="Raw legacy blocks 0..56180 matched headers, Merkle roots and transaction IDs. SQLite covers 0..55000. No script execution, full consensus validation, or live UTXO checks. Later statuses are from the archived ledger."))
    aux = {"ranks.csv": csv_bytes(rows), "pre_may_controls.csv": csv_bytes(controls)}
    result = {
        "schema": 1,
        "inputs_sha256": PIN,
        "output_sha256": {name: digest(content) for name, content in aux.items()},
        "historical_source": {
            "bitcoin_commits": SOURCES,
            "read_only_check_flag": "--verify-source",
            "normalized_selectcoins_sha256": SELECTOR_SHA,
            "v0.2.7": {"map_and_fee": "main.cpp:37,54", "maturity": "main.h:20,672-676 main.cpp:608-613",
                       "uint256": "uint256.h:214-224,294-299,366-369",
                       "db": "db.h:158-175,342-345 db.cpp:98,514-565 serialize.h:537-541",
                       "selection": "main.cpp:2713-2812", "vin_and_spent": "main.cpp:2836-2842,2876-2880,2928-2936"},
            "interpretation": "mapWallet orders numeric hashes, not reversed display bytes. Equal credits are secondarily sorted by CWalletTx pointer. Monotone allocation on default Berkeley DB Btree reload could connect pointer rank to serialized keys. No allocator trace exists here.",
        },
        "verification": checks,
        "rank_definition": "One-based descending bytes.fromhex(display_txid)[::-1]. Also provide ascending numeric (display) ranks. The ledger CSV reverse_rank is ascending. Null ranks indicate nonmembership.",
        "transactions": records,
        "grogan_top18": top, "grogan_skipped_six": skips, "all_top40": rows[:40],
        "global_through_last_input": rows[:max_rank],
        "windows": {"all_top40": union_profile(rows, 40, "rank_all"),
                    "all_top59": union_profile(rows, max_rank, "rank_all"),
                    "bensig_top17": union_profile(rows, 17, "rank_bensig"),
                    "bensig_top18": union_profile(rows, 18, "rank_bensig"),
                    "grogan_top18": union_profile(rows, 18, "rank_grogan")},
        "concentration": rank_tests(blocks, ranks, spent, records),
        "membership_within_available_window": {str(n): conditional_membership(rows, n) for n in (40, max_rank)},
        "cutoff_and_slots": exact_top_tests(top),
        "double_helix": helix(blocks, main, ben, top),
        "collision_diagnostics": external_tests(rows, top, audit, neighbors),
        "collision_by_era": stratified_witness(rows),
        "stochastic_selector": mechanism(blocks, ranks, spent, top, records, evidence),
        "alternative_candidate_orders": alternative_orders(blocks, ranks, spent, records),
        "pre_may_multi_input_controls": describe_controls(controls),
        "single_input_controls": single_input_controls(blocks, ranks, audit, evidence),
        "limits": [
            "Retrospective analysis of selected cases. Exact tails are conditional on their named nulls.",
            "The two transactions have distinct inputs and outputs. Block timestamps do not fix construction order.",
            "Mining labels do not prove membership in a particular wallet or link ownership to any person.",
            "Uniform samples, random vin order and independent fair decisions are different reference models.",
        ],
    }
    aux["results.json"] = (json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    return result, aux


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare generated bytes without writing")
    parser.add_argument("--verify-source", action="store_true", help="Also inspect pinned local Bitcoin Git blobs")
    args = parser.parse_args()
    if args.verify_source:
        verify_source()
    result, files = compute()
    for name, content in files.items():
        path = HERE / name
        require(not path.is_symlink() and path.resolve().parent == HERE, f"Unsafe output {path}")
        if args.check:
            require(path.read_bytes() == content, f"Output differs: {path}")
        else:
            path.write_bytes(content)
        print("Checked" if args.check else "Wrote", name, len(content), digest(content))
    print("Six skips (Grogan rank, height)", [(r["rank_grogan"], r["height"])
                                               for r in result["grogan_skipped_six"]])
    print("Top 40", result["windows"]["all_top40"]["status_counts"])
    print("Cutoff scan p", result["cutoff_and_slots"]["p_min_fisher_scanning_all_height_splits"]["p"])


if __name__ == "__main__":
    main()

