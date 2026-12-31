"""Probe the ARM search at both ends and inside every planned lane.

Checks the 32-bit screening word against Python hashlib. An instrumented
build records the digest word even if it is nonzero. The production search
runs on the same inputs unmodified, with a separate test at known winners.
This test needs Apple Silicon or ARMv8 SHA-2 and clang. It does not read
any follow-up search outcomes and cannot certify exhaustive enumeration.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from ctypes import CDLL, c_char_p, c_uint32, POINTER
from hashlib import sha256
import csv
import json
import subprocess

from raw import ROOT, W, D1, from_disk, prefix, chain_check, sha
from audit_replay import read_records, FIVE

HERE = Path(__file__).resolve().parent


def build(tmp, instrument=False):
    src = (ROOT / "src" / "historical.c").read_text()
    path = tmp / ("instrument" if instrument else "plain")
    if instrument:
        marker = "if(y.b[3]==0){"
        assert src.count(marker) == 1
        src = src.replace(marker, "buf[count++]=y.b[3]; continue; " + marker)
    path.with_suffix(".c").write_text(src)
    lib = path.with_suffix(".so")
    subprocess.run(
        [
            "clang",
            "-O3",
            "-mcpu=native",
            "-fPIC",
            "-shared",
            str(path.with_suffix(".c")),
            "-o",
            str(lib),
        ],
        check=True,
    )
    fn = CDLL(str(lib)).examine
    fn.argtypes = [c_char_p, c_uint32, c_uint32, POINTER(c_uint32)]
    return fn


def probe():
    heads, coins = from_disk()
    chain_check(heads)
    tasks = []
    for name in ("primary", "replication"):
        for r in read_records(ROOT / "results" / (name + ".jsonl")):
            i = r["height"]
            pre = prefix(heads[i * 80 : i * 80 + 80], coins[i], r["delta"], r["offset"])
            tasks.append((pre, r["lanes"]))
    with (HERE / "clock_plan.csv").open() as f:
        for r in csv.DictReader(f):
            i = int(r["height"])
            pre = prefix(heads[i * 80 : i * 80 + 80], coins[i], -1, int(r["offset"]))
            assert pre.hex() == r["prefix"]
            tasks.append((pre, FIVE))
    with (HERE / "twin_plan.csv").open() as f:
        for r in csv.DictReader(f):
            i = int(r["height"])
            for key, off in [("minus", -11), ("plus", 11)]:
                pre = prefix(heads[i * 80 : i * 80 + 80], coins[i], -1, off)
                assert pre.hex() == r[key]
                tasks.append((pre, FIVE))
    assert len(set(pre for pre, _ in tasks)) == len(tasks) == 2134
    count = 0
    size = 256
    buf = (c_uint32 * size)()
    out = (c_uint32 * 32)()
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        inst = build(tmp, True)
        plain = build(tmp, False)
        # Exercise both boundaries of the half-open intervals at known winners.
        for i in range(1, 32256):
            header = heads[i * 80 : i * 80 + 80]
            k = int.from_bytes(header[-4:], "big")
            assert 2 <= k < 2**32 - 2 and int.from_bytes(sha(header), "little") <= D1
            for a, b in [(k, k + 2), (k - 1, k + 1), (k - 2, k)]:
                seen = plain(header, a, b, out)
                assert 0 <= seen <= 32
                assert out[:seen] == [
                    j
                    for j in range(a, b)
                    if sha(header[:76] + j.to_bytes(4, "big"))[-4:] == bytes(4)
                ]
        for pre, lanes in tasks:
            for lane in lanes:
                random = int.from_bytes(sha256(pre + bytes([lane])).digest(), "big") % (
                    W - 3 * size
                )
                for start in [W * lane, W * lane + size + random, W * (lane + 1) - size]:
                    end = start + size
                    # historical.c loads the last 16 bytes, then overwrites the nonce.
                    header = pre + bytes(4)
                    assert inst(header, start, end, buf) == size
                    words = [
                        int.from_bytes(sha(pre + k.to_bytes(4, "big"))[-4:], "big")
                        for k in range(start, end)
                    ]
                    assert buf[:] == words
                    seen = plain(header, start, end, out)
                    assert 0 <= seen <= 32
                    assert out[:seen] == [start + j for j, w in enumerate(words) if w == 0]
                    count += size
    return dict(
        prefixes=len(tasks),
        lanes=sum(len(s) for _, s in tasks),
        per_segment=size,
        words=count,
        winner_heights=32255,
        winner_edge_checks=32255 * 3,
        source_sha256=sha256((ROOT / "src" / "historical.c").read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    report = probe()
    print(report)
    (HERE / "probe.json").write_text(json.dumps(report, indent=2) + "\n")
