"""Apply the existing late-chain algorithm to a questioned 2009 segment.

The grid reuses all 36 parameter choices. All results are retrospective.
"""

from pathlib import Path
import sys
from itertools import product
from collections import Counter
import json

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from common import h, lopp, L, lane, u, e, t, pd, np, data
from extension import paths
from blocks import archive
from december import inspect, LEFT, RIGHT
from label_review import CASES


def audit():
    results, raw = inspect()
    window = set(results["candidate"][1:-1])
    assert len(window) == 11 and not window.intersection(lopp)
    for i, z in raw.items():
        assert (t[i], e[i], lane[i]) == (z["time"], z["extra"], z["lane"])
    other = (
        pd.read_csv(data / "gpoet.csv")
        .set_index("height")
        .confidence.reindex(h)
        .fillna("-")
        .to_numpy()
    )
    _, txs = archive()
    spent = {
        txs[prev].height: x.height for x in txs.values() for prev, v in x.ins if not txs[prev].pos
    }
    lo, hi = 27000, 32255
    frame = set(map(int, lopp[(lopp >= lo) & (lopp <= hi)]))
    bins = []
    issues = {}
    hit_counts = Counter()
    picked = {}
    for timed in (False, True):
        for frac, span, top in product([0.15, 0.20, 0.25, 0.30], [40, 60, 80], [1000, 1500, 2000]):
            route = paths(lo, hi, frac=frac, span=span, top=top, timed=timed)
            found = set(map(int, np.concatenate(route)))
            hit_counts.update(found)
            local = {i for i in found if LEFT < i < RIGHT}
            bins.append(
                dict(
                    timed=timed,
                    frac=frac,
                    span=span,
                    step_limit=top,
                    candidates=len(found),
                    outside_list=len(found - frame),
                    original_missed=len(frame - found),
                    questionable=len(found.intersection(CASES)),
                    of_eleven=len(window & found),
                    exact_local=int(local == window and LEFT in found and RIGHT in found),
                )
            )
            if (frac, span, top) == (0.20, 60, 1500):
                name = "timed" if timed else "blind"
                picked[name] = found
                add = found - frame
                issues[name] = dict(
                    n=len(found),
                    intersection=len(frame & found),
                    added=sorted(add),
                    omitted=sorted(frame - found),
                    added_spent_59571=sorted(add.intersection(spent)),
                    comparison_labels=dict(Counter(other[sorted(add)])),
                )
                assert local == window and not set(CASES).intersection(found)
    grid = pd.DataFrame(bins)
    grid.to_csv(HERE / "december_sensitivity.csv", index=False)
    delta = sorted(
        frame.symmetric_difference(picked["blind"]) | frame.symmetric_difference(picked["timed"])
    )
    pd.DataFrame(
        [
            dict(
                height=i,
                counter=e[i],
                lane=lane[i],
                outer_fraction=u[i],
                Lopp=L[i],
                blind=i in picked["blind"],
                timed=i in picked["timed"],
                gpoet=other[i],
                selections_72=hit_counts[i],
                spend_height_through_59571=spent.get(i, ""),
            )
            for i in delta
        ]
    ).to_csv(HERE / "december_differences.csv", index=False)
    checks = dict(
        n=len(frame),
        choices=len(bins),
        local_exact=int(grid.exact_local.sum()),
        missed_cases=int((grid.questionable == 0).sum()),
        example_spends_59571=sorted(window.intersection(spent)),
        added_common=sorted((picked["blind"] & picked["timed"]) - frame),
        main=issues,
        min_support=min(hit_counts[i] for i in window),
        max_support=max(hit_counts[i] for i in window),
    )
    (HERE / "path_checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    print(json.dumps({k: v for k, v in checks.items() if k != "main"}, indent=2))


if __name__ == "__main__":
    audit()
