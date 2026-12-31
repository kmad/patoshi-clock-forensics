"""(c) Can a model without a uniform [300,U] pause match both KS and the peer-nonce r? Era 1.

Every simulated model is given the observed dE sequence and local peer rates, and a
peer nonce = v * (real seconds since the previous miner block), v lognormal. (v, sigma)
are calibrated once, under the timer model, then held fixed for all models.
"""

import json
import warnings
import numpy as np
from scipy import stats
from load import HERE, h, t, e, n, lane, lopp, select, intervals
from peer_poisson import era, bin_ids, rate

LO, HI, U = 2000, 16563, 1500
REPS = 400


def ks_window(R):
    x = R[(R >= 299) & (R <= U + 1)]
    return (
        stats.kstest((np.clip(x, 300, U) - 300) / (U - 300), 'uniform').statistic if len(x) > 20 else 1.0,
        len(x) / len(R),
    )


def nonce_fit(R, y, block):
    """Within-height-bin correlation and slope, as review/time_checks.py."""
    ids = np.unique(block, return_inverse=True)[1]
    c = np.bincount(ids)
    X = R - (np.bincount(ids, R) / c)[ids]
    Y = y - (np.bincount(ids, y) / c)[ids]
    return X @ Y / np.sqrt((X @ X) * (Y @ Y)), X @ Y / (X @ X)


def pause(kind, m, lam, rng):
    if kind == 'timer':
        return rng.uniform(300, U, m)
    if kind == 'exp':
        return 300 + rng.exponential(600, m)
    if kind == 'peer_triggered':
        return 300 + rng.exponential(1 / lam, m)
    if kind == 'none':
        return np.zeros(m)
    raise ValueError(kind)


def periodic(step, rng):
    now, T = rng.uniform(0, 1200), np.empty(len(step))
    for i, s in enumerate(step):
        end = np.ceil((now + 300) / 1200) * 1200 + 11.1 * s
        T[i], now = end - now, end
    return T


def chain_stamps(real_gap, lam, mode, lag, rng):
    """Merged chain of miner and peer blocks; returns miner header-time gaps."""
    mine = np.cumsum(real_gap)
    peers = np.sort(rng.uniform(0, mine[-1], rng.poisson(lam.mean() * mine[-1])))
    times = np.r_[peers, mine]
    who = np.r_[np.zeros(len(peers), bool), np.ones(len(mine), bool)]
    order = np.argsort(times)
    times, who = times[order], who[order]
    if mode == 'parent':  # header time = arrival of the parent block
        stamp = np.r_[0, times[:-1]]
    else:  # MTP+1 clamp on a miner clock that runs `lag` seconds slow
        stamp = times.copy()
        for i in np.flatnonzero(who):
            mtp = np.median(stamp[max(i - 11, 0) : i]) if i else 0
            stamp[i] = max(times[i] - lag, mtp + 1)
    return np.diff(np.r_[0, stamp[who]])


def main():
    rng = np.random.default_rng(300)
    f = intervals()
    g = select(f, LO, HI)
    end = g.end.to_numpy()
    N = g.blocks.to_numpy() - 1
    T = g.seconds.to_numpy(float)
    step = g.step.to_numpy()
    R = T - 11.1 * step
    lam = rate(N, T, bin_ids(end, LO, 500))[0]
    block = (end - LO) // 500
    one = (step == 1) & (N == 1) & (R >= 299) & (R <= U + 1)
    a = g.start.to_numpy()
    r_obs, slope_obs = nonce_fit(R[one], n[a[one] + 1] / 1e6, block[one])
    ks_obs, kept_obs = ks_window(R)
    observed = dict(
        ks=float(ks_obs),
        in_window=float(kept_obs),
        r=float(r_obs),
        slope_M_per_s=float(slope_obs),
        one_peer_one_step=int(one.sum()),
    )
    print('observed', observed)

    one_idx = np.flatnonzero(step == 1)
    m = len(step)

    def peer_nonce_fit(Rsim, real, v, sigma):
        """Pick dE=1 intervals with exactly one Poisson peer inside the real gap."""
        k = rng.poisson(lam[one_idx] * np.maximum(real[one_idx], 0))
        j = one_idx[(k == 1) & (Rsim[one_idx] >= 299) & (Rsim[one_idx] <= U + 1)]
        if len(j) < 20:
            return np.nan, np.nan
        y = v * rng.uniform(0, real[j]) * rng.lognormal(-(sigma**2) / 2, sigma, len(j))
        return nonce_fit(Rsim[j], y, block[j])

    # Calibrate under the timer model.
    v = 2 * slope_obs
    grid = np.linspace(0, 1, 21)
    rs = []
    for s in grid:
        vals = []
        for _ in range(200):
            real = rng.uniform(300, U, m) + 11.1 * step
            vals.append(peer_nonce_fit(real - 11.1 * step, real, v, s)[0])
        rs.append(np.mean(vals))
    sigma = float(grid[np.argmin(np.abs(np.array(rs) - r_obs))])
    print('calibrated v=%.4f M/s sigma=%.2f (r at sigma=0: %.3f)' % (v, sigma, rs[0]))

    def run(name, make):
        out = []
        for _ in range(REPS):
            real, stamp = make()
            Rs = stamp - 11.1 * step
            out.append((*ks_window(Rs), *peer_nonce_fit(Rs, real, v, sigma)))
        out = np.array(out, float)
        with np.errstate(all='ignore'), warnings.catch_warnings():
            warnings.simplefilter('ignore')
            q = np.nanquantile(out, [0.5, 0.025, 0.975], axis=0)
        row = dict(model=name)
        for i, key in enumerate(['ks', 'in_window', 'r', 'slope_M_per_s']):
            row[key] = [None if np.isnan(x) else float(x) for x in q[:, i]]
        finite = out[np.isfinite(out[:, 2]), 2]
        row['p_ks_le_observed'] = float((1 + (out[:, 0] <= ks_obs).sum()) / (1 + len(out)))
        row['p_window_ge_observed'] = float((1 + (out[:, 1] >= kept_obs).sum()) / (1 + len(out)))
        row['p_r_two_sided'] = (
            float(
                min(
                    1, 2 * min((1 + (finite >= r_obs).sum()), 1 + (finite <= r_obs).sum()) / (1 + len(finite))
                )
            )
            if len(finite)
            else 0.0
        )
        row['r_usable_reps'] = int(len(finite))
        print(
            f'{name:34s} KS {row["ks"][0]:.4f}  window {row["in_window"][0]:.3f}  r {row["r"][0]}  p_ks {row["p_ks_le_observed"]:.3f}'
        )
        return row

    def direct(kind):
        def make():
            real = pause(kind, m, lam, rng) + 11.1 * step
            return real, real

        return make

    def stamped(mode, lag=0.0, base='exp'):
        def make():
            real = pause(base, m, lam, rng) + 11.1 * step
            return real, chain_stamps(real, lam, mode, lag, rng)

        return make

    def ticks():
        real = periodic(step, rng)
        return real, real

    rows = [
        run('timer_uniform_pause', direct('timer')),
        run('periodic_scheduler_1200s', ticks),
        run('exponential_pause', direct('exp')),
        run('resume_on_next_peer_after_300s', direct('peer_triggered')),
        run('no_pause_true_clock', direct('none')),
    ]
    for base in ['none', 'exp']:
        rows.append(run(f'parent_arrival_stamp_{base}', stamped('parent', base=base)))
        for lag in [0, 3600, 1e9]:
            rows.append(run(f'mtp_clamp_lag{lag:g}_{base}', stamped('mtp', lag, base)))

    # Classifier truncation: broad gaps, keep only those inside the window.
    for mean in [600, 1200, 3000, 10000, 100000]:

        def make(mean=mean):
            real = rng.exponential(mean, m) + 11.1 * step
            return real, real

        rows.append(run(f'truncated_exponential_mean{mean}', make))

    # Direct checks on the real data.
    mtp = np.array([np.median(t[max(i - 11, 0) : i]) if i else 0 for i in range(len(t))])
    ids = lopp[(lopp >= LO) & (lopp <= HI)]
    slack = t[ids] - mtp[ids] - 1
    checks = dict(
        at_mtp_plus_1=int((slack == 0).sum()),
        within_60s_of_mtp=int((slack <= 60).sum()),
        median_slack_s=float(np.median(slack)),
        miner_blocks=len(ids),
    )

    # Periodic scheduler: resume times t - 11.1 dE of consecutive links must agree mod P.
    res = t[g.end.to_numpy()] - 11.1 * step
    consecutive = g.start.to_numpy()[1:] == g.end.to_numpy()[:-1]
    in_w = (R >= 299) & (R <= U + 1)
    use = consecutive & in_w[1:] & in_w[:-1]
    D = np.diff(res)[use]
    P = np.arange(900, 1500.5, 0.5)  # around U-300; far larger P is trivially coherent
    coherence = np.array([abs(np.exp(2j * np.pi * D / p).mean()) for p in P])
    checks['periodic_scan'] = dict(
        pairs=int(use.sum()),
        best_period_s=float(P[coherence.argmax()]),
        max_coherence=float(coherence.max()),
        coherence_at_1200=float(coherence[P == 1200][0]),
    )
    sim = periodic(step, rng) - 11.1 * step
    res_sim = np.cumsum(sim + 11.1 * step) - 11.1 * step
    checks['periodic_scan']['coherence_under_scheduler_with_5s_stamp_noise'] = float(
        abs(np.exp(2j * np.pi * np.diff(res_sim + rng.normal(0, 5, m))[use] / 1200).mean())
    )

    # Time-blind links: consecutive rising blocks in the five lanes, no curated labels.
    ids = h[(h >= LO - 50) & (h <= HI) & ((lane == 0) | ((lane >= 2) & (lane <= 5)))]
    x = select(intervals(ids), LO, HI)
    Rb = x.corrected.to_numpy()
    for cap in [40, 1000]:
        ks_b, kept_b = ks_window(Rb[x.step.to_numpy() <= cap])
        checks[f'lane_only_links_step_le_{cap}'] = dict(
            n=int((x.step <= cap).sum()), in_window=float(kept_b), ks=float(ks_b)
        )
    print(checks)
    (HERE / 'alternatives.json').write_text(
        json.dumps(
            dict(
                observed=observed,
                calibration=dict(v_M_per_s=float(v), sigma=sigma),
                reps=REPS,
                models=rows,
                data_checks=checks,
            ),
            indent=1,
        )
        + '\n'
    )


if __name__ == '__main__':
    main()
