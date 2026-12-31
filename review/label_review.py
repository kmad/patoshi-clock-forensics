"""Retrospective screen for four publicly questioned December 2009 labels.

The screen receives height, nonce, time, ExtraNonce and no attribution or
spending information. Labels and the four public examples enter evaluation.
"""

from pathlib import Path
import sys
import json

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from common import h, inner, W, t, e, core, L, lopp, data, pd, np
from plans import sample, replication_pool

CASES = [30150, 30169, 30178, 30250]


def screen(step_max):
    use = h[(27000 <= h) & (h <= 32255)]
    candidates = h[core]
    residual = 10 * t - 111 * e
    rows = []
    for i in use:
        prior = later = 0
        if core[i]:
            diff = e[candidates] - e[i]
            dist = residual[candidates] - residual[i]
            prior = np.count_nonzero(
                (candidates < i)
                & (diff <= -1)
                & (diff >= -step_max)
                & (dist >= -51010)
                & (dist <= -2990)
            )
            later = np.count_nonzero(
                (candidates > i)
                & (diff >= 1)
                & (diff <= step_max)
                & (dist >= 2990)
                & (dist <= 51010)
            )
        rows.append(
            dict(
                height=i,
                lane=inner[i] // W,
                counter=e[i],
                in_range=core[i],
                incoming=prior,
                outgoing=later,
                linked=bool(prior and later),
            )
        )
    return pd.DataFrame(rows)


def summarize():
    alt = pd.read_csv(data / "gpoet.csv")
    high = np.isin(h, alt.loc[alt.confidence == "high", "height"])
    output = {}
    for step in [1000, 80]:
        df = screen(step)
        result = {}
        for name, mask in [("Lopp", L), ("high", high), ("others", ~L)]:
            group = df.loc[mask[df.height]]
            lane = group.loc[group.in_range]
            result[name] = dict(
                n=len(group),
                out_of_range=len(group) - len(lane),
                no_prior=int((lane.incoming == 0).sum()),
                no_later=int((lane.outgoing == 0).sum()),
                lacking_either_in_range=int((~lane.linked).sum()),
                flagged=int((~group.linked).sum()),
            )
        output[step] = result
        if step == 1000:
            df["Lopp"] = L[df.height]
            df["other_high"] = high[df.height]
            df.to_csv(HERE / "local_links.csv", index=False)
            subset = df[df.height.isin(CASES)]
            assert subset.Lopp.all() and not subset.linked.any()
            output["cases"] = subset.to_dict(orient="records")
    # Direct checks on the in-range exception. Remove the two off-lane neighbors.
    i = 30169
    j = h[core & (h > i) & (e > e[i])][0]
    assert j == 30211

    def interval(x, y):
        return dict(
            start=int(x),
            end=int(y),
            jump=int(e[y] - e[x]),
            seconds=int(t[y] - t[x]),
            adjusted=float((10 * (t[y] - t[x]) - 111 * (e[y] - e[x])) / 10),
        )

    output["check"] = dict(
        first_later_rising=interval(i, j),
        preceding_lane_label=interval(30143, i),
        following_lane_label=interval(i, 30218),
        bypass=interval(30247, 30256),
    )
    chosen = sample()
    prior = lopp[np.searchsorted(lopp, chosen) - 1]
    output["in_pool"] = sorted(set(CASES).intersection(map(int, replication_pool())))
    output["in_sample_or_previous"] = sorted(
        set(CASES).intersection(map(int, np.r_[chosen, prior]))
    )
    assert output["in_sample_or_previous"] == []
    # A narrow diagonal contains other blocks too. Do not read it as one owner.
    k = (h >= 30150) & (h <= 30250) & ~L
    output["diagonal"] = dict(
        n=int(k.sum()), near=int(sum(k & (h - e >= 30055) & (h - e <= 30057)))
    )
    return output


if __name__ == "__main__":
    result = summarize()
    raw = json.dumps(result, indent=2)
    print(raw)
    (HERE / "label_review.json").write_text(raw + "\n")
