"""Audit reported transaction links, candidate sets, and model calibration."""

from pathlib import Path
import sys
import json
import math
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from blocks import archive
from common import W, core, h, e, n, dt, de, u, out, d, data
from extension import paths, pairs
from pizza import pizza
from timing import intervals


def check_pizza(txs):
    payment = txs[pizza]
    assert payment.height == 57043 and len(payment.ins) == 131 and len(set(payment.ins)) == 131
    assert len(payment.outs) == 1 and payment.outs[0][0] == 1_000_000_000_000
    assert all(txs[x].pos > 0 for x, _ in payment.ins)
    satoshis = sum(txs[x].outs[v][0] for x, v in payment.ins)
    assert satoshis == 1_000_099_000_000
    by_height = {}
    batches = []
    for x, v in payment.ins:
        parent = txs[x]
        rewards = [(txs[y].height, txs[y].outs[j][0]) for y, j in parent.ins if not txs[y].pos]
        for i, _ in rewards:
            assert i not in by_height
            by_height[i] = x
        recent = [(i, m) for i, m in rewards if 56000 <= i <= 56943]
        if not recent:
            continue
        assert len(recent) == len(parent.ins) and all(m == 5_000_000_000 for _, m in recent)
        assert v == 0 and len(parent.outs) == 1 and sum(m for _, m in recent) == parent.outs[0][0]
        batches.append(
            dict(
                parent_height=parent.height,
                transaction=x[::-1].hex(),
                reward_count=len(recent),
                first=min(i for i, m in recent),
                last=max(i for i, m in recent),
                btc=parent.outs[0][0] // 100_000_000,
            )
        )
    assert len(batches) == 7 and sum(b["btc"] for b in batches) == 4250
    pd.DataFrame(batches).sort_values("parent_height").to_csv(
        HERE / "pizza_batches.csv", index=False
    )
    reference = pd.read_csv(out / "pizza_rewards.csv")
    assert {
        int(row.height): bytes.fromhex(row.parent_txid)[::-1] for row in reference.itertuples()
    } == by_height
    adjacent = []
    for i in sorted(by_height):
        if i - 1 not in by_height:
            continue
        rate = ((int(de[i]) - 1) * 2**32 + n[i]) / dt[i] / 1e6 if de[i] >= 1 and dt[i] > 0 else None
        adjacent.append(
            dict(
                start=i - 1,
                end=i,
                in_window=56000 <= i - 1 < i <= 56943,
                parent=txs[by_height[i]].height,
                same_parent=by_height[i] == by_height[i - 1],
                seconds=dt[i],
                counter_step=de[i],
                outer_nonce=n[i],
                implied_million_per_s=rate,
                old_filter=bool(1 <= de[i] <= 64 and dt[i] > 0),
            )
        )
    tab = pd.DataFrame(adjacent)
    tab.to_csv(HERE / "pizza_all_pairs.csv", index=False)
    old = pd.read_csv(out / "pizza_speeds.csv")
    assert tab.same_parent.all()
    assert np.array_equal(tab[tab.old_filter].end, old.height)
    assert np.allclose(tab[tab.old_filter].implied_million_per_s, old.mhs)
    assert (
        len(tab),
        sum(tab.in_window),
        sum(tab.old_filter),
        sum(tab.in_window & tab.old_filter),
    ) == (21, 17, 18, 15)
    # Report original secondary, as well as descriptive follow-up. No p-values
    # on individual rewards, which are clustered inside the funding batches.
    window = (h >= 56000) & (h <= 56943)
    flag = np.isin(h, list(by_height))
    groups = []
    for name, mask in [("linked", flag), ("other", ~flag)]:
        I = window & mask
        J = I & (u > 0.3)
        cosine = np.mean(np.cos(2 * np.pi * (u[J] - 16e6 * dt[J] / 2**32)))
        groups.append(dict(name=name, n=int(sum(I)), high=int(sum(J)), phase=float(cosine)))
    return dict(
        input_sats=satoshis,
        payment_sats=payment.outs[0][0],
        fee_sats=satoshis - payment.outs[0][0],
        direct_rewards=0,
        rewards_one_more_hop=len(by_height),
        window=groups,
        adjacent_total=len(tab),
        adjacent_window=int(sum(tab.in_window)),
        within_14_79_to_15_88=int(
            sum(tab.in_window & tab.implied_million_per_s.between(14.79, 15.88))
        ),
    )


def calibration_record(label, source, g, assumed):
    # For independent full templates of k*W nonces, each hash has success
    # probability P=(target+1)/2**256. A counter step is successful with
    # probability q=1-(1-P)**(k*W). The waiting count is then geometric.
    H = g.end.to_numpy()
    bits = d.bits.to_numpy()[H]
    assert len(set(bits)) == 1
    v = int(bits[0], 16)
    target = (v & 0x7FFFFF) << (8 * ((v >> 24) - 3))
    difficulty = (0xFFFF << 208) / target
    hazard = -W * math.log1p(-(target + 1) / 2**256)
    q = -math.expm1(-assumed * hazard)
    observed = g.step.mean()
    fitted = -math.log1p(-1 / observed) / hazard
    # Prediction range under independent geometric draws, descriptive only.
    interval = 1 + stats.nbinom.ppf([0.025, 0.975], len(g), q) / len(g)
    return dict(
        period=label,
        source=source,
        first=int(g.start.min()),
        last=int(g.end.max()),
        bits=bits[0],
        difficulty=difficulty,
        links=len(g),
        increments=int(g.step.sum()),
        assumed_lanes=assumed,
        expected_mean=1 / q,
        observed_mean=observed,
        equivalent_lanes=fitted,
        geometric_mean_p025=interval[0],
        geometric_mean_p975=interval[1],
    )


def calibration(blind):
    f = intervals()
    records = []
    for a, z, k in [
        (2000, 16563, 5),
        (16564, 18015, 5),
        (18033, 21308, 4),
        (21467, 24228, 2),
        (26919, 32255, 2),
    ]:
        g = f[(f.start >= a) & (f.end <= z) & (f.step > 0)]
        if a == 21467:
            g = g[e[g.start] > 255]
        records.append(
            calibration_record(
                str(a) + "–" + str(z) + (" after 255" if a == 21467 else ""), "Lopp", g, k
            )
        )
    # Intermediate era as a stress test. Leave out cross-retarget intervals.
    for a in range(32256, 49974, 2016):
        z = min(a + 2015, 49973)
        g = f[(f.start >= a) & (f.end <= z) & (f.step > 0)]
        records.append(calibration_record(str(a) + "–" + str(z), "Lopp", g, 2))
    late = pairs(blind)
    crossing = late[late.start // 2016 != late.end // 2016]
    assert list(crossing.start) == [52408] and list(crossing.end) == [52418]
    for a, z in [(50000, 52415), (52416, 54316)]:
        g = late[(late.start >= a) & (late.end <= z)]
        records.append(calibration_record(str(a) + "–" + str(z), "blind", g, 2))
    cal = pd.DataFrame(records)
    cal.to_csv(HERE / "counter_calibration.csv", index=False)
    print(
        cal[
            [
                "period",
                "links",
                "assumed_lanes",
                "expected_mean",
                "observed_mean",
                "equivalent_lanes",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )
    return records


def check_late(txs):
    spent = {}
    for x in txs.values():
        for prev, v in x.ins:
            if txs[prev].pos:
                continue
            assert v == 0 and txs[prev].height not in spent
            spent[txs[prev].height] = x.height
    blind, assisted = [
        [p for p in paths(49000, 70000, timed=mode) if p[0] >= 50000] for mode in (False, True)
    ]
    A, B = [set(map(int, np.concatenate(paths_))) for paths_ in (blind, assisted)]
    table = pd.read_csv(out / "late_candidates.csv")
    compare = pd.read_csv(data / "gpoet.csv").set_index("height")
    late = table.loc[table.height >= 50000].copy()
    assert A == set(late.loc[late.blind, "height"]) and B == set(late.loc[late.timed, "height"])
    assert not set(spent).intersection(B)
    assert max(A) == max(B) == 54316
    assert sum(compare.reindex(sorted(B)).attributed == True) == 170
    for i in late.itertuples():
        assert (i.height not in spent and pd.isna(i.spent_by_59571_at)) or spent[
            i.height
        ] == i.spent_by_59571_at
    decisions = late[late.timed].copy()
    decisions["block_hash"] = d.hash.to_numpy()[decisions.height]
    decisions["time_utc"] = pd.to_datetime(decisions.stamp, unit="s", utc=True)
    decisions["run"] = decisions.height.map({i: r for r, p in enumerate(assisted, 1) for i in p})
    decisions.to_csv(HERE / "late_368.csv", index=False)
    g = pairs(blind)
    assert sum(g.fit) == 355 and sum(g.raw_fit) == 251
    split = [i for i in h[(h >= 50000) & (h <= 54316) & core] if i not in B]

    # Give each miner the same observation horizon of 5,255 blocks, the
    # amount of follow-up available to the final candidate. No present claim.
    def spent_within(group, window):
        return sum(1 for i in group if i in spent and spent[i] - i <= window)

    horizon = 59571 - max(B)
    short = spent_within(split, horizon)
    late_tail = h[(h > 54316) & (h <= 70000)]
    placebos = pd.read_csv(out / "late_placebo_pairs.csv")
    ss = pd.read_csv(out / "late_sensitivity.csv")
    assert len(ss) == 36 and ss.end.nunique() == 1 and ss.end.iat[0] == 54316
    assert (placebos.n > 0).sum() == 1
    return dict(
        blind=len(A),
        timed=len(B),
        common=len(A & B),
        removed=sorted(A - B),
        added=sorted(B - A),
        two_lanes_other=len(split),
        other_spent=sum(i in spent for i in split),
        horizon=horizon,
        other_within_horizon=short,
        timed_within_horizon=spent_within(B, horizon),
        post_blocks=len(late_tail),
        post_in_lanes=int(sum(core[late_tail])),
        predicted_uniform=len(late_tail) * 2 * W / 2**32,
        before_other_pairs=int(sum(placebos.lo == 50000) - 1),
        after_pairs=int(sum(placebos.lo == 54317)),
        calibration=calibration(blind),
    )


if __name__ == "__main__":
    found, txs = archive()
    assert found == set(range(59572)) and len(txs) == 65798
    report = dict(pizza=check_pizza(txs), late=check_late(txs))
    (HERE / "ledger.json").write_text(json.dumps(report, indent=2, default=int) + "\n")
    print(report["pizza"], {k: v for k, v in report["late"].items() if k != "calibration"})
