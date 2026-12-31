"""Sensitivity, a winner-conditioned null, and cost/power for proposed work."""

from pathlib import Path
import json
import math

from audit_replay import polynomial_test, read_records
from raw import ROOT, W, D1
from helix_audit import audit, datasets

HERE = Path(__file__).resolve().parent
P = (D1 + 1) / 2**256


def alternative_null(n=256, limit=20):
    # Suppose a uniformly random full template with K hashes is retained
    # exactly when it has >= 1 solution. X ~ Bin(K,P), truncated at zero.
    # The observable is X-1, not the number of independent new solutions
    # conditional on a particular predesignated nonce passing the threshold.
    K = 5 * W
    mu = K * P
    q = -math.expm1(K * math.log1p(-P))
    single = K * P * math.exp((K - 1) * math.log1p(-P)) / q
    # Exact binomial ratio recursion and convolution, dropping the upper
    # tail beyond 100 alternatives for quantiles and checking discarded mass.
    pmf = [single]
    for x in range(1, 101):
        pmf.append(pmf[-1] * (K - x) / (x + 1) * P / (1 - P))
    allp = [1.0]
    for _ in range(n):
        allp = [math.fsum(a * pmf[k - j] for j, a in enumerate(allp[: k + 1])) for k in range(101)]
    assert abs(math.fsum(allp) - 1) < 1e-10

    def quantile(level):
        return next(i for i in range(len(allp)) if math.fsum(allp[: i + 1]) >= level)

    return dict(
        fixed_nonce_mean=n * (K - 1) * P,
        fresh_template_success=q,
        conditioned_mean=n * (mu / q - 1),
        multi_solution_templates_mean=n * (1 - single),
        conditioned_interval95=[quantile(0.025), quantile(0.975)],
        lower_tail=math.fsum(allp[: limit + 1]),
    )


def tests():
    r = read_records(ROOT / "results" / "primary.jsonl")
    second = read_records(ROOT / "results" / "replication.jsonl")
    diff = [len(b["hits"]) - len(a["hits"]) for a, b in zip(r[::3], r[1::3])]
    repl = [sum(1 if k // W in (1, 3) else -1 for k in z["hits"]) for z in second]
    check = {}
    for label, x in [("primary", diff), ("replication", repl)]:
        exact = polynomial_test(x)
        ps = []
        for v in set(x):
            y = x[:]
            y.remove(v)
            ps.append(polynomial_test(y)["p"])
        check[label] = dict(
            all=exact,
            leave_one_out_range=[min(ps), max(ps)],
            paired_signs=polynomial_test([(v > 0) - (v < 0) for v in x]),
        )
    return check


def next_sample():
    _, pairs = audit()
    chain, raw, labels, second, t, e, inner, single = datasets()
    pool = [x for x in pairs if x["eligible_replay"]]
    assert len(pool) == 267 and len({z["end"] for z in pool}) == 267
    assert all(1400 <= r["start"] < r["end"] <= 1916 for r in pool)
    # Planning calculation, not executed. Each block has two equal-cost arms.
    jobs = len(pool) * 2
    total = jobs * 5 * W
    return dict(
        eligible=len(pool),
        expected_per_arm=len(pool) * 5 * W * P,
        all_five=sum(inner[r["end"]] // W in (0, 2, 3, 4, 5) for r in pool),
        no_intervening=sum(r["end"] == r["start"] + 1 for r in pool),
        hashes_if_two_arms=total,
        minutes_5_threads_measured_primary=6597.51 * (jobs / 768) / 60,
        minutes_6_threads_estimated=total / (6 * 19.1e6 * 60),
        jumps_2_5=sum(r["jump"] <= 5 for r in pool),
    )


if __name__ == "__main__":
    results = dict(original=tests(), winning_templates=alternative_null(), planned=next_sample())
    text = json.dumps(results, indent=2) + "\n"
    print(text)
    (HERE / "sensitivity.json").write_text(text)
