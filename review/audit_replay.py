"""Rebuild every replay prefix from raw blocks. Verify witnesses and tests.

Python standard library only. Works in the workspace or unpacked evidence kit.
A reported solution can be checked immediately. No short list can certify an
empty search. For those claims see reference.py and the full replay scripts.
"""

from collections import Counter
from math import comb
from pathlib import Path
import argparse
import json
import csv

from raw import ROOT, W, D1, chain_check, from_disk, prefix, counter, sha
from six_headers import proof

HERE = Path(__file__).resolve().parent
BUNDLED = (HERE / "chain.bin").is_file()
RESULTS = HERE if BUNDLED else ROOT / "results"
FIVE = (0, 2, 3, 4, 5)
P = (D1 + 1) / 2**256


def read_records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def polynomial_test(effects):
    """Independent exact sign randomization using multiplicity polynomials."""
    weights = Counter(abs(k) for k in effects if k)
    observed = sum(effects)
    dist = {0: 1}
    for step, num in weights.items():
        nxt = Counter()
        terms = [((2 * j - num) * step, comb(num, j)) for j in range(num + 1)]
        for s, a in dist.items():
            for t, b in terms:
                nxt[s + t] += a * b
        dist = nxt
    denom = 1 << sum(weights.values())
    assert sum(dist.values()) == denom
    numerator = sum(c for k, c in dist.items() if k >= observed)
    return dict(difference=observed, numerator=numerator, denominator=denom, p=numerator / denom)


def occupancy(jumps, flags):
    """Exploratory, conditional on the number of nonempty searches.

    Count choices that occupy at most as many distinct jump groups as observed.
    This sums over WHICH groups, without assuming any of the four was fixed.
    It cannot account for the decision to inspect this particular statistic.
    """
    counts = Counter(jumps)
    n = sum(flags)
    u = len({j for j, f in zip(jumps, flags) if f})
    states = {(0, 0): 1}
    for c in counts.values():
        nxt = Counter()
        for (m, b), ways in states.items():
            for k in range(min(c, n - m) + 1):
                nxt[m + k, b + (k > 0)] += ways * comb(c, k)
        states = nxt
    total = comb(len(flags), n)
    assert sum(states[n, i] for i in range(n + 1)) == total
    return dict(
        n=n, groups=u, conditional_probability=sum(states[n, i] for i in range(u + 1)) / total
    )


def clock_test(cells):
    # Three +- split pairs are equivalent to the six choices of middle groups.
    mass = {0: 1}
    measured = 0
    for lo in range(2000, 16000, 500):
        a, b, c, d = [cells[lo, j, -11] - cells[lo, j, -12] for j in (5, 6, 7, 8)]
        measured += b + c - a - d
        nxt = Counter()
        for s, f in mass.items():
            for value in [a + b - c - d, a + c - b - d, a + d - b - c]:
                nxt[s + value] += f
                nxt[s - value] += f
        mass = nxt
    assert sum(mass.values()) == 6**28
    top = sum(f for s, f in mass.items() if s >= measured)
    return dict(observed=measured, tail=top, total=6**28, p=top / 6**28)


def inspect(include_clock=False):
    if BUNDLED:
        headers = (HERE / "chain.bin").read_bytes()
        coins = {
            int(i): bytes.fromhex(tx)
            for i, tx in json.loads((HERE / "coinbases.json").read_text()).items()
        }
    else:
        headers, coins = from_disk()
    chain_check(headers)
    proof(headers, False)

    def actual(i):
        return headers[80 * i : 80 * (i + 1)]

    def get_counter(i):
        assert sha(coins[i]) == actual(i)[36:68]
        return counter(coins[i])

    datasets = {
        "primary": read_records(RESULTS / "primary.jsonl"),
        "replication": read_records(RESULTS / "replication.jsonl"),
    }
    sizes = {"primary": 768, "replication": 384, "clock": 448}
    if include_clock:
        datasets["clock"] = read_records(HERE / "clock.jsonl")
        with (HERE / "clock_plan.csv").open() as f:
            plan = list(csv.DictReader(f))
        assert len(plan) == 448
    headers_seen = set()
    counts = Counter()
    prior = set()
    report = {}
    for name, rows in datasets.items():
        assert len(rows) == sizes[name]
        offsets = {"primary": [-11, 11, 0], "replication": [-11], "clock": [-11, -12]}[name]
        expected_lanes = (0, 1, 2, 3) if name == "replication" else FIVE
        nslots = len(offsets)
        heights = [r["height"] for r in rows[::nslots]]
        assert len(set(heights)) == len(heights) and not set(heights).intersection(prior)
        prior.update(heights)
        nwork = 0
        for j, r in enumerate(rows):
            i = r["height"]
            assert i == heights[j // nslots]
            off = offsets[j % nslots]
            assert (r["delta"], r["offset"], tuple(r["lanes"])) == (
                -int(off != 0),
                off,
                expected_lanes,
            )
            base = actual(i)
            assert get_counter(i) > 1
            key = prefix(base, coins[i], r["delta"], off)
            assert key not in headers_seen
            headers_seen.add(key)
            if name == "replication":
                assert 27000 <= i <= 32255 and int.from_bytes(base[76:], "big") // W in (0, 2)
                assert (
                    int.from_bytes(base[68:72], "little")
                    - int.from_bytes(actual(i - 1)[68:72], "little")
                    >= 60
                )
            else:
                assert 2000 <= i < 16000 and 2 <= get_counter(i) - get_counter(i - 1) <= 40
            if name == "clock":
                assert (i, off, key.hex(), get_counter(i) - get_counter(i - 1)) == (
                    int(plan[j]["height"]),
                    int(plan[j]["offset"]),
                    plan[j]["prefix"],
                    int(plan[j]["jump"]),
                )
            assert r["hits"] == sorted(set(r["hits"]))
            nwork += W * len(expected_lanes)
            for k in r["hits"]:
                assert k // W in expected_lanes
                header = key + k.to_bytes(4, "big")
                assert int.from_bytes(sha(header), "little") <= D1
                counts[name, "hits"] += 1
                if header == base:
                    counts[name, "real"] += 1
            if not off:
                assert int.from_bytes(base[76:], "big") in r["hits"]
        report[name] = dict(
            records=len(rows),
            hashes=nwork,
            verified=counts[name, "hits"],
            known=counts[name, "real"],
        )
    assert counts["primary", "real"] == 256

    earlier, sham, real = (datasets["primary"][s::3] for s in range(3))
    rows = []
    for a, b, z in zip(earlier, sham, real):
        i = a["height"]
        rows.append(
            dict(
                height=i,
                jump=get_counter(i) - get_counter(i - 1),
                minus11=len(a["hits"]),
                plus11=len(b["hits"]),
                additional=len(z["hits"]) - 1,
            )
        )
    left = [z["minus11"] for z in rows]
    right = [z["plus11"] for z in rows]
    repl = datasets["replication"]
    active = [sum(k // W in (0, 2) for k in z["hits"]) for z in repl]
    control = [sum(k // W in (1, 3) for k in z["hits"]) for z in repl]
    for name, a, b in [("primary", left, right), ("replication", active, control)]:
        stats = polynomial_test([y - x for x, y in zip(a, b)])
        report[name].update(
            hypothesis=sum(a),
            comparison=sum(b),
            nonempty=[sum(x > 0 for x in a), sum(y > 0 for y in b)],
            exact=stats,
        )
        original = json.loads((RESULTS / "replay.json").read_text())[name]
        assert (stats["numerator"], stats["denominator"], sum(a), sum(b)) == (
            original["signflip"]["favorable"],
            original["signflip"]["possible"],
            original["test"],
            original["control"],
        )
    jumps = [r["jump"] for r in rows]
    evidence = [r for r in rows if r["minus11"]]
    report["exploratory"] = dict(
        positive_heights=sorted(r["height"] for r in evidence),
        positive_jumps=sorted({r["jump"] for r in evidence}),
        occupancy=occupancy(jumps, [int(k > 0) for k in left]),
        small_n=sum(v <= 5 for v in jumps),
        small_hits=sum(r["minus11"] for r in rows if r["jump"] <= 5),
        small_control=sum(r["plus11"] for r in rows if r["jump"] <= 5),
    )

    # Conditioning on solutions found per actual header, the winner would
    # be the largest inner value with probability 1/n if exchangeable.
    freq = Counter()
    dist = {0: 1}
    heights = 0
    highest = 0
    for r in real:
        winner = int.from_bytes(actual(r["height"])[76:], "big")
        if len(r["hits"]) < 2:
            continue
        heights += 1
        highest += int(max(r["hits"]) == winner)
        nxt = Counter()
        for score, c in dist.items():
            nxt[score + 1] += c
            nxt[score] += c * (len(r["hits"]) - 1)
        dist = nxt
        for k in r["hits"]:
            if k == winner:
                continue
            freq["total"] += 1
            freq["lower_lane"] += int(k // W < winner // W)
            freq["same_lane"] += int(k // W == winner // W)
            freq["higher_lane"] += int(k // W > winner // W)
            freq["lower_inner"] += int(k < winner)
            freq["lower_position"] += int(k % W < winner % W)
    report["ordering"] = dict(
        freq,
        headers=heights,
        highest=highest,
        illustrative_exchangeability_tail=sum(f for k, f in dist.items() if k >= highest)
        / sum(dist.values()),
    )
    if include_clock:
        bins = Counter()
        totals = Counter()
        for z in datasets["clock"]:
            i = z["height"]
            j = get_counter(i) - get_counter(i - 1)
            idx = i // 500 * 500, j, z["offset"]
            bins[idx] += len(z["hits"])
            totals[idx] += 1
        assert len(totals) == 224 and set(totals.values()) == {2}
        result = clock_test(bins)
        report["clock"]["exact"] = result
        report["clock"]["cells"] = {
            f"{j}/{off}": sum(bins[lo, j, off] for lo in range(2000, 16000, 500))
            for j in range(5, 9)
            for off in (-11, -12)
        }
        clock = json.loads((HERE / "clock_result.json").read_text())
        assert result == clock["test"]
        for cell in clock["cells"]:
            assert cell["hits"] == report["clock"]["cells"][f"{cell['jump']}/{cell['offset']}"]
    return report, rows


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    cmd = argparse.ArgumentParser()
    cmd.add_argument("--original-only", action="store_true")
    cmd.add_argument("--write", action="store_true")
    args = cmd.parse_args()
    summary, detail = inspect(not args.original_only)
    text = json.dumps(summary, indent=2)
    print(text)
    if args.write:
        (HERE / "audit.json").write_text(text + "\n")
        with (HERE / "primary_by_height.csv").open("w") as handle:
            writer = csv.DictWriter(handle, fieldnames=detail[0].keys())
            writer.writeheader()
            writer.writerows(sorted(detail, key=lambda r: r["height"]))
