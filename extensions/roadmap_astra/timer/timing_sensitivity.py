"""Offline stress tests on completed aggregate count files. No replay or hashing.

From .:
../harvey-labs/.venv/bin/python -B -S extensions/roadmap_astra/timer/timing_sensitivity.py
Add --check to verify the existing JSON rather than write it.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import itertools
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REV = ROOT / "review"


def read(path):
    with (gzip.open(path, "rt") if path.suffix == ".gz" else path.open()) as f:
        return list(csv.DictReader(f))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def fraction(tail, total):
    return {"tail": tail, "total": total, "p": tail/total}


def convolve(mass, options):
    out = Counter()
    for d, weight in mass.items():
        for x, q in options.items():
            out[d+x] += weight*q
    return out


def randtest(parts, observed):
    """Integer convolution. One-sided upper tail, ties included."""
    mass = Counter({0: 1})
    for options in parts:
        mass = convolve(mass, options)
    check(observed in mass, "Infeasible test statistic")
    return {"stat": observed, **fraction(sum(n for v, n in mass.items() if v >= observed),
                                          sum(mass.values()))}


def flip(scores):
    scores = list(scores)
    useful = [x for x in scores if x]
    return dict(clusters=len(scores), informative=len(useful),
                positive=sum(x > 0 for x in scores), negative=sum(x < 0 for x in scores),
                **randtest((Counter([-x, x]) for x in useful), sum(scores)))


def gamma_sensitivity(scores, alpha=0.05):
    """Odds bound on independent signs conditional on absolute magnitudes.

    Under independent signs with odds of a positive sign at most Gamma, the
    maximum tail is attained at Gamma/(1+Gamma) for every sign. This is an
    explanatory tipping point, not an estimate of dependence or an adjustment.
    """
    vals = [abs(x) for x in scores if x]
    observed = sum(scores)
    def calc(g):
        p = g/(1+g)
        mass = Counter({0: 1.0})
        for x in vals:
            mass = convolve(mass, {x: p, -x: 1-p})
        return sum(v for k, v in mass.items() if k >= observed)
    if calc(1) >= alpha:
        return 1.0
    lo, hi = 1.0, 2.0
    while calc(hi) < alpha:
        hi *= 2
    for _ in range(45):
        mid = (lo+hi)/2
        if calc(mid) >= alpha:
            hi = mid
        else:
            lo = mid
    return round(hi, 6)


def grouped(groups, drop=True):
    scores = list(groups.values())
    out = flip(scores)
    out["gamma_for_p_0.05"] = gamma_sensitivity(scores)
    if drop:
        options = [(flip(scores[:i]+scores[i+1:])["p"], str(k)) for i, k in enumerate(groups)]
        p, key = max(options)
        out["worst_omit_one"] = {"p": p, "omitted": key}
    return out


def aggregate(values, group):
    groups = Counter()
    for k, v in values.items():
        groups[group(k)] += v
    return groups


def phases(values, width):
    # Disjoint bins of fixed width. Every possible integer origin; a bound
    # over alignments, not a search for a more favorable partition.
    out = []
    for phase in range(width):
        groups = aggregate(values, lambda h: (h-phase)//width)
        out.append((flip(groups.values())["p"], phase, len(groups)))
    p, phase, n = max(out)
    return {"origins": width, "min_p": min(out)[0], "max_p": p, "worst_phase": phase,
            "clusters_at_worst": n}


def union_components(endpoints):
    """Merge all linked records transitively by reused block, including parents."""
    parent = {}
    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for h, used in endpoints.items():
        for block in used:
            a, b = find(h), find(block)
            parent[max(a, b)] = min(a, b)
    return {h: find(h) for h in endpoints}


def read_data():
    stamps, extra, ntx = {}, {}, {}
    for row in read(ROOT/"data/blocks_0_70000.csv"):
        h = int(row["height"])
        if h <= 16000:
            stamps[h], extra[h], ntx[h] = int(row["time"]), int(row["extranonce"]), int(row["ntx"])
    master = read(ROOT/"extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz")
    run_id = {int(r["height"]): int(r["run_id"]) for r in master if r["label"] in ("PATOSHI_HIGH", "PATOSHI_MED")}
    pre = read(REV/"primary_by_height.csv")
    primary = {int(r["height"]): (int(r["minus11"]), int(r["plus11"])) for r in pre}
    check(len(pre) == len(primary) == 256 and [sum(t) for t in zip(*primary.values())] == [11, 46],
          "Primary counts")
    twin = read(REV/"twin_blocks.csv")
    helix = {int(r["height"]): (int(r["early"]), int(r["control"])) for r in twin}
    check(len(twin) == len(helix) == 267 and [sum(t) for t in zip(*helix.values())] == [9, 52],
          "Expected full twin study")
    markers = {int(r["height"]): (int(r["start"]), int(r["component"]), int(r["jump"])) for r in twin}
    check(all(extra[h]-extra[a] == j for h, (a, comp, j) in markers.items()), "Helix rises")
    raw = read(REV/"clock_blocks.csv")
    plan = read(REV/"clock_plan.csv")
    key = lambda r: tuple(int(r[x]) for x in ("height", "stratum", "jump", "offset"))
    check(len(raw) == len(plan) == len(set(map(key, plan))) == 448
          and list(map(key, raw)) == list(map(key, plan)), "Clock rows/plan")
    clock = defaultdict(dict)
    for r in raw:
        h, s, j, off = key(r)
        check(h//500 == s//500 and j == extra[h]-extra[h-1] and ntx[h] == ntx[h-1] == 1, "Plan covariates")
        clock[h][off] = int(r["hits"])
    clock = {h: (extra[h]-extra[h-1], y[-11], y[-12]) for h, y in clock.items()}
    check(len(clock) == 224 and not set(primary) & set(clock) and
          sum(x+y for j, x, y in clock.values()) == 45, "Clock sample")
    check(Counter((h//500, row[0]) for h, row in clock.items()) ==
          Counter({(b, j): 2 for b in range(4, 32) for j in range(5, 9)}), "Cell sizes")
    return stamps, run_id, primary, helix, markers, clock


def paired_stress(samples, endpoints, stamps, extra_sets):
    components = union_components(endpoints)
    allgroups = {"record": lambda h: h, "shared_block": components.get,
                 "utc_day": lambda h: stamps[h]//86400, **extra_sets}
    out = {}
    for occupied in (False, True):
        vals = {h: (int(y > 0)-int(x > 0) if occupied else y-x)
                for h, (x, y) in samples.items()}
        result = {name: grouped(aggregate(vals, group)) for name, group in allgroups.items()}
        result["signed_margins"] = [sum(row[j] > 0 if occupied else row[j]
                                        for row in samples.values()) for j in (0, 1)]
        out["occupied" if occupied else "counts"] = result
    return out


def clock_groups(rows, occupied=False, arm="both"):
    by = defaultdict(lambda: [0, 0, 0, 0])
    for h, (j, x, y) in rows.items():
        if occupied:
            x, y = int(x > 0), int(y > 0)
        # A positive interaction means MORE -11 counts in the middle and
        # FEWER -12 counts in the middle. Score each arm in that direction.
        by[h//500][j-5] += (x if arm != "-12" else 0) - (y if arm != "-11" else 0)
    return dict(sorted(by.items()))


def balanced_test(groups):
    """Replicate the planned six-way split in each complete 500-height stratum."""
    parts, obs = [], 0
    for x in groups.values():
        obs += x[1] + x[2] - x[0] - x[3]
        parts.append(Counter(2*sum(sub)-sum(x) for sub in itertools.combinations(x, 2)))
    return randtest(parts, obs)


def contrast_stress(clock, occupied):
    out = {}
    for arm in ("both", "-11", "-12"):
        by = clock_groups(clock, occupied, arm)
        cells = [sum(col) for col in zip(*by.values())]
        left = [x[1]-x[0] for x in by.values()]    # 6 relative to 5
        right = [x[2]-x[3] for x in by.values()]   # 7 relative to 8
        total = {b: a+c for b, a, c in zip(by, left, right)}
        case = {"oriented_totals_5_6_7_8": cells, "six_way": balanced_test(by),
                "bin_signs": grouped(total), "j6_vs_5": flip(left), "j7_vs_8": flip(right),
                "pair_swaps_independent": flip(left + right)}
        case["p_both_shoulders_IUT"] = max(case[k]["p"] for k in ("j6_vs_5", "j7_vs_8"))
        if arm == "both":
            case["phase_of_bins"] = {str(w*500): phases(total, w) for w in (2, 3, 4, 7)}
            case["omit_bins"] = worst_omissions(by)
            case["halves"] = {str(lo*500): balanced_test({b: x for b, x in by.items() if lo<=b<lo+14})
                              for lo in (4, 18)}
            case["by_stratum"] = {str(k*500): v for k, v in by.items()}
        out[arm] = case
    out["p_both_arms_IUT"] = max(out[k]["six_way"]["p"] for k in ("-11", "-12"))
    return out


def worst_omissions(by):
    # Deletion fragility, not a calibrated search. Enumerate all 1/2/3-bin
    # deletions. Equal ordered cell arrays can share the same exact test.
    out = {}
    for k in (1, 2, 3):
        worst = (-1, ())
        cache = {}
        for subset in itertools.combinations(by, k):
            key = tuple(sorted(tuple(by[b]) for b in subset))
            if key not in cache:
                keep = {b: v for b, v in by.items() if b not in subset}
                cache[key] = balanced_test(keep)["p"]
            worst = max(worst, (cache[key], subset))
        out[k] = {"n_searched": math.comb(len(by), k), "max_p": worst[0],
                  "example_at_max": [b*500 for b in worst[1]]}
    return out



def conditional_contrast(clock, grouping, occupied=True, discordant=False):
    """Permute the middle label with fixed counts within each group of records.

    discordant=True keeps only one-offset outcomes, scoring 1 for -11
    only. This is an exact stratified Fisher test. Otherwise use the signed
    difference within each height and exact fixed-margin label permutation.
    The units here are individual heights, unlike the planned cell swaps.
    """
    rows = defaultdict(list)
    for h, (j, x, y) in clock.items():
        if discordant and bool(x) == bool(y):
            continue
        value = int(x > 0) if discordant else (int(x>0)-int(y>0) if occupied else x-y)
        rows[grouping(h)].append((value, j in (6, 7)))
    obs = 0
    parts = []
    informative = 0
    for pairs in rows.values():
        n = sum(y for x, y in pairs)
        obs += sum(x for x, y in pairs if y)
        counts = Counter(x for x, y in pairs)
        mass = Counter({(0, 0): 1})
        for x, m in counts.items():
            nxt = Counter()
            for (k, score), w in mass.items():
                for j in range(min(n-k, m)+1):
                    nxt[(k+j, score+j*x)] += w*math.comb(m, j)
            mass = nxt
        options = {v:w for (k,v), w in mass.items() if k == n}
        check(sum(options.values()) == math.comb(len(pairs), n), "Margin check")
        informative += len(options)>1
        parts.append(options)
    return dict(heights=sum(len(p) for p in rows.values()), groups=len(rows),
                informative_groups=informative, **randtest(parts, obs))


def overlap_diagnostics(primary, clock):
    ext = {h for h in clock if h-1 in primary or h+1 in primary}
    internal = {h for h in clock if h-1 in clock or h+1 in clock}
    results = {}
    for name, drop in {"external": ext, "internal": internal, "any": ext|internal}.items():
        kept = {h:v for h, v in clock.items() if h not in drop}
        bins = {h//500 for h in drop}
        whole = {h:v for h, v in kept.items() if h//500 not in bins}
        # Within each stratum, retain the first available observation for
        # each jump in the original frozen draw order if a cell has shrunk.
        sets = defaultdict(list)
        for h, (j, x, y) in kept.items():
            sets[(h//500, j)].append(h)
        balanced = {}
        for b in range(4, 32):
            n = min(len(sets[(b, j)]) for j in range(5, 9))
            for j in range(5, 9):
                for h in sets[(b, j)][:n]:
                    balanced[h] = kept[h]
        def complete(x):
            return {"n": len(x), "counts": balanced_test(clock_groups(x)),
                    "occupied": balanced_test(clock_groups(x, True))}
        results[name] = {
            "dropped": sorted(drop), "bins_affected": sorted(500*b for b in bins),
            "omit_whole_bins": complete(whole),
            "balance_in_frozen_order": complete(balanced),
            "record_swaps_after_dropping_only_affected": {
                "counts": conditional_contrast(kept, lambda h: h//500, False),
                "occupied": conditional_contrast(kept, lambda h: h//500)}}
    return results


def chronology(scores):
    """Test nonstationarity of stratum contrasts, with and without a time scan.

    Treating 28 scores as an exchangeable multiset, count all assignments
    to chronological positions. The abs-CUSUM is multiplied by n so no
    rounding is needed. The midpoint test uses exact subset counts.
    """
    from functools import lru_cache
    n, total = len(scores), sum(scores)
    m = n//2
    gap = abs(2*sum(scores[:m])-total)
    mass = Counter({(0, 0): 1})
    for x in scores:
        new = mass.copy()
        for (k,v), count in mass.items():
            if k < m:
                new[(k+1, v+x)] += count
        mass = new
    mid = fraction(sum(c for (k,v), c in mass.items() if k == m and abs(2*v-total) >= gap),
                   math.comb(n, m))
    z = [abs(n*sum(scores[:k])-k*total) for k in range(1,n)]
    max_gap = max(z)
    values, counts = zip(*sorted(Counter(scores).items()))
    @lru_cache(None)
    def safe(left):
        # Labelled permutations never touching or exceeding observed bridge.
        k = n-sum(left)
        if k == n:
            return 1
        if k and abs(n*(total - sum(v*c for v,c in zip(values, left))) - k*total) >= max_gap:
            return 0
        return sum(c*safe(left[:j]+(c-1,)+left[j+1:]) for j,c in enumerate(left) if c)
    return {"half_totals": [sum(scores[:m]),sum(scores[m:])], "midpoint_abs": mid,
            "maximum_absolute_bridge_scaled": max_gap, "argmax_after_bins": [i+1 for i,v in enumerate(z) if v==max_gap],
            "max_cusum_two_sided": fraction(math.factorial(n)-safe(counts), math.factorial(n))}


def phase_controls(clock, stamps, run_id):
    end = {int(r["height"]): int(r["extranonce"]) for r in read(ROOT/"data/blocks_0_70000.csv")
           if int(r["height"]) < 16000}
    groups = {"overall": lambda h: 0, "500": lambda h: h//500,
              "utc_day": lambda h: stamps[h]//86400, "grogan_run": lambda h: run_id.get(h),
              "absolute_E": lambda h: end[h], "run_E_mod10": lambda h: (run_id.get(h), end[h]%10)}
    for k in (8,9,10,11,12,13,14):
        groups[f"E_mod{k}"] = lambda h, k=k: end[h]%k
        groups[f"bin_E_mod{k}"] = lambda h, k=k: (h//500,end[h]%k)
        groups[f"bin2000_E_mod{k}"] = lambda h, k=k: (h//2000,end[h]%k)
    rows = {}
    for name, grouping in groups.items():
        rows[name] = {"occupied": conditional_contrast(clock, grouping),
                      "counts": conditional_contrast(clock, grouping, False),
                      "discordant": conditional_contrast(clock, grouping, True, True)}
    cases = [{"height":h,"jump":j,"end_E":end[h],"E_mod10":end[h]%10,"hits":x}
             for h,(j,x,y) in clock.items() if x]
    return {"minus11_nonempty":cases, "stratified":rows,
            "assumptions": "Within each listed grouping, individual middle and outside labels exchangeable at fixed margins. Unlike the protocol this changes the permutation unit. The discordance-only statistic compares directions within informative heights. Lack of mixed groups means no power, not support for a null."}


def date_phases(samples, stamps):
    # The grouping for floor((time-origin)/86400) changes only at these boundaries.
    origins = {0} | {(stamps[h]%86400+1)%86400 for h in samples}
    ans = []
    scores = {h:y-x for h,(x,y) in samples.items()}
    for phase in sorted(origins):
        groups = aggregate(scores, lambda h:(stamps[h]-phase)//86400)
        item = flip(groups.values())
        ans.append((item["p"], phase, item["informative"]))
    return {"distinct_boundaries":len(ans), "min_p":min(ans)[0], "max_p":max(ans)[0],
            "worst_origin_seconds":max(ans)[1], "informative_at_worst":max(ans)[2]}


def results():
    stamps, run_id, primary, helix, markers, clock = read_data()
    p_edges = {h:(h-1,h) for h in primary}
    t_edges = {h:(h-1,markers[h][0],h) for h in helix}
    t_all = {h:(*v,-markers[h][1]) for h,v in t_edges.items()}
    joint = union_components(t_all)
    runs = lambda h:run_id.get(h, -1)
    p = paired_stress(primary, p_edges, stamps, {"grogan_end_run":runs})
    t = paired_stress(helix, t_edges, stamps,
                      {"component":lambda h: markers[h][1], "component_plus_shared_block":joint.get})
    p["utc_boundary_seconds"] = date_phases(primary, stamps)
    t["utc_boundary_seconds"] = date_phases(helix, stamps)
    check(p["counts"]["record"]["tail"] == 1921121770 and
          t["counts"]["record"]["tail"] == 10362515, "Paired baseline mismatched")
    c = {}
    for k, o in [("counts", False), ("occupied", True)]:
        c[k] = contrast_stress(clock, o)
        by = c[k]["both"]["by_stratum"]
        c[k]["chronology"] = chronology([x[1]+x[2]-x[0]-x[3] for x in by.values()])
    check(c["counts"]["both"]["six_way"]["tail"] == 13150242155745049536,
          "Clock baseline mismatched")
    c["overlap"] = overlap_diagnostics(primary, clock)
    c["phase"] = phase_controls(clock, stamps, run_id)
    return {
        "scope": "Retrospective robustness on three completed historical count tables. No new observations or replay. Exact one-sided tails conditional on specified exchangeability, except two-sided chronological contrasts. Sensitivities are not additional independent discoveries.",
        "paired_primary":p,"paired_helix":t,"clock":c,
        "cluster_notes": "Sign reversals act on whole sums. The shared-block bound merges any common link start, chain parent or endpoint, including transitive overlap. The joint helix bound additionally merges any common incompatibility component. Date grouping uses end timestamps. Gamma is the independent-sign odds asymmetry at which nominal p reaches .05.",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    doc = results()
    out = HERE / "results.json"
    raw = (json.dumps(doc, indent=2, allow_nan=False)+"\n").encode()
    if args.check:
        check(out.read_bytes()==raw, "Regeneration differs")
    else:
        check(not out.is_symlink(), "Unexpected output symlink")
        out.write_bytes(raw)
    print("Verified" if args.check else "Wrote", out.name, len(raw), "bytes")

