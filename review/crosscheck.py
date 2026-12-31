"""Independent historical OpenSSL replay selected without new search outcomes.

Default: 12 height pairs per new study, chosen by sorted SHA-256 of a fixed
domain plus decimal height. Verification is separate from computing this list.
With --all, repeat every search in all four studies. This is very expensive.
"""

from concurrent.futures import ThreadPoolExecutor
from ctypes import CDLL, c_char_p, c_int, c_uint, c_uint32, POINTER
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json
import time

from audit_replay import read_records, FIVE
from raw import ROOT, W, chain_check, from_disk, prefix

HERE = Path(__file__).resolve().parent
BASE = {
    "clock": HERE / "clock.jsonl",
    "helix": HERE / "helix_replay.jsonl",
    "primary": ROOT / "results/primary.jsonl",
    "replication": ROOT / "results/replication.jsonl",
}


def cases(full=False):
    jobs = []
    for name, source in [("clock", "clock_plan.csv"), ("helix", "twin_plan.csv")]:
        with (HERE / source).open() as h:
            rows = list(csv.DictReader(h))
        pair = {}
        for r in rows:
            height = int(r["height"])
            if name == "clock":
                pair[height, int(r["offset"])] = r["prefix"]
            else:
                pair[height, -11] = r["minus"]
                pair[height, 11] = r["plus"]
        byhash = lambda i: sha256(f"Patoshi evidence check v1/{name}/{i}".encode()).digest()
        heights = sorted({i for i, s in pair}, key=byhash)
        if not full:
            heights = heights[:12]
        for i in heights:
            for offset in (-11, -12 if name == "clock" else 11):
                jobs.append((name, i, -1, offset, FIVE, pair[i, offset]))
    if full:
        for name in ("primary", "replication"):
            for z in read_records(BASE[name]):
                jobs.append((name, z["height"], z["delta"], z["offset"], tuple(z["lanes"]), None))
    assert len(jobs) == (2134 if full else 48)
    return jobs


def produce(libpath, jobs, out, threads):
    import fcntl

    headers, coins = from_disk()
    chain_check(headers)
    lib = CDLL(str(libpath.resolve()))
    fn = lib.historical_reference
    fn.argtypes = [c_char_p, c_uint, POINTER(c_uint32), c_uint32]
    fn.restype = c_int

    def one(item):
        name, i, delta, off, lanes, pre = item
        blob = prefix(headers[80 * i : 80 * i + 80], coins[i], delta, off)
        if pre is not None:
            assert blob.hex() == pre
        hits = []
        for lane in lanes:
            buf = (c_uint32 * 32)()
            n = fn(blob, lane, buf, W)
            assert 0 <= n <= 32
            hits.extend(buf[:n])
        return dict(study=name, height=i, delta=delta, offset=off, lanes=list(lanes), hits=hits)

    with out.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prior = read_records(out)
        validate_keys(prior, jobs[: len(prior)])
        start = time.monotonic()
        with ThreadPoolExecutor(threads) as tp:
            for j, z in enumerate(tp.map(one, jobs[len(prior) :]), len(prior) + 1):
                print(json.dumps(z), file=handle, flush=True)
                print(j, "of", len(jobs), round(time.monotonic() - start, 2), flush=True)


def validate_keys(data, jobs):
    assert len(data) == len(jobs)
    for r, (name, i, delta, off, lanes, _) in zip(data, jobs):
        assert (r["study"], r["height"], r["delta"], r["offset"], tuple(r["lanes"])) == (
            name,
            i,
            delta,
            off,
            lanes,
        )


def check(out, jobs):
    data = read_records(out)
    validate_keys(data, jobs)
    reference = {}
    for name, f in BASE.items():
        source = read_records(f)
        assert len(source) == {"clock": 448, "helix": 534, "primary": 768, "replication": 384}[name]
        for z in source:
            key = name, z["height"], z["offset"]
            assert key not in reference
            reference[key] = dict(study=name, **z)
    summary = {}
    for name in BASE:
        group = [r for r in data if r["study"] == name]
        if not group:
            continue
        for z in group:
            assert z == reference[name, z["height"], z["offset"]]
        summary[name] = dict(
            records=len(group),
            empty=sum(not r["hits"] for r in group),
            positives=sum(len(r["hits"]) for r in group),
            hashes=W * sum(len(r["lanes"]) for r in group),
        )
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["plan", "run", "check"])
    parser.add_argument("--lib", type=Path, default=Path("/tmp/patoshi-reference.so"))
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args()
    jobs = cases(args.all)
    out = args.output or HERE / ("independent_all.jsonl" if args.all else "crosscheck.jsonl")
    if args.mode == "plan":
        print("Search records", len(jobs), "Hashes", W * sum(len(z[4]) for z in jobs))
        if not args.all:
            print([(r[0], r[1]) for r in jobs[::2]])
    elif args.mode == "run":
        produce(args.lib, jobs, out, args.threads)
    else:
        print(json.dumps(check(out, jobs), indent=2))
