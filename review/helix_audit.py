"""Header-time and counter audit of blocks 1400–1916, standard library only.

Works either in the full workspace or in the standalone evidence kit.
Independently counts the possible time-blind two-track assignments by
two-coloring a graph of incompatible pairs. No timestamp enters the graph.
"""

from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import csv
import json
import re
from statistics import median
from struct import unpack
from raw import ROOT, W, D1, chain_check, sha, counter

HERE = Path(__file__).resolve().parent
WORK = (2**256) / (D1 + 1)
END = 2532
FIRST = 1400
LAST = 1916


def take(f, n):
    b = f.read(n)
    assert len(b) == n
    return b


def size(f):
    a = take(f, 1)[0]
    return a if a < 253 else int.from_bytes(take(f, {253: 2, 254: 4, 255: 8}[a]), "little")


def skip_tx(f):
    take(f, 4)
    for _ in range(size(f)):
        take(f, 36)
        take(f, size(f))
        take(f, 4)
    for _ in range(size(f)):
        take(f, 8)
        take(f, size(f))
    take(f, 4)


def datasets():
    if (HERE / "helix.dat").exists():
        chain = (HERE / "chain.bin").read_bytes()
        raw = (HERE / "helix.dat").read_bytes()
        labels = json.loads((HERE / "labels.json").read_text())
        second = json.loads((HERE / "comparison.json").read_text())
    else:
        src = ROOT / "data"
        chain = (src / "headers.bin").read_bytes()[: 33334 * 80]
        assert (src / "long.bin").read_bytes()[: len(chain)] == chain
        raw = (src / "sample.dat").read_bytes()
        php = (src / "lopp.php").read_text()
        labels = list(map(int, re.search(r"\$patoshiBlocks = array\(([^)]+)\)", php)[1].split(",")))
        with (src / "gpoet.csv").open() as f:
            second = [
                int(r["height"])
                for r in csv.DictReader(f)
                if int(r["height"]) <= END and r["attributed"].lower() == "true"
            ]
    assert labels == sorted(set(labels))
    assert (
        sha256(json.dumps(labels, separators=(",", ":")).encode()).hexdigest()
        == "33c9927845ccd3016fb37bc2b860cfe7a3fea22522c67649d72c6dc50e9ae8e1"
    )
    chain_check(chain)
    file = BytesIO(raw)
    stamps = []
    extra = []
    inner = []
    single = []
    for i in range(END + 1):
        magic, length = unpack("<4sI", take(file, 8))
        assert magic == bytes.fromhex("f9beb4d9")
        body = take(file, length)
        header = body[:80]
        assert header == chain[i * 80 : i * 80 + 80]
        assert header[72:76] == bytes.fromhex("ffff001d")
        stamps.append(int.from_bytes(header[68:72], "little"))
        inner.append(int.from_bytes(header[-4:], "big"))
        f = BytesIO(body)
        f.seek(80)
        m = size(f)
        ids = []
        single.append(m == 1)
        for j in range(m):
            start = f.tell()
            skip_tx(f)
            tx = body[start : f.tell()]
            ids.append(sha(tx))
            if j == 0:
                extra.append(counter(tx) if i else 4)
        assert f.tell() == len(body)
        while len(ids) > 1:
            if len(ids) % 2:
                ids.append(ids[-1])
            ids = [sha(ids[j] + ids[j + 1]) for j in range(0, len(ids), 2)]
        assert ids == [header[36:68]]
    return chain, raw[: file.tell()], labels, second, stamps, extra, inner, single


def graph(q, extra):
    # Incompatible labels cannot reside on the same strictly rising path.
    # Conversely, a proper two-coloring is always such a pair of paths.
    adj = {i: [] for i in q}
    for k, j in enumerate(q):
        for i in q[:k]:
            if extra[i] >= extra[j]:
                adj[i].append(j)
                adj[j].append(i)
    color = {}
    component = {}
    num = 0
    for i in q:
        if i in color:
            continue
        num += 1
        stack = [i]
        color[i] = 0
        component[i] = num
        while stack:
            a = stack.pop()
            for b in adj[a]:
                if b in color:
                    assert color[a] != color[b] and component[b] == component[a]
                else:
                    color[b] = 1 - color[a]
                    component[b] = component[a]
                    stack.append(b)
    # Different components can flip independently. A forced link needs
    # equal-colored endpoints in one component, with every intervening
    # vertex forced onto the opposite color relative to the endpoints.
    forced = []
    for k, i in enumerate(q):
        for j in q[k + 1 :]:
            if component[j] != component[i]:
                break
            if color[j] == color[i]:
                forced.append((i, j))
                break
    assert sum(map(len, adj.values())) > 0
    return (
        dict(
            components=num,
            assignments=2 ** (num - 1),
            incompatible=sum(map(len, adj.values())) // 2,
            forced=len(forced),
        ),
        forced,
        color,
        component,
    )


def audit():
    chain, raw, labels, second, t, e, n, single = datasets()
    lset = set(labels)
    alt = set(second)
    ix = [i for i in labels if FIRST <= i <= LAST]
    assert (len(ix), ix[0], ix[-1]) == (458, 1400, 1915)
    a = labels.index(ix[0])
    b = labels.index(ix[-1]) + 1
    lead = labels[a - len(ix) : a]
    trail = labels[b : b + len(ix)]
    assert len(lead) == len(trail) == 458
    assert lead[0] == 800 and lead[-1] == 1386 and trail[0] == 1921 and trail[-1] == 2532

    def rate(x, y, k):
        return dict(
            start=x,
            end=y,
            seconds=t[y] - t[x],
            count=k,
            effective_mhs=WORK * k / (t[y] - t[x]) / 1e6,
        )

    def window(x, y):
        return rate(x, y, sum(x < i <= y for i in labels))

    def time(i):
        return datetime.fromtimestamp(t[i], timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    ref = dict(
        before=window(lead[0], lead[-1]),
        between_labels=window(ix[0], ix[-1]),
        after=window(trail[0], trail[-1]),
        bracketed=window(1399, 1916),
        named_headers=window(1400, 1916),
        inclusive_numerator=rate(1400, 1916, len(ix)),
        including_two_lulls=rate(1386, 1921, len(ix)),
        published_hours=99,
        implied_by_published=WORK * 458 / (99 * 3600 * 1e6),
    )
    # Two surrounding single-counter runs, delimited by the preceding
    # or following restart, without choosing them by fitted slope.
    before = [lead[-1]]
    for i in reversed(lead[:-1]):
        if e[i] >= e[before[0]]:
            break
        before.insert(0, i)
    after = [trail[0]]
    for i in trail[1:]:
        if e[i] <= e[after[-1]]:
            break
        after.append(i)

    def slope(row):
        x, y = row[0], row[-1]
        return dict(
            start=x,
            end=y,
            delta=e[y] - e[x],
            seconds=t[y] - t[x],
            per_hour=3600 * (e[y] - e[x]) / (t[y] - t[x]),
            per_height=(e[y] - e[x]) / (y - x),
        )

    assert all(t[i] < t[j] for i, j in zip(ix, ix[1:]))
    drops = [(i, j) for i, j in zip(ix, ix[1:]) if e[i] >= e[j]]
    first, last = drops[0], drops[-1]
    starts = [i for i in ix if i <= first[1]]
    ends = [i for i in ix if i >= last[0]]
    low = min(e[i] for i in ends) - max(e[i] for i in starts)
    high = max(e[i] for i in ends) - min(e[i] for i in starts)
    bounds = dict(
        before=slope(before),
        after=slope(after),
        start_options=starts,
        end_options=ends,
        increments=[low, high],
        per_height=[low / (ends[-1] - starts[0]), high / (ends[0] - starts[-1])],
        per_hour=[
            3600 * low / (t[ends[-1]] - t[starts[0]]),
            3600 * high / (t[ends[0]] - t[starts[-1]]),
        ],
    )
    summary, forced, color, component = graph(ix, e)
    pairs = []
    for i, j in forced:
        s = t[j] - t[i]
        D = e[j] - e[i]
        pairs.append(
            dict(
                start=i,
                end=j,
                seconds=s,
                jump=D,
                corrected=(10 * s - 111 * D) / 10,
                eligible_replay=bool(2 <= D <= 40 and single[j] and t[j] - t[j - 1] >= 60),
            )
        )
    summary["raw_in_window"] = sum(299 <= z["seconds"] <= 1501 for z in pairs)
    summary["corrected_in_window"] = sum(299 <= z["corrected"] <= 1501 for z in pairs)
    summary["eligible_replay"] = sum(z["eligible_replay"] for z in pairs)
    if not (HERE / "chain.bin").is_file():
        with (ROOT / "results" / "helix_links.csv").open() as handle:
            observed = {
                (int(z["from"]), int(z["to"]))
                for z in csv.DictReader(handle)
                if z["forced"] == "True"
            }
        assert set(forced).issubset(observed) and len(observed) == 401
    # Robust calendar check using only unlabelled timestamps and changes
    # in the cumulative label count. Theil–Sen point estimate, no iid CI.
    others = [i for i in range(1399, 1917) if i not in lset]
    ranks = {i: sum(j < i for j in ix) for i in others}
    rates = [
        (t[j] - t[i]) / (ranks[j] - ranks[i]) for i in others for j in others if ranks[j] > ranks[i]
    ]
    slope_sec = median(rates)
    other_clock = dict(
        n=len(others),
        pairwise_slopes=len(rates),
        median_seconds=slope_sec,
        effective_mhs=WORK / slope_sec / 1e6,
    )
    counts = []
    for x, y in [(lead[0], lead[-1]), (1399, 1916), (trail[0], trail[-1])]:
        span = t[y] - t[x]
        for name, keep in [
            ("Lopp", lambda i: i in lset),
            ("GPoet", lambda i: i in alt),
            ("five_ranges", lambda i: n[i] // W in (0, 2, 3, 4, 5)),
            ("other_ranges", lambda i: n[i] // W not in (0, 2, 3, 4, 5)),
            ("upper_half_outer_nonce", lambda i: bool(n[i] & 128)),
        ]:
            c = sum(keep(i) for i in range(x + 1, y + 1))
            counts.append(dict(group=name, start=x, end=y, n=c, per_day=86400 * c / span))
    table = {
        i: dict(
            timestamp=t[i],
            utc=time(i),
            counter=e[i],
            labelled=i in lset,
            hash=sha(chain[80 * i : 80 * (i + 1)])[::-1].hex(),
        )
        for i in sorted(set([800, 1300, 1386, 1399, 1916, 1921, 2126, 2532] + starts + ends))
    }
    result = dict(
        boundaries=table,
        windows=ref,
        slope_bounds=bounds,
        time_blind=summary,
        other_clock=other_clock,
        sensitivity=counts,
    )
    return result, pairs


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    report, pairs = audit()
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in ("boundaries", "sensitivity")}, indent=2
        )
    )
    if not (HERE / "chain.bin").is_file():
        (HERE / "helix_audit.json").write_text(json.dumps(report, indent=2) + "\n")
        with (HERE / "helix_time_blind.csv").open("w") as fd:
            writer = csv.DictWriter(fd, fieldnames=pairs[0])
            writer.writeheader()
            writer.writerows(pairs)
