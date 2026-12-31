#!/usr/bin/env python3
"""Offline early Bitcoin template and wallet compatibility audit.

Run from the Patoshi project with ../harvey-labs/.venv/bin/python -B -S.
The sole generated file is results.json alongside this source. --check compares
its bytes in memory without writing. Reads historical Git objects, never the
index or worktree. No mining, script execution, ECDSA verification, key or
randomness analysis. All byte counts are serialized bytes. Amounts are sats.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools as it
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXT = HERE.parent
DATA = ROOT / "data"
LAST = 59_571
LABEL_LAST = 55_000
CENT, SAT, BASE = 10**6, 10**8, 50 * 10**8
FIVE = {0, 2, 3, 4, 5}
PIZZA = "a1075db55d416d3ca199f55b6084e2115b9345e16c5cf302fc80e9d5fbf5d48d"
INTRO = "107d9e288df8207e83f4273a8dcd631412f89889"
PARENT = "52f4cb48590a706caf7a492e8d94b85620d5cd33"
CHANGE = "99cef996c788755af95a0a614d7154a30928d4b9"
ADDRESS = "75199de534a590329a3b636d63fade2e4544ce97"
CLOCK = "dd519206a684c772a4a06ceecc87c665ad09d8be"
SYNC = "4ea3f3da1a0c00ea74e85c31a22ea94d18bbdf06"
RUNFILE = EXT / "lane_transitions_and_december/december_external_miner_track_RUN0704.csv"
SPRING = ROOT / "review/late_368.csv"
BLOCKS = DATA / "blocks_0_70000.csv"
ANCHOR = DATA / "anchor-inputs.csv"
MAY = EXT / "may2010_coin_selection"
ASTRA = EXT / "roadmap_astra"
EXTRA_PINS = {
    MAY / "audit_may2010.py": "dd4fe63cd0600cc75c2ba989206db572a15fc16f2cfdd25bf0a7e728dd94d569",
    ASTRA / "probe_chain.py": "fb04b89fbfcb777cb9b5f4731fcb7ecaab3eb3ca140074d58df66a495c203749",
    RUNFILE: "9e3dc2023f4d25fff2bd42c9c77f1cf23a4c8230e3897d0d5999c6f7ba36b478",
    SPRING: "d00056861c97b10a93a7c7e26f5bcfa9268e25f2cca3ce3f334a8da62281bf5f",
    BLOCKS: "91fff5d036af03a85dabfb537b217fb20cf6d39cdfd70f7c959899ef905e93f4",
    ANCHOR: "d2750dacac20f67a5dacdd7b20cd6b2ae69e50a202a13a0348aeb948d4e4d261",
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


for _p in (MAY / "audit_may2010.py", ASTRA / "probe_chain.py"):
    check(digest(_p) == EXTRA_PINS[_p], f"Helper changed at {_p}")
sys.path[:0] = [str(MAY), str(ASTRA)]
import audit_may2010 as may
import probe_chain as prior


def git(*args, data=b""):
    """Read-only Git commands with neither lazy object fetching nor hooks."""
    cli = Path("/Library/Developer/CommandLineTools/usr/bin/git")
    exe = str(cli) if cli.exists() else "git"
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1",
           "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
           "TMPDIR": str(HERE)}
    command = [exe, "--no-optional-locks", "-c", "core.preloadindex=false",
               "-c", "pack.threads=1", "-C", str(ROOT.parent / "btc/bitcoin"), *args]
    return subprocess.check_output(command, input=data, env=env)


def read_blobs(specs):
    buf = io.BytesIO(git("cat-file", "--batch", data="".join(s+"\n" for s in specs).encode()))
    result = {}
    for spec in specs:
        oid, kind, length = buf.readline().decode().strip().split()
        check(kind == "blob", f"Missing {spec}")
        raw = may.take(buf, int(length))
        check(buf.read(1) == b"\n", "Git cat-file boundary")
        result[spec] = (oid, raw.decode("latin1").replace("\r", ""))
    check(not buf.read(1), "Excess blob data")
    return result


def body(text, fragment):
    i = text.index(fragment)
    return text[i:text.index("\n}", i) + 2]


def source_history():
    """Visit every commit, including intermediates with no release tag."""
    first, last = prior.SOURCES["v0.1.5"], prior.SOURCES["v0.3.0"]
    tags = dict(prior.SOURCES, **{
        "v0.2rc2": prior.SOURCES["v0.2.0"],
        "v0.3rc1": "6344edc36f885ba1c2003ebe2c43feeafc0b13d2",
        "v0.3rc2": "06c47163962ce418569d9386770001c7a79c026e",
        "v0.3rc4": "f077bc0f48bf0853cbe5d01b0e10df93c04917ab",
    })
    refs = git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags").decode()
    got = {name: oid for name, oid in (r.split() for r in refs.splitlines())
           if re.fullmatch(r"v0\.(?:[12](?:\.\d+(?:test\d+)?|rc\d+)|3(?:\.0|rc\d+))", name)}
    check(got == tags, f"Unexpected historical tags {got.keys() ^ tags.keys()}")
    hist = git("log", "--reverse", "--format=%H %P %ct", first+"^.."+last).decode()
    chain = [line.split() for line in hist.splitlines()]
    check(len(chain) == 83 and chain[0][0] == first and chain[-1][0] == last and
          all(a[0] == b[1] for a, b in it.pairwise(chain)) and
          all(len(x) == 3 for x in chain), "Source history is not the pinned linear range")
    check(set(tags.values()) <= {c for c, _, _ in chain}, "Tag outside history")
    files = ("main.h", "main.cpp", "key.h", "script.h", "script.cpp", "uint256.h")
    specs = [c+":"+name for c, _, _ in chain for name in files]
    docs = {"v0.1.5": "readme.txt", **{k: "build-msw.txt" for k in ("v0.2.0", "v0.2.7", "v0.3.0")}}
    blobs = read_blobs(specs + [tags[k]+":"+doc for k, doc in docs.items()])
    rows, tag_data, deltas = [], {}, []
    old_state = {}
    for c, parent, epoch in chain:
        h, cpp, key, script, sign, ui = (blobs[c+":"+f][1] for f in files)
        miner = body(cpp, " BitcoinMiner()\n{")
        select = body(cpp, "bool SelectCoins(").replace("_I64_MAX", "INT64_MAX")
        create = body(cpp, "bool CreateTransaction(")
        fee = h[h.index("int64 GetMinFee("):]
        fee = fee[:fee.index("\n    }")]
        old = "fDiscount && nBytes < 10000" in fee
        check(old == ("tx.GetMinFee(pblock->vtx.size() < 100)" in miner) and
              old == ("wtxNew.GetMinFee(true)" in create), "Old policy mismatch "+c)
        check((not old) == ("nBytes < 60000 && nBlockSize < 80000" in fee and
                            "nBytes < 3000 && nBlockSize < 200000" in fee and
                            "nBlockSize=1" in fee and "tx.GetMinFee(nBlockSize)" in miner and
                            "wtxNew.GetMinFee()" in create), "New policy mismatch "+c)
        check(all(x in fee for x in ("(1 + (int64)nBytes / 1000) * CENT",
              "txout.nValue < CENT", "nMinFee < CENT", "return nMinFee;")), "Fee base "+c)
        check("nTxFee < nMinFee" in cpp and "nFees, false, true, nMinFee" in miner and
              "CreateNewBlock(" not in cpp and "nBlockSize = 0;" in miner and
              "nBlockSize += ::GetSerializeSize(tx, SER_NETWORK)" in miner and
              miner.index("vtx.push_back(txNew)") < miner.index("tx.GetMinFee(") <
              miner.index("vtx.push_back(tx)") < miner.index("nBlockSize +="), "Fee call "+c)
        check(all(x in miner for x in (
            "Sleep(50)", "Sleep(500)", "GetBlockValue(nFees)", "while (vNodes.empty())",
            "mapTransactions.begin()", "while (fFoundSomething", "pindexPrev != pindexBest",
            "pblock->nNonce         = 1", "++tmp.block.nNonce", "tmp.block.nNonce == 0",
            "GetMedianTimePast()+1", "nBits << ++bnExtraNonce", "key.GetPubKey() << OP_CHECKSIG",
            "nTransactionsUpdated != nTransactionsUpdatedLast && GetTime() - nStart > 60"
        )), "Miner conditions "+c)
        check("base_uint::WIDTH-1; i >= 0; i--" in ui and "a.pn[i] < b.pn[i]" in ui,
              "Numeric uint256 order "+c)
        check("COINBASE_MATURITY = 100" in h and "GetBlocksToMaturity() > 0" in h and
              "(COINBASE_MATURITY+20) - GetDepthInMainChain()" in cpp and
              "pindexBest->nHeight - pindex->nHeight + 1" in cpp, "Wallet maturity "+c)
        check("nSequenceIn=UINT_MAX" in h and "nLockTime = 0" in h and
              "memcpy(&vchSig[0], pchSig, nSize)" in key and
              "ECDSA_sign(" in key and "nHashType=SIGHASH_ALL" in script and
              "vchSig.push_back((unsigned char)nHashType)" in sign, "Signing API "+c)
        check(may.digest(select.encode()) == may.SELECTOR_SHA, "Normalized SelectCoins "+c)
        fresh = "keyRet.MakeNewKey()" in create
        check(fresh == ("fChangeFirst = GetRand(2)" in create) and
              fresh != ("ExtractPubKey(" in create), "Change-key policy "+c)
        check(old == ("nValue += nFee" in create), "Fee retry target "+c)
        gate = ("off" if "!tx.IsFinal(nTime)" not in cpp else
                "tip>31000" if "nBestHeight > 31000" in cpp else
                "tip>36000" if "nBestHeight > 36000" in cpp else "always")
        state = dict(fee="count" if old else "bytes", fresh_change=fresh, block_finality=gate,
                     change_matches_address="scriptChange.SetBitcoinAddress" in create,
                     locktime_by_time="nLockTime < 500000000" in h,
                     poll=262144 if "0x3ffff" in miner else 65536,
                     sync_wait="GetTime() - nStart < 20" in miner)
        check("0xffff" in miner or state["poll"] == 262144, "Nonce polling "+c)
        def line(text, seek):
            return text.count("\n", 0, text.index(seek)) + 1
        lines = {"main.h": {"min_fee": line(h,"int64 GetMinFee(")},
                 "main.cpp": {"miner": line(cpp, " BitcoinMiner()\n{"),
                              "minimum": line(cpp, "nTxFee < nMinFee"),
                              "used": line(cpp, "nBlockSize = 0;"),
                              "fee_call": line(cpp, "tx.GetMinFee("),
                              "increment": line(cpp, "nBlockSize +="),
                              "create_transaction": line(cpp, "bool CreateTransaction("),
                              "select_coins": line(cpp, "bool SelectCoins(")},
                 "key.h": {"sign": line(key, "ECDSA_sign(")}}
        this_tags = [t for t in sorted(tags) if tags[t] == c]
        record = dict(commit=c, parent=parent, utc=may.utc(int(epoch)), tags=this_tags,
                      state=state, lines=lines, blobs={n:blobs[c+":"+n][0] for n in files[:2]})
        diff = {k:v for k, v in state.items() if v != old_state.get(k)}
        if diff:
            deltas.append(dict(commit=c, utc=record["utc"], changed=diff))
        if diff or this_tags or c == PARENT:
            rows.append(record)
        for tag in this_tags:
            tag_data[tag] = dict(commit=c, utc=record["utc"], **state)
        old_state = state
    for item, anchor in [("fee", INTRO), ("fresh_change", CHANGE),
                         ("change_matches_address", ADDRESS), ("locktime_by_time", CLOCK),
                         ("sync_wait", SYNC), ("poll", CHANGE)]:
        check([d["commit"] for d in deltas[1:] if item in d["changed"]] == [anchor], item)
    check([d["commit"] for d in deltas[1:] if "block_finality" in d["changed"]] ==
          [CLOCK, "b075bbf9862df41cdf5265026ba787b7d0fecb07", tags["v0.2.6"]], "Finality gate")
    check(next(r for r in rows if r["commit"] == INTRO)["parent"] == PARENT, "Parent")
    check("trunk@42 " in git("show","-s","--format=%B", INTRO).decode(), "SVN revision")
    builds = {}
    for tag, name in docs.items():
        txt = blobs[tags[tag]+":"+name][1]
        version = re.search(r"0\.9\.8[a-z]", txt).group()
        builds[tag] = dict(file=name, line=line(txt, version), recommended_OpenSSL=version)
    return dict(commits=len(chain), start=first, end=last, fee_commit=INTRO,
                parent=PARENT, svn_revision=42, same_selector_sha256=may.SELECTOR_SHA,
                first_tagged=[r["tags"] for r in rows if r["state"]["fee"] == "bytes"
                              and r["tags"]][0], changes=deltas, tags=tag_data,
                stock_builds=builds, source_index=rows)


def kind(spk):
    if len(spk) == 67 and spk[:2] == b"\x41\x04" and spk[-1] == 0xac:
        return "K"  # uncompressed P2PK
    if len(spk) == 25 and spk[:3] == b"\x76\xa9\x14" and spk[-2:] == b"\x88\xac":
        return "H"  # P2PKH
    return "?"


def pushes(s):
    """Parse push-only script, preserving the minimal-push diagnostic."""
    f = io.BytesIO(s)
    items = []
    minimal = True
    while f.tell() < len(s):
        opcode = f.read(1)[0]
        if opcode <= 75:
            n = opcode
        elif opcode in (76, 77, 78):
            width = {76: 1, 77: 2, 78: 4}[opcode]
            n = int.from_bytes(may.take(f, width), "little")
            minimal &= n >= {1: 76, 2: 256, 4: 65536}[width]
        else:
            raise ValueError(f"Requires script evaluation, opcode {opcode}")
        items.append(may.take(f, n))
    return items, minimal


def encoding(sig):
    """Strict DER byte syntax including an external hash-type byte (BIP66).

    Return field widths, never scalar values. This is wire interoperability,
    not ECDSA verification or a statistical test of signature generation.
    """
    if not 9 <= len(sig) <= 73 or sig[0] != 48 or sig[1] != len(sig) - 3:
        return None
    i = 2
    widths = []
    for _ in range(2):
        if i + 2 > len(sig) - 1 or sig[i] != 2:
            return None
        n = sig[i+1]
        i += 2
        if not n or i + n > len(sig) - 1 or sig[i] & 0x80:
            return None
        if n > 1 and sig[i] == 0 and not sig[i+1] & 0x80:
            return None
        widths.append(n)
        i += n
    return tuple(widths) if i == len(sig)-1 else None


def floor(size, dust, before, pos, old):
    """pos starts at one. nBlockSize excludes framing and the coinbase."""
    fee = (1 + size // 1000) * CENT
    if old:
        if pos <= 99 and size <= 9999:
            fee = 0
    elif (before <= 79999 and size <= 59999) or (before <= 199999 and size <= 2999):
        fee = 0
    if fee < CENT and dust:
        return CENT
    return fee


def cscript_number(value):
    """Positive integer push in the two historical coinbase fields."""
    raw = value.to_bytes((value.bit_length()+7)//8, "little")
    if raw and raw[-1] >= 128:
        raw += b"\0"
    return bytes([len(raw)]) + raw


@dataclass(slots=True)
class Payment:
    txid: str
    h: int
    pos: int
    tx: may.Tx
    inputs: list  # resolved (height, is_cb, amount, script)
    fees: int
    before: int
    old: int
    new: int
    legacy_wallet: int
    modern_wallet: int
    shape: str
    dust: bool
    prior_key: bool  # output 1 repeats the key from input 0
    known_change: bool  # any K output repeats any input key
    fresh_k: bool  # at least one K different from all input keys
    sigs: list  # (strict DER integer widths, length excluding flag, flag, minimal)
    lock: int
    version: int
    depth: int

    @property
    def size(self):
        return len(self.tx.raw)

    @property
    def cb_heights(self):
        return [i[0] for i in self.inputs if i[1]]

    def brief(self):
        return dict(height=self.h, pos=self.pos, txid=self.txid, inputs=len(self.inputs),
                    shape=self.shape, size=self.size, before=self.before,
                    fee_sats=self.fees, count_floor=self.old, byte_floor=self.new,
                    dust=self.dust, depth=self.depth)


def verify_legacy_bytes(tx):
    """Re-encode the transaction using stock v1/zero locktime/final inputs.

    Compare bytes, independently of parsed locktime or sequence counters.
    In particular, using the length of a whole block here would be wrong.
    """
    def compact(n):
        check(n < 65536, "CompactSize exceeds sample bound")
        return bytes([n]) if n < 253 else b"\xfd"+struct.pack("<H",n)
    def field(data):
        return compact(len(data))+data
    raw = bytearray(b"\1\0\0\0"+compact(len(tx.inputs)))
    for prev, ix, unlocking, _ in tx.inputs:
        raw.extend(bytes.fromhex(prev)[::-1]+struct.pack("<I",ix)+field(unlocking)+b"\xff"*4)
    raw.extend(compact(len(tx.outputs)))
    for amount, spk in tx.outputs:
        raw.extend(struct.pack("<q",amount)+field(spk))
    raw.extend(bytes(4))
    check(raw == tx.raw, f"Serialized v1 defaults disagree for {tx.txid}")


def analyze_tx(h, pos, tx, ins, before=0, depth=0):
    verify_legacy_bytes(tx)
    check(len(tx.inputs) == len(ins) and ins and tx.outputs, f"Transaction structure {h}:{pos}")
    amount = sum(a for _, _, a, _ in ins)
    fee = amount - sum(a for a, _ in tx.outputs)
    check(fee >= 0, f"Negative fee {h}:{pos}")
    shape = "".join(kind(s) for _, s in tx.outputs)
    sigs, input_keys = [], []
    for (_, _, script, seq), (_, _, _, spk) in zip(tx.inputs, ins):
        items, minimal = pushes(script)
        typ = kind(spk)
        if typ == "K" and len(items) == 1:
            pk = spk[1:-1]
        elif typ == "H" and len(items) == 2:
            pk = items[1]
            # Public script linkage only, no signature validation.
            check(hashlib.new("ripemd160", hashlib.sha256(pk).digest()).digest()==spk[3:23],
                  f"Pubkey does not match the previous output {h}:{pos}")
        else:
            raise ValueError(f"Unknown unlocking form {h}:{pos} ({typ}, {len(items)})")
        check(len(pk) == 65 and pk[0] == 4, f"Key wrapper {h}:{pos}")
        input_keys.append(pk)
        sig = items[0]
        check(len(sig) >= 1, "Empty signature push")
        sigs.append((encoding(sig), len(sig)-1, sig[-1], minimal))
    keys = set(input_keys)
    pk_out = [s[1:-1] for _, s in tx.outputs if kind(s) == "K"]
    prior_key = (len(shape) == 2 and shape[1] == "K" and
                 tx.outputs[1][1][1:-1] == input_keys[0])
    dust = any(a < CENT for a, _ in tx.outputs)
    size = len(tx.raw)
    old, new = [floor(size, dust, before, pos, legacy) for legacy in (True, False)]
    for legacy, v in ((True, old), (False, new)):
        check(v == prior.minfee(size, dust, before, pos, legacy), "Fee baseline mismatch")
    return Payment(tx.txid, h, pos, tx, ins, fee, before, old, new,
                   floor(size, dust, 0, 1, True), floor(size, dust, 1, 1, False),
                   shape, dust, prior_key, bool(keys.intersection(pk_out)),
                   bool(set(pk_out) - keys), sigs, int.from_bytes(tx.raw[-4:], "little"),
                   int.from_bytes(tx.raw[:4], "little", signed=True), depth)


def replay(payments, dependencies, old):
    """Conditional reassembly with a shrinking candidate set.

    Iterate the observed set only. A failed fee test or dependency is retried
    in pass order. This is distinct from testing each observed position.
    """
    wait = sorted(payments, key=lambda p: int(p.txid, 16))
    made, order, used = set(), [], 0
    while wait:
        left = []
        for tx in wait:
            if (dependencies[tx.txid] <= made and
                tx.fees >= floor(tx.size, tx.dust, used, len(order)+1, old)):
                made.add(tx.txid)
                order.append(tx.txid)
                used += tx.size
            else:
                left.append(tx)
        if len(left) == len(wait):
            break
        wait = left
    return order


def classify(db, h):
    return ("grogan" if h in db.main else "outside" if db.lanes[h] not in FIVE
            else "in_lane_other" if h <= LABEL_LAST else "in_lane_uncovered")


def block_event(db, h, payments, deps):
    ids = [t.txid for t in payments]
    predicted, passes = prior.projected_order(ids, deps)
    wire, _ = prior.projected_order(ids, deps, may.reversed_key)
    old, new = (replay(payments, deps, opt) for opt in (True, False))
    old_bad = [t for t in payments if t.fees < t.old]
    new_bad = [t for t in payments if t.fees < t.new]
    informative = any(a not in deps[b] for a, b in it.pairwise(ids))
    # Complement the scan simulation with the local admission test.
    if predicted == ids:
        check((not old_bad) == (old == ids) and (not new_bad) == (new == ids),
              f"Static and dynamic fee tests differ at {h}")
    return dict(height=h, utc=may.utc(db.times[h]), miner=classify(db, h), lane=db.lanes[h],
                ordinary=len(ids), ordinary_bytes=sum(t.size for t in payments),
                max_tx=max(t.size for t in payments), fee_sats=sum(t.fees for t in payments),
                count_fail=len(old_bad), byte_fail=len(new_bad),
                count_size_fail=sum(t.size >= 10000 for t in old_bad),
                count_position_fail=sum(t.pos >= 100 for t in old_bad),
                needs_200k_branch=sum(t.before >= 80000 and t.fees < (1+t.size//1000)*CENT and
                                      t.fees >= t.new for t in payments),
                count_replay_kept=len(old), bytes_replay_kept=len(new),
                count_replay_exact=old == ids, bytes_replay_exact=new == ids,
                roots=sum(not v for v in deps.values()), depth=max(t.depth for t in payments),
                numeric_passes=passes, informative=informative, numeric_order=predicted == ids,
                single_order=ids == sorted(ids), wire_order=ids == wire,
                n_fee_paying=sum(t.fees > 0 for t in payments),
                n_wallet_count_fail=sum(t.fees < t.legacy_wallet for t in payments),
                n_wallet_bytes_fail=sum(t.fees < t.modern_wallet for t in payments))


class Chain:
    def __init__(self):
        for path, sha in EXTRA_PINS.items():
            check(digest(path) == sha, f"Input changed at {path}")
        (self.blocks, self.early, self.master, self.main, self.ben, self.audit,
         self.ev, self.gpoet) = may.load_ledger()
        self.run = set(may.indexed_csv(RUNFILE))
        self.spring = may.indexed_csv(SPRING)
        check(len(self.run) == 91 and len(self.spring) == 368, "Track labels")
        self.times, self.lanes, self.extra = [], [], []
        self.payments, self.by_h, self.events = {}, defaultdict(list), {}
        self.cb, self.cb_hash = {}, {}
        self.tail_headers = {}
        self.decode()

    def decode(self):
        rows, used, seen = Counter(), set(), {}
        last, cb_scripts, versions = bytes(32), set(), Counter()
        raw_file = DATA / "sample.dat"
        with raw_file.open("rb") as fp, (DATA / "long.bin").open("rb") as headers, BLOCKS.open() as csv_file:
            csv_iter = csv.DictReader(csv_file)
            for h in range(LAST+1):
                row = next(csv_iter)
                magic, length = struct.unpack("<4sI", may.take(fp, 8))
                check(int(row["height"]) == h and magic.hex() == "f9beb4d9"
                      and int(row["size"]) == length, f"Frame {h}")
                block = may.take(fp, length)
                f = io.BytesIO(block)
                header = may.take(f, 80)
                ver, prev, root, now, bits, nonce = struct.unpack("<i32s32sIII", header)
                bh = may.sha256d(header)
                check(header == may.take(headers, 80) and bh[::-1].hex() == row["hash"]
                      and prev == last and ver == int(row["version"]) and now == int(row["time"])
                      and bits == int(row["bits"],16) and nonce == int(row["nonce"]), f"Header {h}")
                versions[ver] += 1
                last = bh
                lane = int.from_bytes(header[76:], "big") // 163_840_000
                self.times.append(now)
                self.extra.append(int(row["extranonce"]))
                self.lanes.append(lane)
                if h in self.main:
                    check(lane in FIVE and self.master[h]["stripe"] == "S"+str(lane), "Label lane")
                if h in self.spring:
                    check(self.spring[h]["block_hash"] == row["hash"], "Spring hash")
                txs = [may.read_tx(f, block) for _ in range(may.compact(f))]
                check(len(txs) == int(row["ntx"]) and f.tell() == length and
                      may.merkle([t.hash for t in txs]) == root, f"Transaction commitment {h}")
                cb = txs[0]
                verify_legacy_bytes(cb)
                check(len(cb.inputs) == 1 and cb.inputs[0][:2] == ("0"*64, 0xffffffff)
                      and cb.inputs[0][2].hex() == row["cb_scriptsig"]
                      and cb.outputs == [(int(Decimal(row["cb_value"])*SAT), bytes.fromhex(row["cb_spk"]))]
                      and kind(cb.outputs[0][1]) == "K", f"Coinbase {h}")
                if h:
                    check(cb.inputs[0][2] == cscript_number(bits)+cscript_number(self.extra[h]),
                          f"Coinbase bignum {h}")
                cb_scripts.add(cb.outputs[0][1])
                if h <= LABEL_LAST:
                    b = self.blocks[h]
                    check(b["hash"] == row["hash"] and b["cb_txid"] == cb.txid
                          and b["tx_count"] == len(txs) and b["extranonce"] == self.extra[h],
                          f"SQLite block {h}")
                if h in self.gpoet:
                    check(self.gpoet[h]["coinbase_txid"] == cb.txid, f"GPoet {h}")
                check(cb.txid not in seen, "Duplicate coinbase txid")
                self.cb[h] = (h, True, *cb.outputs[0])
                self.cb_hash[h] = cb.txid
                seen[cb.txid] = (h, True, cb.outputs)
                prior_total, fees, deps = 0, 0, {}
                for pos, tx in enumerate(txs[1:], 1):
                    tid = tx.txid
                    check(tid not in seen, "Duplicate ordinary txid")
                    ins = []
                    dep = set()
                    for id0, ix, _, _ in tx.inputs:
                        source, coin, outs = seen[id0]
                        check((id0, ix) not in used and ix < len(outs), f"Spent/missing prevout {tid}")
                        check(not coin or h-source >= 100, f"Immature funding input {tid}")
                        used.add((id0, ix))
                        ins.append((source, coin, *outs[ix]))
                        if source == h:
                            dep.add(id0)
                        if h <= LABEL_LAST:
                            rows[(id0, ix, h, tid, now)] += 1
                    depth = max((self.payments[tid0].depth+1 for tid0 in dep), default=0)
                    p = analyze_tx(h, pos, tx, ins, prior_total, depth)
                    seen[tid] = (h, False, tx.outputs)
                    self.payments[tid] = p
                    self.by_h[h].append(p)
                    deps[tid] = dep
                    fees += p.fees
                    prior_total += p.size
                check(cb.outputs[0][0] == BASE+fees, f"Subsidy and fees {h}")
                if len(txs) > 1:
                    self.events[h] = block_event(self, h, self.by_h[h], deps)
            tail = fp.read()
            check(len(tail) == 44 and tail[:4].hex() == "f9beb4d9" and
                  tail[8:] == may.take(headers, 36), "Partial frame #59572")
            for h, row in enumerate(csv_iter, LAST+1):
                check(int(row["height"]) == h, "CSV height")
                if h in (69714, 69719):
                    headers.seek(80*h)
                    hdr = may.take(headers, 80)
                    check(may.sha256d(hdr)[::-1].hex() == row["hash"], "Supplement header")
                    self.tail_headers[h] = dict(block_hash=row["hash"], block_height=h,
                                                block_time=int(row["time"]), confirmed=True)
            check(h == 70000, "CSV end")
        check(rows == self.early, "Raw input links disagree with SQLite")
        self.integrity = dict(first=0, last=LAST, frames=LAST+1, total_txids=len(seen),
                              legacy_reencodings=len(seen), archive_bytes=raw_file.stat().st_size,
                              ordinary_after_55000=len(self.payments)-len({r[3] for r in rows}),
                              inputs_after_55000=len(used)-rows.total(),
                              trailing_bytes=len(tail), next_frame_bytes=int.from_bytes(tail[4:8], "little"),
                              block_versions=dict(versions), distinct_cb_scripts=len(cb_scripts),
                              bignum_checked=LAST, nonempty_blocks=len(self.events),
                              ordinary=len(self.payments), resolved_inputs=len(used),
                              sqlite_input_matches=rows.total(), reward_mismatches=0)
        check(len(self.payments) == 6226 and len(self.events) == 2114, "Transaction census")


def overview(events):
    info = [r for r in events if r["informative"]]
    old, new = ([r["height"] for r in events if r[k]] for k in ("count_fail", "byte_fail"))
    return dict(nonempty=len(events), ordinary=sum(r["ordinary"] for r in events),
                more_than_one_ordinary=sum(r["ordinary"] > 1 for r in events),
                informative=len(info), informative_numeric=sum(r["numeric_order"] for r in info),
                informative_simple=sum(r["single_order"] for r in info),
                informative_wire=sum(r["wire_order"] for r in info),
                multi_pass=sum(r["numeric_passes"] > 1 for r in events),
                first_count_failure=old[0] if old else None, count_fail_heights=old, byte_fail_heights=new,
                fail_count_tx=sum(r["count_fail"] for r in events),
                fail_position=sum(r["count_position_fail"] for r in events),
                fail_size=sum(r["count_size_fail"] for r in events),
                fail_new_tx=sum(r["byte_fail"] for r in events),
                fail_wallet_count=sum(r["n_wallet_count_fail"] for r in events),
                fail_wallet_new=sum(r["n_wallet_bytes_fail"] for r in events),
                needs_second_branch=sum(r["needs_200k_branch"] for r in events),
                dynamic_count_drops=sum(r["ordinary"]-r["count_replay_kept"] for r in events),
                dynamic_new_drops=sum(r["ordinary"]-r["bytes_replay_kept"] for r in events),
                dynamic_new_exact=sum(r["bytes_replay_exact"] for r in events),
                paid_tx=sum(r["n_fee_paying"] for r in events),
                fee_sats=sum(r["fee_sats"] for r in events))


def date_cuts(db, source):
    from datetime import datetime
    labels = {v["commit"]: v["utc"] for v in source["changes"]}
    labels.update({k:v["utc"] for k, v in source["tags"].items()})
    labels["bitcoin_list_announcement"] = "2009-12-17 06:52:09Z"
    mtp = [sorted(db.times[max(0,i-10):i+1])[min(i+1,11)//2] for i in range(LAST+1)]
    def first_ge(arr, v):
        return next((i for i, t in enumerate(arr) if t >= v), None)
    cuts = {}
    for name, stamp in labels.items():
        epoch = int(datetime.fromisoformat(stamp).timestamp())
        cuts[name] = dict(utc=stamp, first_header_ge=first_ge(db.times, epoch),
                          first_median11_ge=first_ge(mtp, epoch),
                          seconds_to_header_29664=db.times[29664]-epoch)
    return cuts


def neighbor(db, h):
    if h not in db.main:
        return None
    track = db.master[h]["run_id"]
    hs = sorted(j for j in db.main if db.master[j]["run_id"] == track)
    i = hs.index(h)
    def step(a, b):
        de = db.extra[b] - db.extra[a]
        dt = db.times[b] - db.times[a]
        return dict(left=a, right=b, de=de, dt_seconds=dt, residual_tenths=10*dt-111*de)
    return dict(grogan_run=int(track),
                previous=step(hs[i-1],h) if i else None,
                following=step(h,hs[i+1]) if i+1 < len(hs) else None)


def witness(db, ev):
    h = ev["height"]
    p = db.by_h[h]
    bad = [x for x in p if x.fees < x.old or x.fees < x.new]
    critical = {x.pos for x in p if x.size >= 10000 or x.pos in (1, 99, 100, len(p))}
    critical |= {next((x.pos for x in p if x.before >= value), 0) for value in (80000, 200000)}
    if bad:
        critical.update((bad[0].pos, bad[-1].pos))
    return dict(**ev, block_hash=may.sha256d(header_at(h))[::-1].hex(),
                median_time_11=may.utc(sorted(db.times[h-10:h+1])[5]),
                grogan_label=db.master.get(h, {}).get("label"), ben=h in db.ben,
                gpoet=db.gpoet.get(h, {}).get("tier"), late_368=h in db.spring,
                extra_nonce=db.extra[h], neighbors=neighbor(db,h),
                examples=[x.brief() for x in p if x.pos in critical],
                old_shortfall_sats=sum(max(0,x.old-x.fees) for x in p),
                old_fail_positions=spans([x.pos for x in p if x.fees < x.old]),
                new_fail_positions=spans([x.pos for x in p if x.fees < x.new]))


def header_at(h):
    with (DATA / "long.bin").open("rb") as f:
        f.seek(80*h)
        return may.take(f, 80)


def spans(xs):
    return [[q[0], q[-1]] for _, g in it.groupby(enumerate(xs), lambda t:t[1]-t[0])
            for q in [[v for _,v in g]]]


def pressure(db, ps):
    """Which other fee models can be excluded by actual inclusions alone?"""
    def declines(p, free):
        return not free and p.fees < (1+p.size//1000)*CENT
    def byte_rule(used, size):
        return (used < 80000 and size < 60000) or (used < 200000 and size < 3000)
    # Size of the *actual* coinbase only, from recorded size minus all other fields.
    cb_bytes, prefix = {}, {}
    with BLOCKS.open() as f:
        for r in csv.DictReader(f):
            h = int(r["height"])
            if h in db.events:
                e = db.events[h]
                prefix[h] = int(r["size"]) - e["ordinary_bytes"]
                cb_bytes[h] = prefix[h] - 80 - (1 if int(r["ntx"]) < 253 else 3)
    check(not any(p.dust for p in ps), "Pressure alternatives assume no sub-cent outputs")
    alternatives = {
        "count_legacy": lambda p: p.pos < 100 and p.size < 10000,
        "count_off_by_one": lambda p: p.pos <= 100 and p.size < 10000,
        "bytes_stock": lambda p: byte_rule(p.before, p.size),
        "bytes_with_coinbase": lambda p: byte_rule(p.before+cb_bytes[p.h], p.size),
        "bytes_with_full_prefix": lambda p: byte_rule(p.before+prefix[p.h], p.size),
        "bytes_after_append": lambda p: byte_rule(p.before+p.size, p.size),
        "only_80k_branch": lambda p: p.before < 80000 and p.size < 60000,
        "flat_tx_under_60k": lambda p: p.size < 60000,
        "strict_45k_46k_plus_1k_200k":
            lambda p: (p.size < 45000 and p.before < 46000) or (p.size < 1000 and p.before < 200000),
    }
    result = {}
    for name, qualifies in alternatives.items():
        bad = [p for p in ps if declines(p, qualifies(p))]
        result[name] = dict(tx=len(bad), heights=sorted({p.h for p in bad}),
                            first=bad[0].brief() if bad else None)
    waived = [p for p in ps if p.fees < (1+p.size//1000)*CENT]
    extremes = {}
    for key, candidates in {
        "all": waived, "at_least_3000_bytes": [t for t in waived if t.size >= 3000],
        "before_at_least_80000": [t for t in waived if t.before >= 80000],
        "grogan": [t for t in waived if t.h in db.main],
    }.items():
        extremes[key] = dict(n=len(candidates), max_before=max(candidates,key=lambda t:t.before).brief(),
                             max_size=max(candidates,key=lambda t:t.size).brief())
    return dict(alternatives=result, below_base=extremes,
                n_subcent_outputs=sum(a < CENT for p in ps for a,_ in p.tx.outputs),
                high_use_large_txs=sum(p.before >= 80000 and p.size >= 3000 for p in ps),
                prefix_at_51741=prefix[51741], coinbase_at_51741=cb_bytes[51741],
                final_at_51741=db.by_h[51741][-1].brief(),
                example_minimal_extrema="fixed tiers and other thresholds, exclusive limits must exceed the maxima")


def timeline(db, source):
    events, ps = list(db.events.values()), list(db.payments.values())
    all_h = set(range(1, LAST+1))
    groups = {
        "all": all_h, "grogan": db.main,
        "grogan_high": {h for h in db.main if db.master[h]["label"]=="PATOSHI_HIGH"},
        "bensig": db.ben, "gpoet_A": {h for h in all_h if db.gpoet.get(h,{}).get("tier")=="A"},
        "late_368": set(db.spring), "RUN_0704": db.run,
        "outside": {h for h in all_h if db.lanes[h] not in FIVE},
        "in_lane_other": {h for h in all_h if classify(db,h) == "in_lane_other"},
        "in_lane_uncovered": {h for h in all_h if classify(db,h) == "in_lane_uncovered"},
    }
    groups["outside_through_55000"] = {h for h in groups["outside"] if h <= LABEL_LAST}
    groups["outside_after_55000"] = groups["outside"] - groups["outside_through_55000"]
    groups["grogan_inter_bensig_gpoet_A"] = db.main & db.ben & groups["gpoet_A"]
    groups["union_grogan_bensig_gpoet_A"] = db.main | db.ben | groups["gpoet_A"]
    check(sum(len(groups[k]) for k in ("grogan","outside","in_lane_other","in_lane_uncovered")) == LAST,
          "Block partition")
    profiles = {name: dict(blocks=len(heights), **overview([db.events[h] for h in
                sorted(heights) if h in db.events])) for name,heights in groups.items()}
    cuts = date_cuts(db, source)
    bands = [1,cuts[INTRO]["first_header_ge"],cuts["v0.2.0"]["first_header_ge"],29664,
             cuts["v0.2.4"]["first_header_ge"],44410,51728,51743,55001,LAST+1]
    periods = []
    for a,b in it.pairwise(bands):
        intervals = {}
        for label in ("all", "grogan", "outside"):
            hs = [h for h in range(a,b) if h in groups[label]]
            sub = [db.events[h] for h in hs if h in db.events]
            intervals[label] = dict(blocks=len(hs), nonempty=len(sub), tx=sum(x["ordinary"] for x in sub),
                                    paid=sum(x["n_fee_paying"] for x in sub),
                                    count_excluded=sum(bool(x["count_fail"]) for x in sub),
                                    byte_excluded=sum(bool(x["byte_fail"]) for x in sub))
        periods.append(dict(start=a,end=b-1,groups=intervals))
    informative = [e for e in events if e["count_fail"] or e["byte_fail"]]
    paid_or_large = [p for p in ps if p.fees or p.size >= 10000]
    nonreplay = []
    for e in informative:
        h = e["height"]
        pay = db.by_h[h]
        txids = {p.txid for p in pay}
        deps = {p.txid: {j for j,*_ in p.tx.inputs if j in txids} for p in pay}
        kept = set(replay(pay, deps, True))
        for p in pay:
            if (p.txid in kept) == (p.fees < p.old):
                nonreplay.append(dict(**p.brief(), included=p.txid in kept,
                                      parents=sorted(deps[p.txid])))
    return dict(profile=profiles, source_calendar=cuts, periods=periods,
                old_fixed_shortfall_sats=sum(max(0,p.old-p.fees) for p in ps),
                old_or_new_incompatible=[witness(db,e) for e in informative],
                fee_or_large=[p.brief() for p in paid_or_large], thresholds=pressure(db,ps),
                fixed_vs_rescan_discrepancies=nonreplay,
                all_multi_columns=list(events[0]), all_multi_rows=[list(e.values()) for e in events])


def later_low_s_compatible(sig, widths):
    """One later relay-policy check, only for already strict encodings.

    Inclusive public LOW_S cutoff, per the encoding rule documented in BIP146
    (withdrawn). This was not an early consensus rule. No uniformity tests.
    """
    if widths is None:
        return False
    cap = bytes.fromhex("7fffffffffffffffffffffffffffffff5d576e7357a4501ddfe92f46681b20a0")
    content = sig[-1-widths[1]:-1]
    return content != b"\x00" and len(content) <= 32 and content.rjust(32,b"\0") <= cap


def counts(values):
    return {str(k):n for k,n in sorted(Counter(values).items())}


def signature_profile(ps, accept=None):
    """One ordinary input equals one recognized signature push in this archive."""
    chosen = []
    for t in ps:
        for i, (meta, source, txin) in enumerate(zip(t.sigs,t.inputs,t.tx.inputs,strict=True)):
            if accept is not None and not accept(t,i):
                continue
            widths, n, flag, minimal = meta
            first_push = pushes(txin[2])[0][0]
            check(n+1 == len(first_push), "Sighash suffix")
            if widths is not None:
                check(sum(widths) + 6 == n, "DER total size")
            chosen.append((widths, n, flag, minimal, txin[3], kind(source[3]),
                           later_low_s_compatible(first_push,widths)))
    good = [s[0] for s in chosen if s[0] is not None]
    compatible = sum(s[6] for s in chosen)
    return dict(transactions=len(ps), inputs=len(chosen), strict_der=len(good),
                minimal_push=sum(s[3] for s in chosen), hash_type=counts(s[2] for s in chosen),
                der_bytes=counts(s[1] for s in chosen), der_r_bytes=counts(a for a,b in good),
                der_s_bytes=counts(b for a,b in good), late_low_s_pass=compatible,
                late_low_s_fail=len(chosen)-compatible, sequences=counts(s[4] for s in chosen),
                locktimes=counts(t.lock for t in ps), tx_versions=counts(t.version for t in ps),
                prevout_script=counts(s[5] for s in chosen),
                output_shapes=counts(p.shape for p in ps), fees_sats=sum(t.fees for t in ps))


def pizza_anchor(db):
    t = db.payments[PIZZA]
    scripts = {s for _,_,_,s in t.inputs}
    check(t.h == 57043 and len(scripts)==1 and len(t.inputs)==131 and not t.cb_heights and
          len(t.tx.outputs)==1 and t.tx.outputs[0][0] == 10000*SAT, "Pizza anchor")
    with ANCHOR.open() as f:
        rows = list(csv.DictReader(f))
    check(sorted(int(r["input_idx"]) for r in rows)==list(range(131)), "Pizza anchor indices")
    for row in rows:
        i = int(row["input_idx"])
        check(t.tx.inputs[i][:2] == (row["prev_txid"], int(row["prev_vout"])) and
              t.inputs[i][2] == int(row["value_sats"]) and
              t.inputs[i][0] == int(row["prev_block_height"]), "Independent Pizza inputs")
    return scripts.pop()


def supplemental_s13(db):
    """Archived hex and metadata, never counted as a sample.dat transaction."""
    row = db.ev["series"]["S13"]
    tid = row["txid"]
    ref = db.ev["canonical"][tid]
    raw = bytes.fromhex(ref["hex"])
    f = io.BytesIO(raw)
    tx = may.read_tx(f, raw)
    h = row["height"]
    check(h == ref["spend_height"] == 69714 and h > LAST and
          db.tail_headers[h] == ref["json"]["status"], "S13 record/header")
    check(f.tell() == len(raw) and tx.txid == tid and tid not in db.payments and
          len(tx.inputs) == 1 and tx.inputs[0][:2] == (db.cb_hash[29097],0) and
          db.audit[29097]["txid"] == tid and db.audit[29097]["series"]=="S13",
          "S13 raw funding")
    # The archive doesn't supply the full block/position here. Don't compute
    # or export a per-block policy result for this transaction.
    p = analyze_tx(h, 1, tx, [db.cb[29097]])
    return dict(height=h, txid=tid, source_height=29097, size=len(raw),
                header_status=db.tail_headers[h], in_sample=False, merkle_inclusion_checked=False,
                encoding=signature_profile([p]))


def cohort_audit(db, script):
    ps = list(db.payments.values())
    by_series = {}
    for name in [f"S{i:02d}" for i in range(1,13)] + ["S14"]:
        rec = db.ev["series"][name]
        txid = rec["txid"]
        p = db.payments[txid]
        check(rec["height"] == p.h and rec["inputs"] == [f"{a}:{i}" for a,i,*_ in p.tx.inputs],
              f"Named spend {name}")
        if txid in db.ev["canonical"]:
            check(p.tx.raw.hex() == db.ev["canonical"][txid]["hex"], f"Named tx hex {name}")
        by_series[name] = p
    named = list(by_series.values())
    pizza = [p for p in ps if any(s==script for *_,s in p.inputs)]
    run = [p for p in ps if set(p.cb_heights) & db.run]
    tracked = {p.txid for p in named+pizza+run}
    check(len(tracked)==len(named+pizza+run), "Overlapping sample cohorts")
    core = {
        "S01_S10": named[:10], "S11_S12": named[10:12], "S14_separate": named[12:],
        "pizza_spends": pizza, "RUN0704_spends": run,
        "background": [p for p in ps if p.txid not in tracked],
    }
    groups = {label:signature_profile(v) for label,v in core.items()}
    total = signature_profile(ps)
    for field in ("transactions","inputs","strict_der","minimal_push","late_low_s_pass",
                  "late_low_s_fail","fees_sats"):
        check(total[field] == sum(g[field] for g in groups.values()), f"Group total {field}")
    for field in ("der_bytes","der_r_bytes","der_s_bytes","sequences","hash_type","locktimes"):
        check(Counter(total[field]) == sum((Counter(g[field]) for g in groups.values()),Counter()),
              f"Distribution partition {field}")
    def summary(p):
        return dict(**p.brief(), prior_key_at_second=p.prior_key,
                    coinbase_inputs=len(p.cb_heights), RUN_inputs=sorted(db.run & set(p.cb_heights)),
                    pizza_inputs=sum(s==script for *_,s in p.inputs))
    payers = [p for p in ps if any(s==script for _,s in p.tx.outputs)]
    pizza_parents = [db.payments[t] for t,ix,_,_ in db.payments[PIZZA].tx.inputs]
    check(len({x.txid for x in pizza_parents})==131,"Distinct Pizza sources")
    exact_run = signature_profile(run, lambda p,i:p.inputs[i][1] and p.inputs[i][0] in db.run)
    exact_pizza = signature_profile(pizza,lambda p,i:p.inputs[i][3]==script)
    sensitivity = dict(
        S11=signature_profile([by_series["S11"]]), S12=signature_profile([by_series["S12"]]),
        S01_S10_plus_S14=signature_profile(named[:10]+named[12:]),
        pizza_tx_itself=signature_profile([db.payments[PIZZA]]),
        pizza_only_funding_script=signature_profile([p for p in pizza if all(s==script for *_,s in p.inputs)]),
        pizza_exact_inputs=exact_pizza, RUN0704_exact_inputs=exact_run,
        pizza_funding_transactions=signature_profile(pizza_parents),
        pizza_funding_script_creditors=signature_profile(payers),
        pizza_coinbase_funded_parents=signature_profile([p for p in pizza_parents if p.cb_heights]),
        background_without_april_window=signature_profile([p for p in core["background"]
                                                         if not 51728<=p.h<=51742]))
    return dict(all=total, partition=groups, additional_overlapping_views=sensitivity,
                S13_supplement=supplemental_s13(db),
                transactions=dict(series={k:summary(p) for k,p in by_series.items()},
                                  pizza=[summary(p) for p in pizza], RUN0704=[summary(p) for p in run]),
                run_reward_count=len(db.run), run_spent_inputs=exact_run["inputs"],
                run_tracked_unspent_through_59571=sorted(db.run - {h for p in run for h in p.cb_heights}),
                pizza_funding_script=script.hex(),
                pizza_direct_inputs_from_april_cents=sum(51728<=p.h<=51742 and a==CENT for p,(_,_,a,_) in
                                                   zip(pizza_parents,db.payments[PIZZA].inputs,strict=True)))


def burst(db, script):
    """Rebuild the one-cent payments and test a conditional next-block carryover."""
    ps = [t for h in range(51728,51743) for t in db.by_h[h]]
    payments = [p for p in ps if (CENT,script) in p.tx.outputs]
    ids = {p.txid for p in payments}
    edges, parents, root = {}, {}, {}
    groups = defaultdict(list)
    for p in payments:
        check(len(p.inputs)==1 and p.fees==0, "Single-input cent transfers")
        pid, oi, _, _ = p.tx.inputs[0]
        if pid in ids:
            check(pid not in edges and db.payments[pid].tx.outputs[oi] != (CENT,script),
                  "Expected unbranched change chain")
            root[p.txid] = root[pid]
            edges[pid] = p.txid
            parents[p.txid] = pid
        else:
            root[p.txid] = p.txid
        groups[root[p.txid]].append(p)
    paths = []
    for chain in groups.values():
        first, last = chain[0], chain[-1]
        check(first.inputs[0][2] == CENT*len(chain) + sum(a for a,s in last.tx.outputs
                                                           if (a,s)!=(CENT,script)), "Chain conservation")
        paths.append(dict(start=first.brief(), end=last.brief(), tx=len(chain),
                          start_sats=first.inputs[0][2], by_height=counts(p.h for p in chain),
                          old_position_fail=sum(p.pos >= 100 for p in chain),
                          grogan=sum(p.h in db.main for p in chain)))
    counts_by_h = []
    for h in range(51728,51743):
        q = [p for p in payments if p.h==h]
        counts_by_h.append(dict(height=h, ordinary=len(db.by_h[h]), to_pizza_cent=len(q),
                                 count_fail_cent=sum(p.fees < p.old for p in q),
                                 paths=len({root[p.txid] for p in q}),
                                 direct_parent_in_prior_block=sum(p.inputs[0][0]==h-1 for p in q),
                                 coinbase_label=classify(db,h)))
    last = db.by_h[51741][-1]
    first = db.by_h[51742][0]
    check(first.tx.inputs[0][:2] == (last.txid, 0) and edges[last.txid] == first.txid,
          "200k child")
    joins = []
    for h in range(51728,51742):
        current, following = db.by_h[h], db.by_h[h+1]
        pool = current + following
        union = {p.txid for p in pool}
        deps = {p.txid: {tid for tid,*_ in p.tx.inputs if tid in union} for p in pool}
        made = replay(pool, deps, False)
        already = {p.txid for p in current}
        joins.append(dict(height=h, observed=len(current), next_observed=len(following),
                          conditional_merged_kept=len(made),
                          original_order_and_cut=made == [p.txid for p in current],
                          retained_current=sum(t in already for t in made),
                          advanced_from_next=sum(t not in already for t in made)))
    position = [p for p in db.payments.values() if p.pos >= 100 and p.fees<p.old]
    return dict(start=51728, end=51742, all_tx=len(ps), cent_payments=len(payments),
                grogan_tx=sum(p.h in db.main for p in ps),
                grogan_cent=sum(p.h in db.main for p in payments),
                cent_to_cent_edges=len(edges), chain_count=len(groups), paths=paths,
                by_height=counts_by_h,
                all_sample_position_fail=len(position),
                position_fail_in_seven_paths=sum(p.txid in ids for p in position),
                old_fail_waiver=sum(p.fees<p.old for p in ps),
                grogan_position_fail_cent=sum(p.h in db.main and p.pos>=100 for p in payments),
                adjacent_pool_experiments=joins, following_child=first.brief(),
                following_child_floor_at_previous_end=floor(first.size, first.dust,
                                                         last.before+last.size,last.pos+1,False))


def output_fingerprint(p):
    """Classify appearances, without inferring which side controls the change."""
    if len(p.shape) == 1:
        return p.shape
    check(p.shape in ("HK","KH","KK","HH"), "Unknown 2-output script pattern")
    if p.shape == "HH":
        return "HH"
    if p.prior_key:
        return p.shape+"_out1_repeats_input0"
    check(not p.known_change, f"Additional reuse category needed for {p.txid}")
    return p.shape+"_K_differs_from_inputs"


def describe_span(db, ps):
    def endpoint(p):
        return dict(utc=may.utc(db.times[p.h]), output_sats=[a for a,s in p.tx.outputs],
                    **p.brief())
    return dict(tx=len(ps), heights=len({p.h for p in ps}),
                first=endpoint(ps[0]) if ps else None, last=endpoint(ps[-1]) if ps else None,
                without_51728_51742=sum(not 51728<=p.h<=51742 for p in ps))


def wallet_history(db):
    ps = list(db.payments.values())
    classes, months = defaultdict(list), defaultdict(Counter)
    for p in ps:
        key = output_fingerprint(p)
        classes[key].append(p)
        months[may.utc(db.times[p.h])[:7]][key] += 1
    # These are single-recipient stock wallet predictions conditional on one
    # change output. Repeated keys and payee script types are observable.
    where = {
        "all_fee_positive": lambda p: p.fees>0,
        "large": lambda p: p.size>=10000,
        "large_paid": lambda p: p.size>=10000 and p.fees>0,
        "large_zero": lambda p: p.size>=10000 and not p.fees,
        "large_paid_equal_legacy_and_repeat": lambda p: (p.size>=10000 and p.prior_key and
                                                        p.fees == p.legacy_wallet),
        "large_paid_after_fee_commit_with_repeat":lambda p: p.h>=28800 and p.size>=10000 and
                                                              p.prior_key and p.fees>0,
        "mixed_new_K": lambda p: p.shape in ("KH","HK") and not p.known_change,
        "mixed_new_K_after_first_HH": lambda p: p.shape in ("KH","HK") and
                                               not p.known_change and p.h >= classes["HH"][0].h,
        "old_second_equals_first": lambda p:p.prior_key,
        "second_equals_first_after_first_HH": lambda p:p.prior_key and p.h>=classes["HH"][0].h,
        "two_outputs": lambda p:len(p.tx.outputs)==2,
        "pure_coinbase_3plus":lambda p:len(p.cb_heights)==len(p.inputs)>=3,
        "exact_50_coinbase_3plus":lambda p:len(p.cb_heights)==len(p.inputs)>=3 and
                                            all(a==BASE for _,_,a,_ in p.inputs),
    }
    firsts = {name:describe_span(db,[p for p in ps if fn(p)]) for name,fn in where.items()}
    # Explicit value links, no common-ownership or self-mining assumption.
    spend = {(k,ix):p for p in ps for k,ix,*_ in p.tx.inputs}
    links = []
    for h,pos,ix in [(28775,1,0),(29664,1,0),(34402,1,1),(38330,1,0),(43789,1,0),
                     (44410,1,0),(44734,2,0),(28507,1,0)]:
        p = db.by_h[h][pos-1]
        q = spend[p.txid,ix]
        links.append(dict(parent=p.brief(),out_index=ix,amount_sats=p.tx.outputs[ix][0],
                          child=q.brief(),child_rewards=len(q.cb_heights),
                          child_outside_rewards=sum(db.lanes[k] not in FIVE for k in q.cb_heights)))
    def wire_sorted(p):
        keys = [may.reversed_key(t) for t,ix,*_ in p.tx.inputs]
        return keys == sorted(keys)
    def numeric_sorted(p):
        keys = [t for t,ix,*_ in p.tx.inputs]
        return keys == sorted(keys)
    by_epoch = {}
    for lo,hi in [(1,28799),(28800,41525),(41526,55000),(55001,LAST),(1,LAST)]:
        grp = [p for p in ps if lo<=p.h<=hi and where["pure_coinbase_3plus"](p)]
        by_epoch[f"{lo}_{hi}"] = dict(tx=len(grp), wire_ascending=sum(map(wire_sorted,grp)),
                                       numeric_ascending=sum(map(numeric_sorted,grp)))
    signatures = {}
    for h in (29664,44410,56173,56180,57043):
        p = (db.payments[db.ev["series"]["S11" if h==56173 else "S12"]["txid"]]
             if h in (56173,56180) else db.by_h[h][0])
        signatures[str(h)] = dict(**p.brief(), source_rewards=len(p.cb_heights),
                                   source_outside=sum(db.lanes[j] not in FIVE for j in p.cb_heights),
                                   origin_min=min(i[0] for i in p.inputs), origin_max=max(i[0] for i in p.inputs),
                                   latest_coinbase=max(p.cb_heights,default=None),
                                   first_allowed_by_cb_120=max(p.cb_heights)+120 if p.cb_heights else None,
                                   wire_ascending=wire_sorted(p), numeric_ascending=numeric_sorted(p),
                                   legacy_wallet_min=p.legacy_wallet, newer_wallet_min=p.modern_wallet)
    return dict(shapes={k:describe_span(db,v) for k,v in classes.items()}, by_utc_month=months,
                appearance=firsts, exact_links=links, vin_order_pure_coinbase_3plus=by_epoch,
                landmarks=signatures, min_reward_age=min(p.h-h for p in ps for h in p.cb_heights))


def miner_observables(db):
    """Descriptive counter contrasts, with no replay or timing-window selection."""
    def lanes(hs):
        hs = sorted(hs)
        return dict(n=len(hs), within=sum(db.lanes[h] in FIVE for h in hs),
                    lane_counts=counts(db.lanes[h] for h in hs))
    r2009 = {i for k in range(1,11)
             for i in db.payments[db.ev["series"][f"S{k:02d}"]["txid"]].cb_heights}
    rmay = {i for k in ("S11", "S12")
            for i in db.payments[db.ev["series"][k]["txid"]].cb_heights}
    pizza_rewards = {i for x,*_ in db.payments[PIZZA].tx.inputs for i in db.payments[x].cb_heights}
    def steps(pairs):
        obs = [(b-a,db.extra[b]-db.extra[a],db.times[b]-db.times[a]) for a,b in pairs]
        chosen = [(gap,de,dt) for gap,de,dt in obs if 1 <= de <= 1000]
        adj = [(de,dt) for gap,de,dt in chosen if gap==1]
        return dict(pairs=len(obs), de_1_to_1000=len(chosen),
                    fewer_steps_than_heights=sum(de<gap for gap,de,dt in chosen),
                    interrupted=sum(gap>1 for gap,_,_ in chosen),
                    adjacent=len(adj), adjacent_de_one=sum(de==1 for de,dt in adj),
                    adjacent_de_gt_one=sum(de>1 for de,dt in adj),
                    adjacent_dt_under_300=sum(dt<300 for de,dt in adj),
                    adjacent_residual_at_least_299=sum(10*dt-111*de>=2990 for de,dt in adj))
    same_run = [(a,b) for a,b in it.pairwise(sorted(db.main)) if 2000<=b<=49973 and
                db.master[a]["run_id"]==db.master[b]["run_id"]]
    external = [(a,b) for p in db.payments.values()
                for a,b in it.pairwise(sorted(h for h in p.cb_heights if db.lanes[h] not in FIVE))
                if b==a+1 and 2000<=b<=49973]
    return dict(lanes={k:lanes(s) for k,s in {
                    "grogan":db.main, "S01_S10_rewards":r2009, "S11_S12_rewards":rmay,
                    "RUN0704":db.run,"pizza_parent_rewards":pizza_rewards}.items()},
                main_same_run_2000_49973=steps(same_run),
                outside_adjacent_cospent_2000_49973=steps(external),
                late_same_run=steps((a,b) for a,b in it.pairwise(sorted(db.spring))
                                    if db.spring[a]["run"]==db.spring[b]["run"]),
                definition="Adjacent or interrupted pairs prior to any residual screen. Residual seconds = dt - 11.1*dE.")


def count_lower_bound(n, total):
    """Conservative old fee in satoshis given ONLY n and total serialized bytes.

    At most 99 free transactions of at most 9,999 bytes each. For k paid
    items costing F cents in total, paid capacity is <= 1000*F-k bytes.
    If a block cannot be all-free, the least restrictive possible k is
    max(1,n-99). More paid items only tighten the capacity inequality.
    """
    if n <= 99 and total <= 9999*n:
        return 0
    k = max(1,n-99)
    return CENT * max(k, (total - 9999*(n-k) + k + 999)//1000)


def upper_csv(db, source):
    """Counterfactual stock constraints beyond the raw sample.

    A CSV does not provide transaction boundaries, fees by position, scripts of
    ordinary transactions or propagation times. No guessed transaction bodies.
    """
    from datetime import datetime
    tail_epochs = {tag:int(datetime.fromisoformat(ref["utc"]).timestamp())
                   for tag,ref in source["tags"].items()
                   if int(datetime.fromisoformat(ref["utc"]).timestamp())>db.times[-1]}
    hits, dates, totals = [], {}, defaultdict(Counter)
    corroborate, frames, tail_indistinguishable = [], 0, 0
    with BLOCKS.open() as f, (DATA/"long.bin").open("rb") as heads:
        for row in csv.DictReader(f):
            h = int(row["height"])
            n = int(row["ntx"])-1
            now = int(row["time"])
            for tag,epoch in tail_epochs.items():
                if now >= epoch and tag not in dates:
                    dates[tag] = h
            cb_script = bytes.fromhex(row["cb_scriptsig"])
            spk = bytes.fromhex(row["cb_spk"])
            check(len(cb_script)<253 and len(spk)<253 and 0<=n<65535, "CompactSize model")
            value = int(Decimal(row["cb_value"])*SAT)
            # Exact assumed stock single-input, single-output coinbase size.
            size = int(row["size"]) - 80 - (1 if n+1<253 else 3) - 60 - len(cb_script) - len(spk)
            if h > LAST:
                hdr = may.take(heads,80)
                frames += 1
                check(hdr[4:36]==previous and may.sha256d(hdr)[::-1].hex()==row["hash"] and
                      int.from_bytes(hdr[68:72],"little")==now and
                      int.from_bytes(hdr[76:],"little")==int(row["nonce"]) and
                      int.from_bytes(hdr[:4],"little")==int(row["version"])==1 and
                      int.from_bytes(hdr[72:76],"little")==int(row["bits"],16),
                      f"CSV tail header {h}")
                check(kind(spk)=="K" and cb_script==cscript_number(int(row["bits"],16))+
                      cscript_number(int(row["extranonce"])), f"CSV tail coinbase {h}")
                if not n:
                    stock = (b"\1\0\0\0\1"+bytes(32)+b"\xff"*4+bytes([len(cb_script)])+cb_script+
                             b"\xff"*4+b"\1"+struct.pack("<Q",value)+bytes([len(spk)])+spk+bytes(4))
                    check(may.sha256d(stock)==hdr[36:68], f"Tail single coinbase {h}")
            elif h==LAST:
                heads.seek((LAST+1)*80)
            previous = bytes.fromhex(row["hash"])[::-1]
            check((size > 0 and n>0) or (size==0 and n==0), "Size consistency")
            bound = count_lower_bound(n,size)
            if h <= LAST:
                check(size == db.events.get(h,{}).get("ordinary_bytes",0), "CSV bytes vs raw")
                check(bound <= sum(t.old for t in db.by_h.get(h,[])), "Invalid bound on raw sample")
                if value - BASE < bound:
                    corroborate.append(h)
                continue
            era = "before_v030_commit" if now < tail_epochs["v0.3.0"] else "at_or_after_v030_commit"
            totals[era].update(blocks=1, nonempty=int(n>0), ordinary=n, old_incompatible=int(value-BASE<bound))
            if value - BASE < bound:
                hits.append(dict(height=h,utc=may.utc(now),ordinary=n,ordinary_bytes=size,
                                 fee_if_full_sats=value-BASE,old_min_bound_sats=bound,
                                 outside=int.from_bytes(hdr[76:],"big")//163840000 not in FIVE))
            if n:
                # A witness in the relaxation which ignores internal tx structure.
                # An equal split works here. It is not a reconstruction of the block.
                b, rem = divmod(size,n)
                before, cost = 0, 0
                for j in range(1,n+1):
                    length = b + (j<=rem)
                    cost += floor(length,False,before,j,False)
                    before += length
                check(before==size, "CSV size split")
                tail_indistinguishable += int(cost <= value-BASE)
    failed = {h for h,e in db.events.items() if e["count_fail"]}
    check(set(corroborate) <= failed and frames == 70000-LAST, "CSV validation")
    return dict(start=LAST+1, end=70000, header_checks=frames, first_header_ge_commit=dates,
                aggregate_only=True, single_coinbase_merkle=frames-sum(c["nonempty"] for c in totals.values()),
                calibration=dict(nonempty=len(db.events), raw_legacy_exclusions=len(failed),
                                 detected=len(corroborate), missed=sorted(failed-set(corroborate)),
                                 false_positives=sorted(set(corroborate)-failed)),
                by_era=totals, incompatible_assuming_stock=hits,
                byte_rule_feasible_in_relaxed_equal_split=tail_indistinguishable)


def self_test():
    """Boundary and regression checks, including cases absent in the archive."""
    for n, b, pos, before, expected in [
        (9999, True, 99, 0, 0), (10000, True, 1, 0, 11), (100, True, 100, 0, 1),
        (59999, False, 1, 79999, 0), (60000, False, 1, 0, 61),
        (3000, False, 1, 80000, 4), (2999, False, 502, 199999, 0),
        (2999, False, 502, 200000, 3), (259, False, 706, 199882, 0),
        (259, False, 707, 200141, 1),
    ]:
        check(floor(n,False,before,pos,b)==expected*CENT, "Fee boundary")
        check(floor(n,True,before,pos,b)==max(expected,1)*CENT, "Dust rule")
    check(count_lower_bound(99,99*9999)==0 and count_lower_bound(100,20000)==CENT and
          count_lower_bound(3,3*9999+1)==11*CENT and count_lower_bound(1,10000)==11*CENT,
          "Aggregate boundary")
    ok = bytes.fromhex("300602010102010101")
    check(encoding(ok)==(1,1) and encoding(bytes.fromhex("30070202008002010101"))==(2,1),
          "Valid DER wrappers")
    for sample in [b"",ok[:-1],ok+b"\0",bytes.fromhex("300602018002010101"),
                   bytes.fromhex("30070202000102010101"),bytes.fromhex("300602010103010101")]:
        check(encoding(sample) is None,"Invalid DER wrapper")
    check(pushes(b"\1x") == ([b"x"],True) and pushes(b"\x4c\1x")==([b"x"],False),
          "Push parser")
    check(cscript_number(127)==b"\1\x7f" and cscript_number(128)==b"\2\x80\0", "Bignum padding")
    check(prior.projected_order(["d","a","b","c"], {"a":{"c"},"b":set(),"c":{"b"},"d":set()}) ==
          (["b","c","d","a"],2), "Dependency pass")


def validate(result):
    s = result["signatures"]
    a = result["archive"]
    t = result["policy"]
    p = t["profile"]
    b = result["april"]
    check(s["all"]["inputs"] == a["resolved_inputs"] == s["all"]["strict_der"] == 22521 and
          s["all"]["sequences"] == {"4294967295":22521} and s["all"]["locktimes"] == {"0":6226},
          "Ordinary metadata")
    check(p["all"]["dynamic_new_exact"] == a["nonempty_blocks"] and
          p["all"]["fail_count_tx"] == 1969 and p["all"]["dynamic_count_drops"] == 1970 and
          len(p["all"]["count_fail_heights"])==25, "Policy baseline")
    check(p["grogan"]["count_fail_heights"] == [44410,51728,51730,51737] and
          p["grogan"]["fail_count_tx"] == 396 and
          p["outside"]["first_count_failure"] == 29664, "Label split")
    check(b["position_fail_in_seven_paths"]==b["all_sample_position_fail"]==1947 and
          b["chain_count"]==7 and [j["height"] for j in b["adjacent_pool_experiments"]
                                   if j["original_order_and_cut"]] == [51741], "April chain")
    check(s["pizza_direct_inputs_from_april_cents"]==111 and s["run_spent_inputs"]==52,
          "Cohort funding")
    check(result["csv_supplement"]["calibration"]["detected"]==21 and
          len(result["csv_supplement"]["incompatible_assuming_stock"])==21,
          "Supplemental policy")


def build():
    self_test()
    src = source_history()
    db = Chain()
    script = pizza_anchor(db)
    pins = {str(path.relative_to(ROOT)):value for path,value in EXTRA_PINS.items()}
    for name, sha in may.PIN.items():
        folder = DATA if name in {"sample.dat","long.bin","lopp.php","gpoet.csv"} else may.LEDGER
        pins[str((folder/name).relative_to(ROOT))] = sha
    data = dict(schema=1, input_sha256=pins, archive=db.integrity,
                methods=dict(heights="inclusive, zero-based. Ordinary positions are one-based.",
                             units="satoshis, serialized bytes and UTC. DER lengths exclude hash type.",
                             compatibility="Negative evidence against exact stock rules, not software identification.",
                             selection="Condition on observed block contents, unknown full mempool.",
                             labels="Grogan HIGH+MED to 55000. Outside five lanes is a proxy. No ownership inference.",
                             signature_scope="Wire encoding and retrospective policy compatibility only.",
                             announcement="https://satoshi.nakamotoinstitute.org/emails/bitcoin-list/29/"),
                source=src, policy=timeline(db,src), signatures=cohort_audit(db,script),
                april=burst(db,script), wallet=wallet_history(db), miner=miner_observables(db),
                csv_supplement=upper_csv(db,src))
    validate(data)
    return data


def serialize(report):
    # Keep the 2,114 block rows one line apiece for inspection and small diffs.
    frame = report["policy"]["all_multi_rows"]
    token = "___COMPACT_ROW_TABLE___"
    human = {**report, "policy":{**report["policy"], "all_multi_rows":token}}
    raw = json.dumps(human, indent=2, sort_keys=True, allow_nan=False)
    rows = ",\n      ".join(json.dumps(row, separators=(",",":")) for row in frame)
    blob = (raw.replace(json.dumps(token), "[\n      "+rows+"\n    ]")+"\n").encode()
    check(json.loads(blob)["policy"]["all_multi_rows"] == frame, "Serialized frame")
    return blob


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check",action="store_true",help="Rebuild in memory and compare results.json byte for byte")
    opt = ap.parse_args()
    data = build()
    encoded = serialize(data)
    output = HERE/"results.json"
    check(not output.is_symlink() and HERE.name=="version_upgrade_and_selectcoins",
          "Unexpected output location")
    if opt.check:
        check(output.is_file() and output.read_bytes()==encoded, "results.json differs from the rerun")
    else:
        output.write_bytes(encoded)
    print("Verified" if opt.check else "Wrote",output.name,may.digest(encoded))
    print("Commits",data["source"]["commits"],"raw blocks",data["archive"]["frames"],
          "ordinary",data["archive"]["ordinary"],"inputs",data["archive"]["resolved_inputs"])
    for key in ("all","grogan","outside"):
        row = data["policy"]["profile"][key]
        print(key, "multi",row["nonempty"],"legacy exclusions",len(row["count_fail_heights"]),
              "new exclusions",len(row["byte_fail_heights"]))


if __name__ == "__main__":
    main()
