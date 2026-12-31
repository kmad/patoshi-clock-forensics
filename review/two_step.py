"""A distinct second-lag prediction on historical 2009 headers.

Use the stdlib for the selection and final audit. Only the full compute mode
uses NumPy and ARM SHA instructions. OpenSSL checks a fixed subset independently.
"""

from pathlib import Path
from collections import defaultdict
from hashlib import sha256
from io import StringIO
import csv
import json
import argparse
import sys

from raw import ROOT, W, D1, sha, from_disk, counter
from helix_audit import datasets
from audit_replay import read_records, polynomial_test, FIVE

HERE = Path(__file__).resolve().parent
PACK = (HERE / "chain.bin").is_file()
STRATA = tuple(range(2000, 16000, 500))
JUMPS = (2, 5, 7)
OFF = (22, 23)
PER = 5 * W


def earlier(actual, tx, seconds):
    assert sha(tx) == actual[36:68]
    assert actual[72:76].hex() == "ffff001d" and seconds in OFF
    value = counter(tx) - 2
    assert 1 <= value < 32768
    data = value.to_bytes(1 if value < 128 else 2, "little", signed=True)
    script = tx[42:47] + bytes([len(data)]) + data
    coin = tx[:41] + bytes([len(script)]) + script + tx[42 + tx[41] :]
    stamp = int.from_bytes(actual[68:72], "little") - seconds
    return actual[:36] + sha(coin) + stamp.to_bytes(4, "little") + actual[72:76]


def encode(rows):
    fp = StringIO()
    w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return fp.getvalue().encode()


def pinned(filename, rows, create=False):
    raw = encode(rows)
    target = HERE / filename
    if create and not target.exists():
        assert not PACK
        with target.open("xb") as f:
            f.write(raw)
    assert target.read_bytes() == raw
    return sha256(raw).hexdigest()


def old_heights():
    orig = HERE if PACK else ROOT / "results"
    x = {r["height"] for r in read_records(orig / "primary.jsonl")}
    y = {r["height"] for r in read_records(HERE / "clock.jsonl")}
    assert len(x) == 256 and len(y) == 224 and not x & y
    return x | y


def rank(i):
    return sha256(f"Patoshi two-step v1/{i}".encode("ascii")).digest()


def sampling(create=False):
    previous = old_heights()
    chain, _, labels, *_ = datasets()
    L = set(labels)
    if PACK:
        coins = {
            int(i): bytes.fromhex(v)
            for i, v in json.loads((HERE / "coinbases.json").read_text()).items()
        }
        with (HERE / "two_step_frame.csv").open() as handle:
            frame = [
                dict(height=int(r["height"]), jump=int(r["jump"])) for r in csv.DictReader(handle)
            ]
    else:
        headers, coins = from_disk()
        assert headers == chain
        frame = []
        for i in range(2000, 16000):
            if (
                i in previous
                or i not in L
                or i - 1 not in L
                or i not in coins
                or i - 1 not in coins
            ):
                continue
            jump = counter(coins[i]) - counter(coins[i - 1])
            if jump in JUMPS:
                frame.append(dict(height=i, jump=jump))
    assert len(frame) == len({r["height"] for r in frame}) == 1918
    pinned("two_step_frame.csv", frame, create)
    groups = defaultdict(list)
    for r in frame:
        i = r["height"]
        assert i not in previous and i in L and i - 1 in L
        assert 2000 <= i < 16000 and r["jump"] in JUMPS
        groups[i // 500 * 500, r["jump"]].append(i)
    rows = []
    stamp = lambda j: int.from_bytes(chain[80 * j + 68 : 80 * j + 72], "little")
    for lo in STRATA:
        for d in JUMPS:
            for pos, i in enumerate(sorted(groups[lo, d], key=rank)[:3], 1):
                header = chain[i * 80 : i * 80 + 80]
                assert sha(coins[i - 1]) == chain[80 * (i - 1) + 36 : 80 * (i - 1) + 68]
                assert counter(coins[i]) - counter(coins[i - 1]) == d
                assert stamp(i) - 23 > sorted(stamp(k) for k in range(i - 11, i))[5]
                rows.append(
                    dict(
                        stratum=lo,
                        jump=d,
                        rank=pos,
                        height=i,
                        earlier22=earlier(header, coins[i], 22).hex(),
                        earlier23=earlier(header, coins[i], 23).hex(),
                    )
                )
    assert len(rows) == len({r["height"] for r in rows}) == 252
    assert len({r["earlier" + str(s)] for r in rows for s in OFF}) == 504
    pinned("two_step_plan.csv", rows, create)
    return rows


def double_check_plan(rows):
    # Regenerate with the original survey table and coinbase serializer.
    sys.path.insert(0, str(ROOT / "src"))
    from common import de, pd, np
    from headers import make, validate
    from plans import primary_pool, primary

    excluded = np.r_[primary(), pd.read_csv(HERE / "clock_plan.csv").height.unique()]
    q = primary_pool()
    q = q[~np.isin(q, excluded) & np.isin(de[q], JUMPS)]
    pinned("two_step_frame.csv", [dict(height=int(i), jump=int(de[i])) for i in q])
    for r in rows:
        i = r["height"]
        validate(i, make(i))
        for s in OFF:
            assert make(i, -2, -s)[:76].hex() == r["earlier" + str(s)]


def arm(rows, folder, threads):
    import fcntl

    double_check_plan(rows)
    import replay

    tasks = [(r["height"], -2, -s, FIVE) for r in rows for s in OFF]
    with (folder / ".two_step.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        replay.out = folder
        replay.test()
        replay.run("two_step_replay", tasks, threads=threads)


def subset(rows):
    cases = [r for r in rows if r["stratum"] in (STRATA[0], STRATA[-1])]
    assert len(cases) == 18
    return cases


def reference(rows, folder, library):
    from ctypes import CDLL, c_char_p, c_uint, c_int, POINTER, c_uint32
    import fcntl, time

    fn = CDLL(str(library.resolve())).historical_reference
    fn.argtypes = [c_char_p, c_uint, POINTER(c_uint32), c_uint32]
    fn.restype = c_int
    tasks = [
        (r["height"], -s, bytes.fromhex(r["earlier" + str(s)])) for r in subset(rows) for s in OFF
    ]
    target = folder / "two_step_reference.jsonl"
    with target.open("a") as out:
        fcntl.flock(out, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prior = read_records(target)
        assert [(z["height"], z["offset"]) for z in prior] == [
            (i, s) for i, s, p in tasks[: len(prior)]
        ]
        t0 = time.monotonic()
        for j, (i, s, pre) in enumerate(tasks[len(prior) :], 1 + len(prior)):
            hits = []
            for lane in FIVE:
                buf = (c_uint32 * 32)()
                size = fn(pre, lane, buf, W)
                assert 0 <= size <= 32
                hits.extend(buf[:size])
            print(
                json.dumps(dict(height=i, delta=-2, offset=s, lanes=FIVE, hits=hits)),
                file=out,
                flush=True,
            )
            print(j, len(tasks), round(time.monotonic() - t0, 2), flush=True)


def infer(frame):
    def scores(use_binary):
        x = {
            (row["stratum"], row["jump"], row["rank"], s): int(bool(row[f"hits{s}"]))
            if use_binary
            else row[f"hits{s}"]
            for row in frame
            for s in OFF
        }
        tests = defaultdict(list)
        by_stratum = []
        for lo in STRATA:
            block = 0
            for k in range(1, 4):
                a, b, c, d, e, f = (x[lo, j, k, s] for j in JUMPS for s in OFF)
                block += d - c + e - f
                tests["five"].append(d - c)
                tests["seven"].append(e - f)
                tests["boundary22"].append(a - c)
                tests["boundary23"].append(b - f)
            by_stratum.append(block)
        return by_stratum, tests

    blocks, tests = scores(False)
    one, _ = scores(True)
    primary = polynomial_test(blocks)
    comparisons = {k: polynomial_test(v) for k, v in tests.items()}
    orientation = max(comparisons[k]["p"] for k in ["five", "seven"])
    boundary = max(comparisons[k]["p"] for k in ["boundary22", "boundary23"])
    leave = [polynomial_test(blocks[:j] + blocks[j + 1 :])["p"] for j in range(len(blocks))]
    summary = []
    for jump in JUMPS:
        for s in OFF:
            counts = [z[f"hits{s}"] for z in frame if z["jump"] == jump]
            assert len(counts) == 84
            summary.append(
                dict(
                    jump=jump,
                    seconds=s,
                    n=len(counts),
                    hits=sum(counts),
                    positive=sum(x > 0 for x in counts),
                )
            )
    return dict(
        records=2 * len(frame),
        hashes=2 * len(frame) * PER,
        expected_each=84 * PER * (D1 + 1) / 2**256,
        verified=sum(r["hits"] for r in summary),
        cells=summary,
        primary=primary,
        orientation_max_p=orientation,
        boundary_max_p=boundary,
        comparisons=comparisons,
        nonempty=polynomial_test(one),
        leave_one_stratum_out=[min(leave), max(leave)],
        stratum_effects=blocks,
        nonempty_stratum_effects=one,
    )


def analyze(rows, folder, write=False):
    records = read_records(folder / "two_step_replay.jsonl")
    if len(records) != 2 * len(rows):
        raise RuntimeError(f"Incomplete study, {len(records)}/504")
    frame = []
    witnesses = []
    for j, r in enumerate(rows):
        item = {k: r[k] for k in ["stratum", "jump", "rank", "height"]}
        for k, s in enumerate(OFF):
            z = records[2 * j + k]
            assert (z["height"], z["delta"], z["offset"], tuple(z["lanes"])) == (
                r["height"],
                -2,
                -s,
                FIVE,
            )
            assert z["hits"] == sorted(set(z["hits"]))
            item[f"hits{s}"] = len(z["hits"])
            for v in z["hits"]:
                assert v // W in FIVE
                buf = bytes.fromhex(r[f"earlier{s}"]) + v.to_bytes(4, "big")
                digest = sha(buf)
                assert int.from_bytes(digest, "little") <= D1
                witnesses.append(
                    dict(
                        height=r["height"],
                        jump=r["jump"],
                        seconds=s,
                        inner=v,
                        header=buf.hex(),
                        hash=digest[::-1].hex(),
                    )
                )
        frame.append(item)
    result = infer(frame)
    if write:
        assert not PACK
        (folder / "two_step_blocks.csv").write_bytes(encode(frame))
        if witnesses:
            (folder / "two_step_witnesses.csv").write_bytes(encode(witnesses))
        (folder / "two_step_result.json").write_text(json.dumps(result, indent=2) + "\n")
    else:
        assert result == json.loads((folder / "two_step_result.json").read_text())
        idx = {r["height"] for r in subset(rows)}
        selected = [z for z in records if z["height"] in idx]
        assert selected == read_records(folder / "two_step_reference.jsonl")
        result["reference"] = dict(
            rows=len(selected),
            hashes=len(selected) * PER,
            empty=sum(not z["hits"] for z in selected),
            hits=sum(len(z["hits"]) for z in selected),
        )
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    cmd = argparse.ArgumentParser()
    cmd.add_argument(
        "mode",
        choices=["freeze", "run", "reference", "analyze", "check"],
        nargs="?",
        default="check",
    )
    cmd.add_argument("--folder", type=Path, default=HERE)
    cmd.add_argument("--threads", type=int, default=6)
    cmd.add_argument("--library", type=Path, default=Path("/tmp/patoshi-reference.so"))
    args = cmd.parse_args()
    if PACK and args.mode != "check":
        raise SystemExit("The evidence kit is a read-only verifier.")
    rows = sampling(args.mode == "freeze")
    if args.mode == "freeze":
        double_check_plan(rows)
        print("Plan SHA256", pinned("two_step_plan.csv", rows), len(rows), "fresh heights")
    elif args.mode == "reference":
        reference(rows, args.folder, args.library)
    else:
        if args.mode == "run":
            arm(rows, args.folder, args.threads)
        print(json.dumps(analyze(rows, args.folder, args.mode != "check"), indent=2))
