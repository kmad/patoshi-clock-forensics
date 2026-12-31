"""Full OpenSSL 3 rescan on selected positives and negatives. Stdlib + reference.c."""

from raw import ROOT, W, from_disk, chain_check, prefix
from ctypes import CDLL, c_char_p, c_int, c_uint, POINTER, c_uint32
from pathlib import Path
import argparse
import json
import time

HERE = Path(__file__).resolve().parent


def targets():
    primary = [
        json.loads(line) for line in (ROOT / "results/primary.jsonl").read_text().splitlines()
    ]
    replication = [
        json.loads(line) for line in (ROOT / "results/replication.jsonl").read_text().splitlines()
    ]
    # Deliberate stress cases: three certificate heights, double hits in each
    # primary arm, and both typical and double-hit replication records.
    chosen = {4124, 4758, 15481, 15913, 11995, 2174}
    jobs = (
        [r for r in primary if r["height"] in chosen]
        + replication[:6]
        + [r for r in replication if len(r["hits"]) == 2]
    )
    assert len(jobs) == 27
    return jobs


def main(path, output):
    headers, coins = from_disk()
    chain_check(headers)
    lib = CDLL(str(path.resolve()))
    examine = lib.historical_reference
    examine.argtypes = [c_char_p, c_uint, POINTER(c_uint32), c_uint32]
    examine.restype = c_int
    jobs = targets()
    known = (
        [json.loads(line) for line in output.read_text().splitlines()] if output.exists() else []
    )
    assert known == jobs[: len(known)]
    start = time.monotonic()
    print("Rows to rescan", len(jobs) - len(known))
    with output.open("a") as writer:
        for r in jobs[len(known) :]:
            i = r["height"]
            blob = prefix(headers[i * 80 : i * 80 + 80], coins[i], r["delta"], r["offset"])
            hits = []
            for lane in r["lanes"]:
                buf = (c_uint32 * 32)()
                count = examine(blob, lane, buf, W)
                assert 0 <= count <= 32
                hits.extend(buf[:count])
            assert hits == r["hits"], (r, hits)
            print(json.dumps(dict(r, hits=hits)), file=writer, flush=True)
            print(i, r["offset"], hits, round(time.monotonic() - start, 1), flush=True)
    print(
        "Independently enumerated",
        sum(len(r["lanes"]) for r in jobs) * W,
        "double hashes in",
        len(jobs),
        "rows. Matching nonces",
        sum(len(r["hits"]) for r in jobs),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("--output", type=Path, default=HERE / "reference.jsonl")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Do not disable assertions.")
    main(args.library, args.output)
