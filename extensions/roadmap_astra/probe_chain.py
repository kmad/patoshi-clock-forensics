"""Read-only block/ledger reconciliation and observable BitcoinMiner policy tests.
No script execution, mining or full consensus validation. Amounts are satoshis.
"""
from __future__ import annotations
import csv
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
ARCH = HERE.parent / "may2010_coin_selection"
sys.path.insert(0, str(ARCH))
# Pinned archive verification, WAL flags changed only on an in-RAM copy.
import audit_may2010 as prev

SAT, REWARD = prev.SAT, prev.REWARD
CENT = 1_000_000
END = 55000
ENVS = {**os.environ, "TMPDIR": str(HERE), "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
        "GIT_TERMINAL_PROMPT": "0"}
GIT = Path("/Library/Developer/CommandLineTools/usr/bin/git")
SOURCES = {
    "v0.1.5": "8dca7864f793072701f810e4c5ea12a6e1087085",
    "v0.1.6test1": "956468c29adcbff83ab7c2e52d91f8e87b704853",
    "v0.2.0": "e2c2648c14f4b87d331dbc30f0f2bd4aab9ce7e6",
    "v0.2.2": "e4806597650d8a17f1da7a5b5501eb367ea786fc",
    "v0.2.4": "75199de534a590329a3b636d63fade2e4544ce97",
    "v0.2.5": "0184604aaf21f8279df9ecbee7be4fbf0bbf99c1",
    "v0.2.6": "cb420a1dfc23d3c11c5281ed8f7ae003c2f61594",
    "v0.2.7": "c2430126d75318508836a24f90d3524320190465",
    "v0.2.8": "2d98de1b3ae2ade8b1e5493bc63c0c1d776deeb1",
    "v0.2.9": "42605ce8bcc9bd01b86491c74fee14de77960868",
    "v0.2.10": "f93d5f9ffe1e12079e560a735111735924726a06",
    "v0.2.11": "e5681bb12154bae75977d091190e924d8e6984cd",
    "v0.2.12": "24ba1b64e93baafba2657ba7d8b63c759c3439ce",
    "v0.2.13": "68b973a913fd1569d3a9a444d4233b15f7866e3e",
    "v0.3.0": "d77eac25b2ecd8e6ff5619cfa57d0ebc0682ed09",
}
CHECK = prev.require


def sha_file(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cpp_sources():
    """Emit a line-accurate index from immutable local Git objects."""
    def read(oid, path):
        cmd = [str(GIT) if GIT.exists() else "git", "--no-optional-locks", "-C",
               str(ROOT.parent / "btc/bitcoin"), "cat-file", "blob", oid + ":" + path]
        return subprocess.check_output(cmd, env=ENVS).decode("latin1").replace("\r", "")
    index = {}
    for tag, oid in SOURCES.items():
        text = read(oid, "main.cpp")
        hdr = read(oid, "main.h")

        def line(fragment, start=0, string=text):
            return string.count("\n", 0, string.index(fragment, start)) + 1

        p = text.index(" BitcoinMiner()\n{")
        body = text[p:text.index("\n}", p)]
        both = "nTransactionsUpdated != nTransactionsUpdatedLast && GetTime() - nStart > 60"
        CHECK(both in body and "pindexPrev != pindexBest" in body and
              body.count("++bnExtraNonce") == 1, "Miner logic " + tag)
        CHECK("mapTransactions.begin()" in body and "while (fFoundSomething" in body
              and "GetBlockValue(nFees)" in body, "Template assembly " + tag)
        CHECK('strCommand == "mempool"' not in text, "Unexpected mempool message")
        old = "nBytes < 10000" in hdr and "pblock->vtx.size() < 100" in body
        if not old:
            CHECK("nBytes < 60000 && nBlockSize < 80000" in hdr and
                  "nBytes < 3000 && nBlockSize < 200000" in hdr and
                  "tx.GetMinFee(nBlockSize)" in body, "fee era " + tag)
        CHECK("txout.nValue < CENT" in hdr, "dust floor " + tag)
        index[tag] = dict(
            commit=oid, BitcoinMiner=line(" BitcoinMiner()\n{", p),
            no_peer_wait=line("while (vNodes.empty())", p),
            snapshot=line("nTransactionsUpdatedLast =", p),
            coinbase=line("++bnExtraNonce", p),
            map_transactions=line("mapTransactions.begin()", p),
            fees=line("tx.GetMinFee(", p),
            min_fee_main_h=line("int64 GetMinFee(", string=hdr),
            fee_rule="initial_count" if old else "byte_thresholds",
            start_search=line("nStart = GetTime()", p),
            nonce_wrap=line("tmp.block.nNonce == 0", p),
            new_parent=line("pindexPrev != pindexBest", p),
            updated_and_elapsed_gt_60=line(both, p),
            update_lines=[i for i, s in enumerate(text.splitlines(), 1) if "nTransactionsUpdated++" in s],
            header_time_update=line("tmp.block.nTime = pblock->nTime = max", p),
            poll_nonces=262144 if "0x3ffff" in body else 65536,
            inventory_request=line('strCommand == "inv"'),
            transaction_process=line('strCommand == "tx"'),
            explicit_mempool_request_handler=False)
    return index


def projected_order(ids, deps, key=lambda x: x):
    """Repeat numeric-txid scans, admitting included parents immediately.

    Condition on the final set being simultaneously eligible, and ignore
    transactions absent from the final block. Production miner may differ.
    """
    waiting = sorted(ids, key=key)
    ready, order, passes = set(), [], 0
    while waiting:
        remain = []
        passes += 1
        for v in waiting:
            if deps[v] <= ready:
                ready.add(v)
                order.append(v)
            else:
                remain.append(v)
        CHECK(len(remain) < len(waiting), "Cycle")
        waiting = remain
    return order, passes


def minfee(size, dust, used_bytes, position, old):
    # position is the current length of vtx including the coinbase.
    free = (position < 100 and size < 10000) if old else (
        (size < 60000 and used_bytes < 80000) or (size < 3000 and used_bytes < 200000))
    return max(int(dust), 0 if free else 1 + size // 1000) * CENT


class Ledger:
    def __init__(self):
        blocks, self.early, self.master, self.main, self.ben, self.audit, self.ev, gp = prev.load_ledger()
        self.blocks = blocks
        self.time = [b["ntime"] for b in blocks]
        self.x = [b["tx_count"]-1 for b in blocks]
        self.fees = [b["cb_value"]-REWARD for b in blocks]
        self.en = [b["extranonce"] for b in blocks]
        self.slot = [prev.slot(b) for b in blocks]
        self.hdr = [b["hdr79"] for b in blocks]
        self.outside = {h for h in range(1, END+1) if self.slot[h] not in (0, 2, 3, 4, 5)}
        self.run = {h: int(self.master[h]["run_id"]) for h in self.main}
        self.high = {h for h in self.main if self.master[h]["label"] == "PATOSHI_HIGH"}
        self.gp = {h for h, g in gp.items() if g["tier"] == "A" and h <= END}
        runfile = HERE.parent / "lane_transitions_and_december/december_external_miner_track_RUN0704.csv"
        timed = ROOT / "review/late_368.csv"
        self.track704 = set(prev.indexed_csv(runfile))
        self.spring = {h: int(r["run"]) for h, r in prev.indexed_csv(timed).items()}
        CHECK(len(self.track704) == 91 and len(self.spring) == 368, "Derived files")
        csvfile = DATA / "blocks_0_70000.csv"
        CHECK(sha_file(csvfile) == "91fff5d036af03a85dabfb537b217fb20cf6d39cdfd70f7c959899ef905e93f4", "CSV")
        with csvfile.open() as f:
            for h, row in enumerate(csv.DictReader(f)):
                if h > END:
                    break
                b = blocks[h]
                CHECK(int(row["height"]) == h and b["hash"] == row["hash"] and
                      int(row["time"]) == b["ntime"] and int(row["ntx"]) == b["tx_count"]
                      and int(row["extranonce"]) == b["extranonce"] and
                      int(Decimal(row["cb_value"])*SAT) == b["cb_value"], f"CSV/DB {h}")
        self.pins = {**prev.PIN, **{p.name: sha_file(p) for p in
                     [ARCH / "audit_may2010.py", csvfile, runfile, timed]}}
        self.spent_groups = defaultdict(list)
        self.events, self.ordinary = {}, []
        self.decode()

    def decode(self):
        """Run through legacy blocks once. Track the value of each output."""
        seen, ledger_rows = {}, Counter()
        previous = bytes(32)
        with (DATA / "sample.dat").open("rb") as fp, (DATA / "long.bin").open("rb") as heads:
            for h, b in enumerate(self.blocks):
                magic, length = struct.unpack("<4sI", prev.take(fp, 8))
                body = prev.take(fp, length)
                CHECK(magic.hex() == "f9beb4d9" and b["block_size"] == length, "Frame")
                f = io.BytesIO(body)
                header = prev.take(f, 80)
                digest = prev.sha256d(header)
                CHECK(prev.take(heads, 80) == header and header[4:36] == previous and
                      digest[::-1].hex() == b["hash"], f"Header #{h}")
                previous = digest
                txs = [prev.read_tx(f, body) for _ in range(prev.compact(f))]
                CHECK(len(txs) == b["tx_count"] and f.tell() == length and
                      prev.merkle([v.hash for v in txs]) == header[36:68], f"Merkle #{h}")
                cb = txs[0]
                CHECK(cb.txid == b["cb_txid"] and cb.outputs == [
                    (b["cb_value"], bytes.fromhex(b["cb_spk"]))] and
                    cb.inputs[0][2].hex() == b["cb_scriptsig"], f"Coinbase #{h}")
                seen[cb.txid] = (h, True, [b["cb_value"]])
                if len(txs) == 1:
                    CHECK(self.fees[h] == 0, "Unexplained reward")
                    continue
                deps, depth, ids, detail = {}, {}, [], []
                byte_count = 0
                for pos, tx in enumerate(txs[1:], 1):
                    txid = tx.txid
                    CHECK(txid not in seen, "Duplicate txid")
                    ids.append(txid)
                    orig, sources, value = [], [], 0
                    deps[txid] = set()
                    for txin, ix, _, _ in tx.inputs:
                        ledger_rows[(txin, ix, h, txid, self.time[h])] += 1
                        source, reward, values = seen[txin]
                        value += values[ix]
                        sources.append(source)
                        if source == h:
                            deps[txid].add(txin)
                        if reward:
                            orig.append(source)
                            self.spent_groups[txid].append(source)
                    depth[txid] = max((depth[a]+1 for a in deps[txid]), default=0)
                    amounts = [amt for amt, _ in tx.outputs]
                    fee = value - sum(amounts)
                    CHECK(fee >= 0, f"Negative fee {txid}")
                    seen[txid] = (h, False, amounts)
                    size, dust = len(tx.raw), min(amounts) < CENT
                    record = dict(height=h, index=pos, txid=txid, size=size, inputs=len(sources),
                                  outputs=len(amounts), input_sats=value, fee_sats=fee, dust=dust,
                                  same_block_parents=len(deps[txid]), depth=depth[txid],
                                  spends_previous=int(h-1 in sources),
                                  spends_120_coinbase=int(h-120 in orig), cb_inputs=len(orig),
                                  min_cb_age=h-max(orig) if orig else None,
                                  min_prior_age=h-max((s for s in sources if s < h), default=h),
                                  fee_floor_015=minfee(size, dust, byte_count, pos, True),
                                  fee_floor_027=minfee(size, dust, byte_count, pos, False))
                    byte_count += size
                    detail.append(record)
                    self.ordinary.append(record)
                CHECK(sum(r["fee_sats"] for r in detail) == self.fees[h], f"Fee reconciliation #{h}")
                prediction, passes = projected_order(ids, deps)
                wire, _ = projected_order(ids, deps, lambda s: bytes.fromhex(s)[::-1])
                straight = sorted(ids)
                # A valid topological order is unique iff each consecutive pair
                # is connected by a dependency. Otherwise that pair can swap.
                informative = any(a not in deps[b] for a, b in pairwise(ids))
                self.events[h] = dict(
                    height=h, grogan=int(h in self.main), bensig=int(h in self.ben),
                    outside=int(h in self.outside), extra=self.en[h],
                    ordinary=len(ids), size_ordinary=byte_count, fees_sats=self.fees[h],
                    max_depth=max(depth.values()), roots=sum(not v for v in deps.values()),
                    previous_block_txs=sum(r["spends_previous"] for r in detail),
                    maturity120_txs=sum(r["spends_120_coinbase"] for r in detail),
                    informative=informative, ascending_simple=ids == straight, map_match=prediction == ids,
                    wire_match=wire == ids, passes=passes,
                    violates_015=sum(r["fee_sats"] < r["fee_floor_015"] for r in detail),
                    violates_027=sum(r["fee_sats"] < r["fee_floor_027"] for r in detail))
        CHECK(ledger_rows == self.early, "Raw archive does not match SQLite early_spends")
        CHECK(len(self.ordinary) == 4881 and len(self.events) == 1318, "Ordinary transaction census")


def profile(db, heights):
    hs = set(heights)
    rows = [r for h, r in db.events.items() if h in hs]
    info = [r for r in rows if r["informative"]]
    return dict(blocks=len(hs), multiblocks=len(rows), ordinary=sum(r["ordinary"] for r in rows),
                fees_sats=sum(r["fees_sats"] for r in rows),
                fee_blocks=[r["height"] for r in rows if r["fees_sats"]],
                at_least_two_ordinary=sum(r["ordinary"] >= 2 for r in rows), informative=len(info),
                informative_numeric_match=sum(r["map_match"] for r in info),
                informative_simple_sort=sum(r["ascending_simple"] for r in info),
                informative_raw_byte_match=sum(r["wire_match"] for r in info),
                numeric_misses=[r["height"] for r in rows if not r["map_match"]],
                tx_below_015_fee=sum(r["violates_015"] for r in rows),
                tx_below_027_fee=sum(r["violates_027"] for r in rows),
                blocks_below_027_fee=[r["height"] for r in rows if r["violates_027"]],
                next_block_spenders=sum(r["previous_block_txs"] for r in rows),
                maturity120_spenders=sum(r["maturity120_txs"] for r in rows))

