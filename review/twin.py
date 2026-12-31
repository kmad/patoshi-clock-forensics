"""Double-helix replay and split-free inference. Analysis needs only the stdlib.

The run command uses the original ARM SHA-256d software for 2009 blocks.
The evidence archive can check the whole plan, every positive and the tests.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from pathlib import Path
import argparse
import csv
import json
import math
import sys

from raw import ROOT, W, D1, from_disk, prefix, sha
from helix_audit import audit, datasets, graph
from audit_replay import read_records, polynomial_test, FIVE

HERE = Path(__file__).resolve().parent
PACK = (HERE / "chain.bin").exists()
P = (D1 + 1) / 2**256
K = 5 * W


def plan():
    _, pairs = audit()
    chain, _, labels, _, stamp, e, _, _ = datasets()
    _, links, colors, part = graph([i for i in labels if 1400 <= i <= 1916], e)
    assert links == [(p["start"], p["end"]) for p in pairs]
    if PACK:
        coins = {
            int(k): bytes.fromhex(tx)
            for k, tx in json.loads((HERE / "coinbases.json").read_text()).items()
        }
    else:
        other, coins = from_disk()
        assert other == chain
    rows = []
    for p in pairs:
        if not p["eligible_replay"]:
            continue
        i, j = p["start"], p["end"]
        assert part[i] == part[j] and colors[i] == colors[j]
        assert stamp[j] - 11 > sorted(stamp[j - 11 : j])[5]
        actual = chain[80 * j : 80 * j + 80]
        keys = [prefix(actual, coins[j], -1, d).hex() for d in (-11, 11)]
        rows.append(
            dict(
                start=i,
                height=j,
                jump=e[j] - e[i],
                component=part[j],
                color=colors[j],
                parent_gap=stamp[j] - stamp[j - 1],
                minus=keys[0],
                plus=keys[1],
            )
        )
    assert len(rows) == len({p["height"] for p in rows}) == 267
    assert len({p[s] for p in rows for s in ("minus", "plus")}) == 534
    assert max(r["height"] for r in rows) < 2000
    return sorted(rows, key=lambda r: r["height"])


def freeze(rows):
    out = StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    raw = out.getvalue().encode()
    dest = HERE / "twin_plan.csv"
    if dest.exists():
        assert dest.read_bytes() == raw
    else:
        assert not PACK
        with dest.open("xb") as fp:
            fp.write(raw)
    return sha256(raw).hexdigest()


def sizes(sub):
    parts = defaultdict(Counter)
    for r in sub:
        parts[r["component"]][r["color"]] += 1
    least = sum(min(c[0], c[1]) for c in parts.values())
    return dict(
        n=len(sub), components=len(parts), min_per_track=least, max_per_track=len(sub) - least
    )


def run(rows, folder, threads):
    import fcntl

    assert not PACK
    sys.path.insert(0, str(ROOT / "src"))
    from headers import make
    import replay

    tasks = []
    for r in rows:
        for field, off in [("minus", -11), ("plus", 11)]:
            assert make(r["height"], -1, off)[:76].hex() == r[field]
            tasks.append((r["height"], -1, off, FIVE))
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".twin.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        replay.out = folder
        replay.test()
        replay.run("helix_replay", tasks, threads=threads)


def binom_tail(n, x):
    # Small p, small cumulative count, large integer n.
    seq = [math.exp(n * math.log1p(-P))]
    for k in range(x):
        seq.append(seq[-1] * ((n - k) / (k + 1)) * (P / (1 - P)))
    return min(1.0, math.fsum(seq))


def track_support(sub):
    """A choice of side in each component specifies an oriented track.

    Paired sign flips depend only on the observed sum and the histogram
    of nonzero absolute differences. Combine equal states after each flip.
    """
    width = max([abs(r["control"] - r["early"]) for r in sub] + [0])
    sides = defaultdict(lambda: [[0] * (1 + width), [0] * (1 + width)])
    for r in sub:
        diff = r["control"] - r["early"]
        s = sides[r["component"]][r["color"]]
        s[0] += diff
        if diff:
            s[abs(diff)] += 1
    states = Counter({(0,) * (1 + width): 1})
    for a, b in sides.values():
        nxt = Counter()
        for s, f in states.items():
            for v in (a, b):
                nxt[tuple(i + j for i, j in zip(s, v))] += f
        states = nxt
    assert sum(states.values()) == 1 << len(sides)
    return states


def maximum_test(sub):
    values = track_support(sub)
    best = Fraction(0)
    for obs, *freq in values:
        distribution = Counter({0: 1})
        for k, reps in enumerate(freq, 1):
            for _ in range(reps):
                nxt = Counter()
                for j, count in distribution.items():
                    nxt[j + k] += count
                    nxt[j - k] += count
                distribution = nxt
        p = Fraction(sum(v for d, v in distribution.items() if d >= obs), 1 << sum(freq))
        best = max(best, p)
    return dict(
        maximum_p=float(best),
        numerator=best.numerator,
        denominator=best.denominator,
        active_orientations=sum(values.values()),
        distinct_statistics=len(values),
    )


def cell(sub):
    diffs = [r["control"] - r["early"] for r in sub]
    return dict(
        n=len(sub),
        expected_each=len(sub) * P * K,
        hits=[sum(r[s] for r in sub) for s in ["early", "control"]],
        nonempty=[sum(r[s] > 0 for r in sub) for s in ["early", "control"]],
        more_control=sum(d > 0 for d in diffs),
        more_early=sum(d < 0 for d in diffs),
        ties=diffs.count(0),
        paired=polynomial_test(diffs),
    )


def analyze(rows, folder, write=False):
    records = read_records(folder / "helix_replay.jsonl")
    if len(records) != 2 * len(rows):
        raise RuntimeError(f"Incomplete study. {len(records)} of {2 * len(rows)}.")
    hits = []
    group = []
    for j, r in enumerate(rows):
        item = {k: v for k, v in r.items() if k not in ("minus", "plus")}
        for field, slot, name, offset in [("minus", 0, "early", -11), ("plus", 1, "control", 11)]:
            rec = records[2 * j + slot]
            assert (rec["height"], rec["delta"], rec["offset"], tuple(rec["lanes"])) == (
                r["height"],
                -1,
                offset,
                FIVE,
            )
            assert rec["hits"] == sorted(set(rec["hits"]))
            item[name] = len(rec["hits"])
            for k in rec["hits"]:
                assert k // W in FIVE
                header = bytes.fromhex(r[field]) + k.to_bytes(4, "big")
                digest = sha(header)
                assert int.from_bytes(digest, "little") <= D1
                hits.append(
                    dict(
                        height=r["height"],
                        offset=offset,
                        inner=k,
                        header=header.hex(),
                        hash=digest[::-1].hex(),
                    )
                )
        group.append(item)
    small = [r for r in group if r["jump"] <= 5]
    short = sizes(small)
    assert (short["n"], short["min_per_track"]) == (151, 63)
    assert sizes(group)["min_per_track"] == 121
    main = cell(group)
    brief = cell(small)
    p = binom_tail(short["min_per_track"] * K, brief["hits"][0])
    summary = dict(
        prefixes=len(records),
        hashes=len(records) * K,
        positive_hits=len(hits),
        main=main,
        short=brief,
        short_null=dict(gate=main["paired"]["p"] <= 0.05, least_expected=63 * K * P, upper_p=p),
        any_track={
            k: dict(**sizes(sub), **maximum_test(sub))
            for k, sub in [("all", group), ("short", small)]
        },
        adjacent=cell([r for r in group if r["height"] == r["start"] + 1]),
        interleaved=cell([r for r in group if r["height"] > r["start"] + 1]),
    )
    target = folder / "twin_result.json"
    if write:
        assert not PACK
        for data, dest in [(hits, "twin_witnesses.csv"), (group, "twin_blocks.csv")]:
            with (folder / dest).open("w", newline="") as fd:
                fields = list(data[0]) if data else ["height", "offset", "inner", "header", "hash"]
                w = csv.DictWriter(fd, fieldnames=fields)
                w.writeheader()
                w.writerows(data)
        target.write_text(json.dumps(summary, indent=2) + "\n")
    elif target.is_file():
        stored = json.loads(target.read_text())
        # Cross-platform libm variation can affect only this computed tail.
        assert math.isclose(stored["short_null"]["upper_p"], p, rel_tol=1e-12)
        stored["short_null"]["upper_p"] = p
        assert summary == stored
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    cmd = argparse.ArgumentParser()
    cmd.add_argument(
        "mode", choices=["freeze", "run", "analyze", "check"], nargs="?", default="check"
    )
    cmd.add_argument("--folder", type=Path, default=HERE)
    cmd.add_argument("--threads", type=int, default=6)
    args = cmd.parse_args()
    rows = plan()
    digest = freeze(rows)
    if args.mode == "freeze":
        print("SHA256", digest)
        print(sizes(rows), sizes([r for r in rows if r["jump"] <= 5]))
    else:
        if args.mode == "run":
            run(rows, args.folder, args.threads)
        print(json.dumps(analyze(rows, args.folder, args.mode in ("run", "analyze")), indent=2))
