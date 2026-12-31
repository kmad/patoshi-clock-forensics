"""(b) Why do equivalent lanes fall below 2 after height 26,919?

1. Recompute review/ledger.py's calibration under Lopp and Grogan labels.
2. Bound the effect of peer interrupts (one extra ExtraNonce per new parent).
3. Estimate the number of lane-mining blocks from nonce lanes alone (no labels).
"""

import json, math
import numpy as np
import pandas as pd
from scipy import stats
from load import HERE, ROOT, h, t, e, d, lane, lopp, W

BINS = [(2000, 16563, 5), (16564, 18015, 5), (18033, 21308, 4), (26919, 32255, 2)] + [
    (a, min(a + 2015, 49973), 2) for a in range(32256, 49974, 2016)
]


def hazard(first):
    v = int(d.bits.iat[first], 16)
    target = (v & 0x7FFFFF) << (8 * ((v >> 24) - 3))
    return -W * math.log1p(-(target + 1) / 2**256)


def lanes_from_mean(mean, first):
    return -math.log1p(-1 / mean) / hazard(first)


def truncated_mean(x, factor=6):
    """Geometric mean parameter fitted only to steps <= factor*mean: robust to stray jumps."""
    cap = int(factor * x.mean())
    y = x[x <= cap]
    lo, hi = 1e-6, 1.0
    for _ in range(80):
        q = (lo + hi) / 2
        r = (1 - q) ** cap
        lo, hi = (q, hi) if 1 / q - cap * r / (1 - r) > y.mean() else (lo, q)
    return 1 / q


def links(ids, run=None):
    a, b = ids[:-1], ids[1:]
    keep = e[b] > e[a]
    if run is not None:
        keep &= run[:-1] == run[1:]
    return a[keep], b[keep]


def calibrate(ab, lo, hi):
    a, b = ab
    m = (a >= lo) & (b <= hi)
    a, b = a[m], b[m]
    step = e[b] - e[a]
    return a, b, step


def main():
    g = pd.read_csv(
        ROOT / 'extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz',
        usecols=['height', 'label', 'run_id'],
    ).sort_values('height')
    sets = {'lopp': links(lopp)}
    for name, labels in [
        ('grogan_high', ['PATOSHI_HIGH']),
        ('grogan_high_med', ['PATOSHI_HIGH', 'PATOSHI_MED']),
    ]:
        s = g[g.label.isin(labels)]
        sets[name] = links(s.height.to_numpy())
        sets[name + '_within_run'] = links(s.height.to_numpy(), s.run_id.to_numpy())
    labelsets = {
        'lopp': lopp,
        'grogan_high': g[g.label == 'PATOSHI_HIGH'].height.to_numpy(),
        'grogan_high_med': g[g.label.isin(['PATOSHI_HIGH', 'PATOSHI_MED'])].height.to_numpy(),
    }
    published = pd.read_csv(ROOT / 'review/counter_calibration.csv')
    rows = []
    for lo, hi, k in BINS:
        row = dict(lo=lo, hi=hi, lanes=k)
        for name, ab in sets.items():
            a, b, step = calibrate(ab, lo, hi)
            row[name] = lanes_from_mean(step.mean(), a.min())
            row[name + '_links'] = len(a)
        a, b, step = calibrate(sets['lopp'], lo, hi)
        first, last = a.min(), b.max()
        q = -math.expm1(-k * hazard(first))
        v = int(d.bits.iat[first], 16)
        row['difficulty'] = (0xFFFF << 208) / ((v & 0x7FFFFF) << (8 * ((v >> 24) - 3)))
        row['mean_step'] = float(step.mean())
        row['lanes_truncated_mle'] = lanes_from_mean(truncated_mean(step), first)
        row['links_over_cap'] = int((step > 6 * step.mean()).sum())
        row['ks_geometric_at_own_mean'] = float(
            np.max(
                np.abs(
                    np.searchsorted(np.sort(step), np.arange(1, step.max() + 1), 'right') / len(step)
                    - stats.geom.cdf(np.arange(1, step.max() + 1), 1 / step.mean())
                )
            )
        )

        # Peer interrupts. Upper bound: each non-label block seen while hashing adds a full +1.
        rate = (b - a - 1).sum() / (t[b] - t[a]).sum()
        per_link = rate * 11.1 * step.mean()
        row['peer_rate_per_s'] = float(rate)
        row['interrupts_per_link_max'] = float(per_link)
        row['lanes_floor_from_interrupts'] = lanes_from_mean(1 / q + per_link, first)

        # Label-free count. Non-miners are uniform over lanes; estimate their per-lane
        # density from the never-used lanes (1 and 6..25), then solve for miners.
        span = np.arange(first, last + 1)
        counts = np.bincount(lane[span], minlength=27)
        controls = [1] + list(range(6, 26))
        used = [0, 2] if k == 2 else ([0, 2, 3, 4] if k == 4 else [0, 2, 3, 4, 5])
        C = counts[used].sum()
        per_lane = counts[controls].mean() / len(span)  # per block, includes dilution by miner
        # controls contain only others: counts_ctrl = (M - N) * p
        p = W / 2**32
        M = len(span)
        N = (C - len(used) * p * M) / (1 - len(used) * p)
        row['blocks'] = M
        row['in_lanes'] = int(C)
        row['control_lane_density_vs_uniform'] = float(per_lane / p)
        row['lane_estimated_miner_blocks'] = float(N)
        row['lane_estimate_se'] = float(
            math.sqrt((M - N) * len(used) * p * (1 - len(used) * p)) / (1 - len(used) * p)
        )
        for name, ids in labelsets.items():
            row['n_' + name] = int(((ids >= first) & (ids <= last)).sum())
            row['n_' + name + '_in_lanes'] = int(
                np.isin(lane[ids[(ids >= first) & (ids <= last)]], used).sum()
            )
        rows.append(row)
    out = pd.DataFrame(rows)
    # Check against the frozen review table.
    for row in out.itertuples():
        ref = published[
            (published['first'] >= row.lo) & (published['last'] <= row.hi) & (published.source == 'Lopp')
        ]
        assert len(ref) == 1 and abs(ref.equivalent_lanes.iat[0] - row.lopp) < 1e-9, (row.lo, row.lopp)
    out.to_csv(HERE / 'counter_dip.csv', index=False)

    two = out[out.lanes == 2]
    weights = two.lopp_links
    summary = {name: float(np.average(two[name], weights=two[name + '_links'])) for name in sets}
    summary['lanes_floor_from_interrupts'] = float(
        np.average(two.lanes_floor_from_interrupts, weights=weights)
    )
    for name in labelsets:
        summary[f'lane_estimate_over_{name}'] = float(
            two.lane_estimated_miner_blocks.sum() / two['n_' + name].sum()
        )
    summary['lopp_truncated_mle'] = float(np.average(two.lanes_truncated_mle, weights=weights))
    summary['links_over_6x_mean'] = [int(two.links_over_cap.sum()), float((weights * np.exp(-6)).sum())]
    summary['difficulty1_bin_26919_32255'] = (
        two.iloc[0][
            [
                'lopp',
                'grogan_high',
                'grogan_high_med',
                'lanes_truncated_mle',
                'lanes_floor_from_interrupts',
                'n_lopp',
                'lane_estimated_miner_blocks',
                'lane_estimate_se',
            ]
        ]
        .astype(float)
        .to_dict()
    )
    combined = two.lanes_floor_from_interrupts * np.minimum(two.n_lopp / two.lane_estimated_miner_blocks, 1)
    summary['predicted_interrupts_plus_missed_labels'] = float(np.average(combined, weights=weights))
    summary['lane_estimate_total'] = float(two.lane_estimated_miner_blocks.sum())
    summary['lane_estimate_se'] = float(np.sqrt((two.lane_estimate_se**2).sum()))
    summary['n_labels'] = {name: int(two['n_' + name].sum()) for name in labelsets}
    rho = stats.spearmanr(two.peer_rate_per_s, two.lopp)
    summary['spearman_peer_rate_vs_lanes'] = [float(rho.statistic), float(rho.pvalue)]
    (HERE / 'counter_dip.json').write_text(json.dumps(summary, indent=1) + '\n')
    print(
        out[
            [
                'lo',
                'lanes',
                'difficulty',
                'lopp',
                'grogan_high',
                'grogan_high_med',
                'grogan_high_med_within_run',
                'lanes_floor_from_interrupts',
                'interrupts_per_link_max',
                'ks_geometric_at_own_mean',
            ]
        ]
        .round(3)
        .to_string(index=False)
    )
    print(
        out[
            [
                'lo',
                'blocks',
                'in_lanes',
                'lane_estimated_miner_blocks',
                'lane_estimate_se',
                'n_lopp',
                'n_grogan_high',
                'n_grogan_high_med',
                'n_lopp_in_lanes',
                'control_lane_density_vs_uniform',
            ]
        ]
        .round(3)
        .to_string(index=False)
    )
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
