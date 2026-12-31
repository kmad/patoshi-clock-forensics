"""Reproducible, offline check of historical coinbase serialization and metadata.

Run with the workspace Python -B -S. Only this directory receives outputs.
There is no mining, key generation, or analysis of cryptographic strength.
"""
import argparse
import bisect
import csv
import gzip
import io
import json
import math
import os
import re
import sqlite3
import struct
import subprocess
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARCHIVE = ROOT / 'data'
LEDGER = ROOT / 'extensions/satoshi-bitcoin-ledger/data'
COHORT = ROOT / 'extensions/lane_transitions_and_december/december_external_miner_track_RUN0704.csv'
BTC = ROOT.parent / 'btc/bitcoin'
SOURCE_REFS = {
    'v0.1.5': '8dca7864f793072701f810e4c5ea12a6e1087085',
    'v0.1.6test1': '956468c29adcbff83ab7c2e52d91f8e87b704853',
    'v0.2.0': 'e2c2648c14f4b87d331dbc30f0f2bd4aab9ce7e6',
    'v0.2.2': 'e4806597650d8a17f1da7a5b5501eb367ea786fc',
    'v0.2.4': '75199de534a590329a3b636d63fade2e4544ce97',
    'v0.2.5': '0184604aaf21f8279df9ecbee7be4fbf0bbf99c1',
    'v0.2.6': 'cb420a1dfc23d3c11c5281ed8f7ae003c2f61594',
    'v0.2.7': 'c2430126d75318508836a24f90d3524320190465',
    'v0.2.8': '2d98de1b3ae2ade8b1e5493bc63c0c1d776deeb1',
    'v0.2.9': '42605ce8bcc9bd01b86491c74fee14de77960868',
    'v0.2.10': 'f93d5f9ffe1e12079e560a735111735924726a06',
    'v0.2.11': 'e5681bb12154bae75977d091190e924d8e6984cd',
    'v0.2.12': '24ba1b64e93baafba2657ba7d8b63c759c3439ce',
    'v0.2.13': '68b973a913fd1569d3a9a444d4233b15f7866e3e',
    'v0.3.0': 'd77eac25b2ecd8e6ff5619cfa57d0ebc0682ed09',
}
FILES = [ARCHIVE / name for name in ('blocks_0_70000.csv', 'sample.dat', 'long.bin', 'lopp.php')]
FILES.extend([LEDGER / 'satoshi_blocks_master.csv.gz', LEDGER / 'blocks_0_55000.sqlite.gz',
              COHORT, ROOT / 'results/replication.jsonl'])
FILES.extend(ROOT / 'review' / (name+'.csv') for name in (
    'primary_by_height', 'clock_plan', 'twin_plan', 'two_step_plan'))


def must(w, msg):
    if not w:
        raise ValueError(msg)


def signatures():
    return {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in FILES}


def cpp():
    git = Path('/Library/Developer/CommandLineTools/usr/bin/git')
    result = {}
    for tag, rev in SOURCE_REFS.items():
        out = {}
        for filename, labels in {
            'main.cpp': ['CBigNum bnExtraNonce = 0', 'scriptSig << nBits << ++bnExtraNonce',
                         'scriptPubKey << key.GetPubKey() << OP_CHECKSIG', 'key.MakeNewKey();'],
            'script.h': ['push_uint64(uint64 n)', 'n >= 1 && n <= 16', 'operator<<(const CBigNum& b)',
                         '*this << b.getvch();', 'b.size() < OP_PUSHDATA1'],
            'bignum.h': ['getvch() const', 'BN_bn2mpi(this, &vch[0]);',
                         'vch.erase(vch.begin(), vch.begin() + 4);', 'reverse(vch.begin(), vch.end());'],
            'key.h': ['NID_secp256k1', 'i2o_ECPublicKey(pkey,'],
        }.items():
            src = subprocess.check_output(
                [str(git) if git.is_file() else 'git', '--no-optional-locks', '-C', str(BTC),
                 'cat-file', 'blob', rev+':'+filename], env=dict(os.environ, GIT_NO_LAZY_FETCH='1',
                    GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0',
                    TMPDIR=str(HERE))).decode('latin-1')
            lines = src.splitlines()
            if filename == 'key.h':
                must('EC_KEY_set_conv_form' not in src, 'key conversion override')
            out[filename] = {s: [i for i, line in enumerate(lines, 1) if s in line] for s in labels}
            must(all(out[filename].values()), f'{tag} {filename} source drift')
        result[tag] = out
    return result


def sig_num(i):
    """Positive OpenSSL MPI payload after removing length, in script byte order."""
    must(i >= 0, 'negative script number')
    payload = i.to_bytes((i.bit_length()+7)//8, 'little')
    if payload and payload[-1] >= 128:
        payload += b'\0'
    return payload


def push(payload):
    if len(payload) < 76:
        return bytes([len(payload)]) + payload
    if len(payload) < 256:
        return bytes([76, len(payload)]) + payload
    raise ValueError('Unexpectedly long payload')


def sig(bits, en):
    # nBits is always well above 16, but bnExtraNonce is *always* CBigNum.
    must(bits > 16, 'unexpected compact target')
    return push(sig_num(bits)) + push(sig_num(en))


def take(f, n):
    raw = f.read(n)
    must(len(raw) == n, 'truncated')
    return raw


def compact(f):
    h = take(f, 1)[0]
    if h < 253:
        return h
    n = int.from_bytes(take(f, {253:2, 254:4, 255:8}[h]), 'little')
    must(n >= {253:253, 254:65536, 255:1 << 32}[h], 'non-minimal CompactSize')
    return n


def coin(script, value, pub):
    must(max(len(script), len(pub)) < 253, 'coinbase CompactSize')
    return (b'\x01\0\0\0\x01'+bytes(32)+b'\xff'*4+bytes([len(script)])+script+b'\xff'*4+
            b'\x01'+struct.pack('<QB',value,len(pub))+pub+bytes(4))


def double(b):
    return sha256(sha256(b).digest()).digest()


def decode_tx(f, body):
    off = f.tell()
    take(f, 4)
    prevouts = []
    for j in range(compact(f)):
        prevouts.append((take(f, 32), int.from_bytes(take(f, 4), 'little')))
        take(f, compact(f)+4)
    outputs = []
    for j in range(compact(f)):
        amount = int.from_bytes(take(f, 8), 'little')
        outputs.append((amount, take(f, compact(f))))
    take(f,4)
    return body[off:f.tell()], prevouts, outputs


def load_blocks():
    with (ARCHIVE / 'blocks_0_70000.csv').open() as f:
        entries = list(csv.DictReader(f))
    must([int(r['height']) for r in entries] == list(range(70001)), 'CSV heights')
    blocks, pubkeys, count = [], defaultdict(list), 0
    for h, r in enumerate(entries):
        b = {k: int(r[k]) for k in ['height','ntx','nonce','extranonce','size','time']}
        b['bits'] = int(r['bits'], 16)
        b['amount'] = int(Decimal(r['cb_value'])*100_000_000)
        b['script'] = bytes.fromhex(r['cb_scriptsig'])
        b['spk'] = bytes.fromhex(r['cb_spk'])
        b['raw'] = coin(b['script'],b['amount'],b['spk'])
        b['wire_id'] = double(b['raw'])
        b['header_hash'] = bytes.fromhex(r['hash'])[::-1]
        b['clock'] = count
        b['slot'] = int.from_bytes(b['nonce'].to_bytes(4,'little'), 'big') // 163_840_000
        b['high'] = b['nonce'] >> 24 >= 64
        count += b['ntx']
        b['match'] = b['script'] == sig(b['bits'],b['extranonce'])
        b['p2pk65'] = len(b['spk']) == 67 and b['spk'][:2] == b'\x41\x04' and b['spk'][-1:] == b'\xac'
        if b['p2pk65']:
            pubkeys[b['spk']].append(h)
        blocks.append(b)
    must(blocks[0]['script'] == sig(blocks[0]['bits'],4) + push(
        b'The Times 03/Jan/2009 Chancellor on brink of second bailout for banks'), 'Genesis')
    return blocks, pubkeys


def archive(blocks, pubkeys):
    """Only canonical block and transaction integrity checks, no enumeration."""
    with (ARCHIVE / 'long.bin').open('rb') as fr:
        headers = fr.read(80*len(blocks))
    with (ARCHIVE / 'sample.dat').open('rb') as f:
        complete = singleton_only = csv_only = ordinary = multi_raw = 0
        tail = None
        events = []
        for h,b in enumerate(blocks):
            hdr = headers[h*80:h*80+80]
            must(hdr[4:36] == (blocks[h-1]['header_hash'] if h else bytes(32))
                 and hdr[68:] == struct.pack('<III', b['time'], b['bits'], b['nonce'])
                 and double(hdr) == b['header_hash'], f'header #{h}')
            if tail is None:
                magic, n = struct.unpack('<4sI', take(f, 8))
                must(magic == bytes.fromhex('f9beb4d9') and n == b['size'], f'frame #{h}')
                raw = f.read(n)
                if len(raw) != n:
                    must(hdr.startswith(raw), 'final incomplete header')
                    tail = dict(height=h,bytes=len(raw),declared=n)
            if tail is not None:
                if b['ntx'] == 1:
                    must(hdr[36:68] == b['wire_id'] and b['size']==81+len(b['raw']), f'single #{h}')
                    singleton_only += 1
                else:
                    csv_only += 1
                continue
            stream = io.BytesIO(raw)
            must(take(stream,80) == hdr and compact(stream) == b['ntx'], f'block #{h}')
            raw_cb,_,_ = decode_tx(stream,raw)
            must(raw_cb == b['raw'], f'coinbase #{h}')
            layer = [b['wire_id']]
            for i in range(1,b['ntx']):
                raw_tx, vin, vout = decode_tx(stream,raw)
                layer.append(double(raw_tx))
                ordinary += 1
                for j,(amount,spk) in enumerate(vout):
                    for reward in pubkeys.get(spk,()):
                        events.append(dict(reward=reward, payment_height=h, index=i, vout=j,
                                           satoshis=amount, same_tx_spends_reward=(blocks[reward]['wire_id'],0) in vin,
                                           relative_to_reward='later' if reward<h else 'same' if reward==h else 'earlier'))
            must(stream.tell() == n, 'block length')
            while len(layer)>1:
                if len(layer)%2:
                    layer.append(layer[-1])
                layer = [double(l+r) for l,r in zip(layer[::2], layer[1::2])]
            must(layer[0] == hdr[36:68], f'Merkle #{h}')
            complete += 1
            multi_raw += b['ntx'] > 1
    raw = gzip.decompress((LEDGER / 'blocks_0_55000.sqlite.gz').read_bytes())
    must(raw[18:20] == b'\x02\x02','expected WAL flags')
    db = sqlite3.connect(':memory:')
    try:
        db.deserialize(raw[:18]+b'\x01\x01'+raw[20:])
        db.execute('PRAGMA temp_store=MEMORY')
        db.execute('PRAGMA query_only=ON')
        rows = db.execute('SELECT height,nbits,extranonce,cb_scriptsig,cb_spk,cb_value,cb_txid FROM blocks ORDER BY height')
        db_count = 0
        for h,bits,en,ss,spk,value,txid in rows:
            b = blocks[h]
            must((db_count,b['bits'],b['extranonce'],b['script'].hex(),b['spk'].hex(),b['amount'],
                  b['wire_id'][::-1].hex()) == (h,bits,en,ss,spk,value,txid), f'SQLite #{h}')
            db_count += 1
    finally:
        db.close()
    must(db_count == 55001 and complete+singleton_only+csv_only == 70001, 'coverage')
    return dict(headers=len(blocks), raw_blocks=complete, raw_multitx=multi_raw,
                ordinary_transactions=ordinary, raw_partial=tail, sqlite_coinbases=db_count,
                supplemental_header_singletons=singleton_only, total_committed=complete+singleton_only,
                csv_only_coinbases=csv_only), events

