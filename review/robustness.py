"""Exploratory sensitivity checks on the original replay and timing data.

All subsets use the original, completed observations. GPoet and Lopp are
derived from overlapping public information. Neither is a ground truth set.
"""

from pathlib import Path
import sys
import json

from audit_replay import read_records, polynomial_test
from raw import ROOT, W

sys.path.insert(0, str(ROOT / "src"))
from common import data, out, lopp, h, n, e, t, u, lane, pd, np
from timing import epochs

HERE = Path(__file__).resolve().parent


def by_labels():
    alternative = pd.read_csv(data / "gpoet.csv")
    attributed = np.isin(h, alternative.loc[alternative.attributed, "height"])
    high = np.isin(h, alternative.loc[alternative.confidence == "high", "height"])
    cases = alternative.loc[
        alternative.height.isin([4124, 4758, 15481]),
        ["height", "tier", "confidence", "stability", "attributed"],
    ]
    assert all(cases.attributed) and all(cases.confidence == "high") and len(cases) == 3
    output = {"six_headers": cases.to_dict(orient="records")}
    for key in ["primary", "replication"]:
        records = read_records(out / (key + ".jsonl"))
        heights = np.array([z["height"] for z in (records[::3] if key == "primary" else records)])
        if key == "primary":
            x, y = (np.array([len(z["hits"]) for z in records[j::3]]) for j in [0, 1])
        else:
            x, y = (
                np.array([sum(k // W in group for k in z["hits"]) for z in records])
                for group in [(0, 2), (1, 3)]
            )
        prev = lopp[np.searchsorted(lopp, heights) - 1]
        subsets = {}
        for label, mask in [
            ("all", heights > 0),
            ("both_attributed", attributed[heights] & attributed[prev]),
            ("both_high", high[heights] & high[prev]),
            ("large_outer", u[heights] > 0.25),
        ]:
            subsets[label] = dict(
                n=int(mask.sum()),
                test=int(x[mask].sum()),
                control=int(y[mask].sum()),
                signflip=polynomial_test((y[mask] - x[mask]).tolist()),
            )
        bin_tests = {}
        for width in [100, 250, 500, 1000]:
            d = pd.Series(y - x).groupby(heights // width).sum()
            bin_tests[width] = dict(
                count=len(d),
                control_more=int(sum(d > 0)),
                test_more=int(sum(d < 0)),
                ties=int(sum(d == 0)),
                signflip=polynomial_test(d.tolist()),
            )
        output[key] = dict(subsets=subsets, grouped=bin_tests)
    return output


def two_predictors(y, r, g, block):
    # Fit the two predictors jointly with a separate intercept per height bin.
    # Use the ratio of the step coefficient to the residual-time coefficient
    # as a descriptive scale. Only bootstrap complete 500-height bins.
    frame = pd.DataFrame(dict(r=r, g=g, y=y))
    centered = frame - frame.groupby(block).transform("mean")
    X = centered[["r", "g"]].to_numpy()
    Y = centered.y.to_numpy()
    co = np.linalg.lstsq(X, Y, rcond=None)[0]
    rng = np.random.default_rng(123)
    xtx = np.stack([X[block == s].T @ X[block == s] for s in np.unique(block)])
    xty = np.stack([X[block == s].T @ Y[block == s] for s in np.unique(block)])
    w = rng.integers(0, len(xtx), (5000, len(xtx)))
    betas = np.linalg.solve(xtx[w].sum(1), xty[w].sum(1)[:, :, None]).squeeze()
    # Round for portability across BLAS implementations.
    return dict(
        n=len(y),
        clusters=len(xtx),
        seconds_slope=round(float(co[0]), 9),
        step_slope=round(float(co[1]), 9),
        equivalent_seconds=round(float(co[1] / co[0]), 3),
        ratio_bootstrap95=np.round(
            np.quantile(betas[:, 1] / betas[:, 0], [0.025, 0.975]), 3
        ).tolist(),
        nonpositive_denominators=int(sum(betas[:, 0] <= 0)),
    )


def scale():
    output = []
    for source, labels in [("Lopp", lopp), ("all_five_lanes", h[np.isin(lane, [0, 2, 3, 4, 5])])]:
        a, z = labels[:-1], labels[1:]
        steps = e[z] - e[a]
        seconds = t[z] - t[a]
        r = seconds - 11.1 * steps
        count = z - a - 1
        nonce = n[a + 1] / 1e6
        for lo, hi, U in epochs:
            allowed = (lo <= z) & (z <= hi) & (steps >= 1) & (steps <= 40)
            window = (r >= 299) & (r <= U + 1)
            for endpoint, Y, mask in [("count", count, count >= 0), ("nonce", nonce, count == 1)]:
                # Include the off-window check. There is no timing-based
                # selection in that version except an inherited era definition.
                for within in (True, False):
                    keep = allowed & mask & (window if within else True)
                    res = two_predictors(Y[keep], r[keep], steps[keep], (z[keep] - lo) // 500)
                    output.append(
                        dict(source=source, lo=lo, hi=hi, endpoint=endpoint, window=within, **res)
                    )
    return output


if __name__ == "__main__":
    result = dict(replay=by_labels(), peer_scale=scale())
    (HERE / "robustness.json").write_text(json.dumps(result, indent=2) + "\n")
    for row in result["peer_scale"]:
        print(
            row["source"],
            row["lo"],
            row["endpoint"],
            row["window"],
            row["equivalent_seconds"],
            row["ratio_bootstrap95"],
            row["nonpositive_denominators"],
        )
