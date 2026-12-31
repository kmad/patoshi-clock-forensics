"""Verify the December 2009 path from Bitcoin bytes, with no mining labels as input.

Use the installed data or the standalone kit. Python standard library only.
The two endpoints and period were selected in retrospect.
"""

from pathlib import Path
from datetime import datetime, timezone
from io import BytesIO
from struct import unpack
import csv
import json

from raw import ROOT, W, sha, counter, chain_check
from helix_audit import take, size, skip_tx

HERE = Path(__file__).resolve().parent
START = 30129
STOP = 30256
LEFT = 30143
RIGHT = 30218
PACK = (HERE / "december.dat").is_file()


def window_bytes():
    if PACK:
        return (HERE / "december.dat").read_bytes()
    raw = (ROOT / "data/sample.dat").read_bytes()
    p = 0
    for i in range(STOP + 1):
        if i == START:
            first = p
        magic, n = unpack("<4sI", raw[p : p + 8])
        assert magic == bytes.fromhex("f9beb4d9")
        p += 8 + n
    return raw[first:p]


def data():
    chain = (
        (HERE / "chain.bin").read_bytes()
        if PACK
        else (ROOT / "data/headers.bin").read_bytes()[: 33334 * 80]
    )
    chain_check(chain)
    blocks = BytesIO(window_bytes())
    records = {}
    for i in range(START, STOP + 1):
        magic, n = unpack("<4sI", take(blocks, 8))
        assert magic == bytes.fromhex("f9beb4d9")
        stream = BytesIO(take(blocks, n))
        header = take(stream, 80)
        assert header == chain[i * 80 : i * 80 + 80]
        count = size(stream)
        txids = []
        for k in range(count):
            start = stream.tell()
            skip_tx(stream)
            tx = stream.getvalue()[start : stream.tell()]
            txids.append(sha(tx))
            if k == 0:
                E = counter(tx)
        assert stream.tell() == n
        while len(txids) > 1:
            if len(txids) % 2:
                txids.append(txids[-1])
            txids = [sha(a + b) for a, b in zip(txids[::2], txids[1::2])]
        assert txids == [header[36:68]]
        stamp = int.from_bytes(header[68:72], "little")
        records[i] = dict(
            height=i,
            time=stamp,
            utc=datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            extra=E,
            lane=int.from_bytes(header[-4:], "big") // W,
            ordinary=int.from_bytes(header[-4:], "little"),
            hash=sha(header)[::-1].hex(),
        )
    assert not blocks.read(1)
    return records


def increasing_candidates(r, lo=LEFT, hi=RIGHT):
    nodes = [i for i in r if lo <= i <= hi and r[i]["lane"] in (0, 2)]
    assert nodes[0] == lo and nodes[-1] == hi
    paths = [(lo,)]
    for j in nodes[1:]:
        paths.extend([p + (j,) for p in paths if r[p[-1]]["extra"] < r[j]["extra"]])
    return nodes, [p for p in paths if p[-1] == hi]


def links(r, p):
    return [(r[j]["time"] - r[i]["time"], r[j]["extra"] - r[i]["extra"]) for i, j in zip(p, p[1:])]


def in_band(r, p, coeff10=111, tolerance=1):
    return all(
        (300 - tolerance) * 10 <= 10 * t - coeff10 * e <= (5100 + tolerance) * 10
        for t, e in links(r, p)
    )


def summarize(paths):
    if not paths:
        return dict(count=0, maximum=0, longest=0, forced=[])
    largest = max(map(len, paths))
    return dict(
        count=len(paths),
        maximum=largest,
        longest=sum(len(p) == largest for p in paths),
        forced=sorted(set.intersection(*map(set, paths))),
    )


def inspect():
    r = data()
    nodes, paths = increasing_candidates(r)
    band = [p for p in paths if in_band(r, p)]
    blind = max(paths, key=lambda p: (sum(r[i]["ordinary"] * 5 >= 2**32 for i in p), len(p)))
    score = lambda p: (sum(r[i]["ordinary"] * 5 >= 2**32 for i in p), len(p))
    assert sum(score(p) == score(blind) for p in paths) == 1
    assert len(blind) == 13 and in_band(r, blind)
    best = [p for p in band if len(p) == max(map(len, band))]
    assert best == [blind]
    other = [p for p in paths if len(p) == 13 and p != blind]
    assert len(other) == 1
    assert set(other[0]) - set(blind) == {30167} and set(blind) - set(other[0]) == {30177}
    assert not any(30169 in p for p in band)

    def edge(i, j):
        secs, step = links(r, (i, j))[0]
        return dict(start=i, end=j, seconds=secs, step=step, adjusted=(secs * 10 - 111 * step) / 10)

    records = [edge(i, j) for i, j in zip(blind, blind[1:])]
    sensitivity = {
        f"{k / 10:.1f}/{t}": summarize([p for p in paths if in_band(r, p, k, t)])
        for k in (0, 100, 110, 111, 112, 120)
        for t in (0, 1, 5, 30)
    }
    result = dict(
        nodes=len(nodes),
        rising=summarize(paths),
        timed=summarize(band),
        blind_score=score(blind),
        candidate=blind,
        other_longest=other[0],
        other_decisive_edge=edge(30166, 30167),
        selected_decisive_edge=edge(30166, 30177),
        bypass=edge(30247, 30256),
        all_links=records,
        sensitivity=sensitivity,
    )
    return result, r


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    result, r = inspect()
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("all_links", "sensitivity")}, indent=2
        )
    )
    if not PACK:
        (HERE / "december.json").write_text(json.dumps(result, indent=2) + "\n")
        with (HERE / "december_blocks.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=[*r[START].keys(), "candidate"])
            w.writeheader()
            for i, row in r.items():
                w.writerow(dict(**row, candidate=i in result["candidate"]))
