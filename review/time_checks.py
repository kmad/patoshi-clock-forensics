"""Additional model checks. All are exploratory and use the original history."""

import sys
from pathlib import Path
import json
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from common import h, t, e, n, u, ntx, lane, W, d, data, lopp, dt
from timing import intervals, select, epochs
from peers import regress


def one_tick(idx, lo, hi, U):
    a, z = idx[:-1], idx[1:]
    seconds = t[z] - t[a]
    ticks = e[z] - e[a]
    R = seconds - 11.1 * ticks
    N = z - a - 1
    era = (z >= lo) & (z <= hi) & (ticks == 1)
    valid = era & (R >= 299) & (R <= U + 1)
    band = np.digitize(R, 300 + (U - 300) * np.arange(1, 3) / 3)
    measures = []
    for k in range(3):
        j = valid & (band == k)
        only = j & (N == 1)
        measures.append(
            dict(
                n=int(j.sum()),
                mean_count=float(N[j].mean()),
                solo=int(only.sum()),
                nonce_millions=float(n[a[only] + 1].mean() / 1e6),
            )
        )

    def fit(mask, y):
        return regress(
            R[mask],
            y[mask],
            (z[mask] - lo) // 500,
            np.ones(int(mask.sum()), dtype=int),
            rounds=1999,
        )

    return dict(
        all_single_steps=int(era.sum()),
        used=int(valid.sum()),
        two_or_more=int(sum(valid & (N >= 2))),
        thirds=measures,
        count=fit(valid, N),
        solo=fit(valid & (N == 1), n[a + 1] / 1e6),
    )


def power():
    # An optimistic planning bound for one "prior template" per candidate.
    # If every candidate was usable, how many random solutions could appear?
    frame = pd.read_csv(HERE / "late_368.csv")
    ids = frame.height.to_numpy()
    step = np.r_[0, np.diff(e[ids])]
    consecutive = frame.run.to_numpy() == np.roll(frame.run.to_numpy(), 1)
    usable = consecutive & (ntx[ids] == 1) & (step >= 2) & (dt[ids] >= 60)
    masks = {"all": np.ones(len(ids), bool), "usable": usable, "capped_80": usable & (step <= 80)}
    info = {}
    for kind, m in masks.items():
        p = []
        for i in ids[m]:
            bits = int(d.bits.iat[i], 16)
            target = (bits & 0x7FFFFF) << (8 * ((bits >> 24) - 3))
            p.append((target + 1) / 2**256)
        info[kind] = dict(
            n=len(p),
            expected_hits=sum(p) * 2 * W,
            probability_no_hits=float(np.exp(np.log1p(-np.array(p)).sum() * 2 * W)),
        )
    return info


def checks():
    unlabeled = h[(lane == 0) | ((lane >= 2) & (lane <= 5))]
    output = {}
    for label, idx in [("Lopp", lopp), ("all_five_lanes", unlabeled)]:
        output[label] = {
            str(a): one_tick(idx, a, b, U)
            for a, b, U in [(2000, 16563, 1500), (16566, 24228, 2700)]
        }
    C = pd.read_csv(data / "gpoet.csv")
    high = np.isin(h, C.loc[C.confidence == "high", "height"])
    a, b = lopp[:-1], lopp[1:]
    f = intervals()
    f["intervening"] = f.blocks - 1
    f["both_high"] = high[a] & high[b]
    f["both_large"] = (u[a] > 0.20) & (u[b] > 0.20)
    f["start_e"] = e[a]
    f["end_e"] = e[b]
    f["start_lane"] = lane[a]
    f["end_lane"] = lane[b]
    f["start_t"] = t[a]
    f["end_t"] = t[b]
    f["start_single"] = ntx[a] == 1
    f["end_single"] = ntx[b] == 1
    kept = []
    eta = []
    for i, (lo, hi, U) in enumerate(epochs):
        g = select(f, lo, hi)
        m = g[g.corrected.between(299, U + 1)]
        j = m[(m.step == 1) & (m.intervening >= 2)]
        kept.append(j)
        eta.append(
            dict(
                lo=lo,
                hi=hi,
                n=len(m),
                step_below_height=int(sum(m.step < m.blocks)),
                one_step=int(sum(m.step == 1)),
                at_least_two_intervening=len(j),
                both_high_and_large=int(sum(j.both_high & j.both_large)),
            )
        )
    pd.concat(kept).to_csv(HERE / "one_step_gaps.csv", index=False)
    output.update(eras=eta, late_replay_power=power())
    (HERE / "time_checks.json").write_text(json.dumps(output, indent=2, default=int) + "\n")
    print(eta)
    print(output["late_replay_power"])
    for name in ("Lopp", "all_five_lanes"):
        for key, entry in output[name].items():
            print(
                name,
                key,
                entry["used"],
                entry["two_or_more"],
                [round(z["nonce_millions"], 2) for z in entry["thirds"]],
                round(entry["solo"]["slope"], 4),
                entry["solo"]["ci"],
            )


if __name__ == "__main__":
    checks()
