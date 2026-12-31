"""(a) N_peer ~ Poisson(lambda_ext(h) * T), T = R + 11.1 dE. No shape parameters.

lambda_ext is the leave-one-out peer rate (sum N / sum T) in height bins.
Test 1: N | T, chi-square over (R decile x k), parametric bootstrap with rate refit.
Test 2: R | N=k predicted from R ~ U[300,U] with (dE, lambda) held paired; KS.
"""

import json
import numpy as np
from scipy import stats
from load import HERE, intervals, select, epochs

K = 4  # k = 0, 1, 2, >=3
BINS = 10


def era(f, lo, hi, U):
    g = select(f, lo, hi)
    g = g[(g.corrected >= 299) & (g.corrected <= U + 1)]
    return (
        g.end.to_numpy(),
        g.blocks.to_numpy() - 1,
        g.seconds.to_numpy(float),
        g.step.to_numpy(),
        np.clip(g.corrected.to_numpy(), 300, U),
    )


def bin_ids(end, lo, width):
    if width is None:
        return np.zeros(len(end), int)
    ids = (end - lo) // width
    # merge a short trailing bin into its neighbour
    if (ids == ids.max()).sum() < 30 and ids.max() > 0:
        ids[ids == ids.max()] -= 1
    return np.unique(ids, return_inverse=True)[1]


def rate(N, T, ids):
    """Leave-one-out rate; N may be (draws, n)."""
    N = np.atleast_2d(N)
    order = np.argsort(ids, kind='stable')
    starts = np.flatnonzero(np.r_[True, np.diff(ids[order]) > 0])
    sN = np.add.reduceat(N[:, order], starts, axis=1)
    sT = np.bincount(ids, weights=T)
    return np.maximum(sN[:, ids] - N, 0.5) / (sT[ids] - T)


def probs(mu):
    p0 = np.exp(-mu)
    p1 = p0 * mu
    p2 = p1 * mu / 2
    return np.stack([p0, p1, p2, np.maximum(1 - p0 - p1 - p2, 0)], -1)


def chi2(N, mu, rbin):
    """N, mu: (draws, n). Returns statistic and O, E tables (draws, BINS, K)."""
    D = len(N)
    cell = (np.arange(D)[:, None] * BINS + rbin) * K + np.minimum(N, K - 1)
    O = np.bincount(cell.ravel(), minlength=D * BINS * K).reshape(D, BINS, K)
    P = probs(mu)
    E = np.stack([P[:, rbin == b].sum(1) for b in range(BINS)], 1)
    return ((O - E) ** 2 / np.maximum(E, 1e-9)).sum((1, 2)), O, E


def conditional_test(N, T, ids, rbin, rng, draws=9999):
    mu = rate(N, T, ids) * T
    obs, O, E = chi2(N[None], mu, rbin)
    exceed = 0
    for s in range(0, draws, 250):
        m = min(250, draws - s)
        sim = rng.poisson(mu, size=(m, len(N)))
        stat = chi2(sim, rate(sim, T, ids) * T, rbin)[0]
        exceed += int((stat >= obs[0]).sum())
    return float(obs[0]), (exceed + 1) / (draws + 1), O[0], E[0]


def class_cdf(lam, step, U, grid):
    """Predicted CDF of R given each k class under R ~ U[300,U]."""
    mid = (grid[1:] + grid[:-1]) / 2
    dens = np.zeros((len(mid), K))
    for s in range(0, len(lam), 2000):
        mu = lam[s : s + 2000] * (mid[:, None] + 11.1 * step[s : s + 2000])
        dens += probs(mu).sum(1)
    cdf = np.vstack([np.zeros(K), dens.cumsum(0)])
    return cdf / cdf[-1], dens.sum(0) / len(mid)


def ks(x, grid, cdf):
    x = np.sort(x)
    F = np.interp(x, grid, cdf)
    i = np.arange(len(x))
    return float(max(((i + 1) / len(x) - F).max(), (F - i / len(x)).max()))


def forward_test(N, R, step, lam, U, rng, draws=1999):
    grid = np.linspace(300, U, 601)
    cdf, expected = class_cdf(lam, step, U, grid)
    k = np.minimum(N, K - 1)
    obs = [ks(R[k == j], grid, cdf[:, j]) for j in range(K)]
    exceed = np.zeros(K)
    for _ in range(draws):
        r = rng.uniform(300, U, len(N))
        sk = np.minimum(rng.poisson(lam * (r + 11.1 * step)), K - 1)
        exceed += [ks(r[sk == j], grid, cdf[:, j]) >= obs[j] for j in range(K)]
    mid = (grid[1:] + grid[:-1]) / 2
    out = []
    for j in range(K):
        m = k == j
        flat = stats.kstest((R[m] - 300) / (U - 300), 'uniform')
        out.append(
            dict(
                k='>=3' if j == 3 else j,
                observed=int(m.sum()),
                expected=float(expected[j]),
                mean_R_observed=float(R[m].mean()),
                mean_R_predicted=float(mid @ np.diff(cdf[:, j])),
                ks_poisson=obs[j],
                p_poisson=float((exceed[j] + 1) / (draws + 1)),
                ks_flat_uniform=float(flat.statistic),
                p_flat_uniform=float(flat.pvalue),
            )
        )
    return out


def main():
    rng = np.random.default_rng(1109)
    f = intervals()
    report = []
    for lo, hi, U in epochs:
        end, N, T, step, R = era(f, lo, hi, U)
        rbin = np.minimum(((R - 300) / (U - 300) * BINS).astype(int), BINS - 1)
        item = dict(
            lo=lo,
            hi=hi,
            U=U,
            n=len(N),
            peers=int(N.sum()),
            pooled_ks_uniform=float(stats.kstest((R - 300) / (U - 300), 'uniform').statistic),
            widths={},
        )
        for width in (250, 500, 1000, 2016, None):
            ids = bin_ids(end, lo, width)
            X, p, O, E = conditional_test(N, T, ids, rbin, rng)
            item['widths'][str(width or 'era')] = dict(
                chi2=X,
                cells=BINS * K,
                p=p,
                observed_by_k=O.sum(0).tolist(),
                expected_by_k=np.round(E.sum(0), 1).tolist(),
            )
            if width == 500:
                item['table_R_decile_by_k'] = dict(observed=O.tolist(), expected=np.round(E, 1).tolist())
        ids = bin_ids(end, lo, 500)
        lam = rate(N, T, ids)[0]
        item['forward_width500'] = forward_test(N, R, step, lam, U, rng)
        # Method-of-moments gamma mixing shape, diagnostic only (infinite = Poisson).
        mu = lam * T
        excess = (((N - mu) ** 2 - N).sum()) / (mu**2).sum()
        item['overdispersion_alpha'] = float(excess)
        report.append(item)
        print(f'\n{lo}-{hi} U={U} n={len(N)} alpha={excess:.3f} pooledKS={item["pooled_ks_uniform"]:.4f}')
        for w, v in item['widths'].items():
            print(
                f'  width {w:>4}: chi2={v["chi2"]:.1f} p={v["p"]:.4f} obs={v["observed_by_k"]} exp={v["expected_by_k"]}'
            )
        for r in item['forward_width500']:
            print('  ', {a: round(b, 4) if isinstance(b, float) else b for a, b in r.items()})
    (HERE / 'peer_poisson.json').write_text(json.dumps(report, indent=1) + '\n')


if __name__ == '__main__':
    main()
