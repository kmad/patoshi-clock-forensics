"""Wallet-cohort order diagnostics. Run single-threaded with Python -B -S.

Uses only pinned public data and the prior May read-only parser. No network,
wallet/key operations, coin control or replay of proof-of-work.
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
import random
import sqlite3
import struct
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = ROOT / "extensions/may2010_coin_selection"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PRIOR))
from audit_may2010 import (DATA, LEDGER, PIN, REWARD, S11, S12, compact, digest,
                          indexed_csv, merkle, read_tx, require, reversed_key, take)

PIZZA = "a1075db55d416d3ca199f55b6084e2115b9345e16c5cf302fc80e9d5fbf5d48d"
END = 55_000
LAST = 59_571
FIVE = {0, 2, 3, 4, 5}


@dataclass
class Payment:
    id: str
    h: int
    ins: list
    outs: list


def load():
    for name in ("sample.dat", "long.bin", "blocks_0_55000.sqlite.gz",
                 "spent_rewards_audit.csv", "satoshi_summary_exact.json",
                 "satoshi_blocks_master.csv.gz"):
        path = (DATA if name in {"sample.dat", "long.bin"} else LEDGER) / name
        require(digest(path.read_bytes()) == PIN[name], name)
    data = gzip.decompress((LEDGER / "blocks_0_55000.sqlite.gz").read_bytes())
    require(data[18:20] == bytes([2, 2]), "SQLite WAL flags")
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(data[:18] + b"\1\1" + data[20:])
        db.execute("pragma temp_store=memory")
        db.execute("pragma query_only=on")
        blocks = list(db.execute("select height, cb_txid, extranonce, tx_count, nnonce, hdr79 from blocks order by height"))
        links = defaultdict(list)
        for prev, n, sh, tx in db.execute("select prev_txid,prev_vout,spend_height,spend_txid from early_spends order by rowid"):
            links[(sh, tx)].append((prev, n))
    finally:
        db.close()
    coin, byid, payments = [], {}, {}
    with (DATA / "sample.dat").open("rb") as raw, (DATA / "long.bin").open("rb") as head:
        for h in range(LAST+1):
            magic, length = struct.unpack("<4sI", take(raw, 8))
            require(magic == bytes.fromhex("f9beb4d9"), "Block magic")
            b = take(raw, length)
            stream = io.BytesIO(b)
            header = take(stream, 80)
            require(header == take(head, 80), f"Noncanonical block {h}")
            txs = [read_tx(stream, b) for _ in range(compact(stream))]
            require(stream.tell() == length and merkle([t.hash for t in txs]) == header[36:68], f"Merkle {h}")
            cb = txs[0]
            require(len(cb.outputs) == 1 and cb.txid not in byid, "Coinbase")
            byid[cb.txid] = h
            coin.append((cb.txid, cb.outputs[0][0]))
            if h <= END:
                require(blocks[h][:2] == (h, cb.txid) and blocks[h][3] == len(txs), f"SQLite {h}")
            for t in txs[1:]:
                payments[t.txid] = Payment(t.txid,h,[(prev, ix) for prev,ix,_,_ in t.inputs],t.outputs)
    early = {(t.h,t.id):t.ins for t in payments.values() if t.h <= END}
    require({key:Counter(val) for key,val in links.items()} ==
            {key:Counter(val) for key,val in early.items()}, "Input links differ")
    checks = dict(raw_last=LAST, headers=LAST+1, sqlite_ordinary=len(early),
                  sqlite_input_refs=sum(map(len, links.values())),
                  sqlite_rowid_order_matches=sum(v == links[k] for k,v in early.items()))
    audit = indexed_csv(LEDGER / 'spent_rewards_audit.csv')
    main = {h for h,r in indexed_csv(LEDGER / 'satoshi_blocks_master.csv.gz').items()
            if r['label'] in ('PATOSHI_MED', 'PATOSHI_HIGH')}
    ev = json.loads((LEDGER / 'satoshi_summary_exact.json').read_text())['evidence']
    return blocks, coin, byid, payments, audit, main, ev, checks


def direct(t, byid):
    return [byid[p] for p, v in t.ins if v == 0 and p in byid]


def pure(t, byid, coin):
    hs = direct(t, byid)
    return len(hs) == len(t.ins) and all(coin[h][1] == REWARD for h in hs)


def asc(xs):
    return all(a < b for a,b in it.pairwise(xs))


def taus(xs):
    if len(xs)<2:
        return None
    n = math.comb(len(xs), 2)
    return 1 - 2 * sum(a>b for a,b in it.combinations(xs,2))/n


def pref(tx):
    return [bytes.fromhex(p)[::-1] for p,_ in tx.ins]


def brief(t,byid):
    hs = direct(t,byid)
    return (t.h, t.id[:10], len(t.ins), len(hs), len(t.outs),
            asc(pref(t)),round(taus(pref(t)) or 0,3),round(taus(hs) or 0,3),
            min(hs, default=0),max(hs, default=0), t.outs[0][1].hex()[:16])

