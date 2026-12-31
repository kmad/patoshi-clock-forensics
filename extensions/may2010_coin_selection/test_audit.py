"""Independent small-case and output checks. Run with the same Python -B -S."""
import csv
import hashlib
import itertools
import json
import math
import unittest
from collections import Counter
from fractions import Fraction

import audit_may2010 as audit

R = json.loads((audit.HERE / "results.json").read_text())


def rational(record):
    return Fraction(record["numerator"], record["denominator"])


class ExactTests(unittest.TestCase):
    def test_hypergeometric_by_enumeration(self):
        for n in range(1, 9):
            for k in range(n+1):
                for draw in range(n+1):
                    counts = [sum(h < k for h in ix) for ix in itertools.combinations(range(n), draw)]
                    for x in range(draw+2):
                        p = Fraction(sum(i >= x for i in counts), len(counts))
                        self.assertEqual(rational(audit.hg(n, k, draw, x)), p)
                        if x in counts:
                            f = audit.fisher(x, draw, k-x, n-draw)
                            self.assertEqual(rational(f["greater"]), p)
                            freq = Counter(counts)
                            self.assertEqual(rational(f["two_sided"]),
                                             Fraction(sum(v for v in freq.values() if v <= freq[x]),
                                                      len(counts)))

    def test_height_scan_independent_dp(self):
        # Scan from newest to oldest. Count paths with exactly 6 missing items
        # whose nominal one-sided probability NEVER reaches the observed 5/51.
        # Here we sample a prefix of size j from a population with 6 misses,
        # the transpose of the evaluator's hypergeometric table.
        n, k = 18, 6
        counts = Counter({0: 1})
        for j in range(1, n+1):
            updated = Counter()
            for seen in range(max(0, j-(n-k)), min(k, j)+1):
                tail = Fraction(sum(math.comb(k, m)*math.comb(n-k, j-m)
                                    for m in range(seen, min(j, k)+1)), math.comb(n, j))
                if tail > Fraction(5, 51):
                    updated[seen] = counts[seen] + counts[seen-1]
            counts = updated
        p = 1 - Fraction(counts[k], math.comb(n, k))
        self.assertEqual(p, rational(R["cutoff_and_slots"]["p_min_fisher_scanning_all_height_splits"]))
        self.assertEqual(p, Fraction(4271, 18564))

    def test_fair_decision_law(self):
        q = R["stochastic_selector"]
        # Enumerate every 18-bit S11 tape. Only the first ten heads matter.
        good = sum(mask.bit_count() >= 10 for mask in range(1 << 18))
        r = sum(mask.bit_count() >= 2 for mask in range(1 << 8))
        self.assertEqual(Fraction(good * r, 1 << 26), rational(q["p_both_spends_within_18"]))
        pairs = 0
        for m1, m2 in itertools.product(range(8), repeat=2):
            left = [i for i in range(3) if not (m1 & (1 << i))]
            chosen = [v for i, v in enumerate(left) if m2 & (1 << i)][:2]
            pairs += chosen == [0, 2]
        self.assertEqual(Fraction(pairs, 64), rational(q["p_S12_takes_1_and_3_after_S11_marginal_over_2"]))
        # Recompute calibrated post-cutoff test from the two fixed height ranks.
        self.assertEqual(rational(q["conditional_skip_tests"]["J11_18_J12_2"]["post_cutoff_skips"]),
                         Fraction(math.comb(15, 9), math.comb(17, 9)))

    def test_selector_against_all_small_bit_tapes(self):
        pool = [audit.Credit(str(i), 50, i) for i in range(6)]
        for mask in range(64):
            def include(_, c):
                return bool(mask & (1 << c.ptr))
            chosen, reps = audit.selector(pool, 150, include)
            # Include in descending pointer order, then complement in the same
            # order if needed. The final vin order is ascending.
            expected = sorted(pool, key=lambda c: (include(1, c), c.ptr), reverse=True)[:3]
            self.assertEqual(chosen, sorted(expected, key=lambda c: c.ptr))
            self.assertEqual(reps, 1)

    def test_selector_special_branches(self):
        x = audit.Credit("ff00", 50, 1)
        y = audit.Credit("00ff", 50, 2)
        one = audit.Credit("0200", 10, 3)
        def never(*args):
            self.fail("Expected immediate return without any draw")
        self.assertEqual(audit.selector([x, y], 50, never), ([y], 0))
        self.assertEqual(audit.selector([one, x, y], 20, never), ([y], 0))
        self.assertEqual(audit.selector([x, y], 100, never), ([x, y], 0))
        self.assertEqual(audit.selector([x, y], 101, never), ([], 0))
        self.assertEqual(audit.reversed_key(x.key), b"\x00\xff")
        self.assertLess(audit.reversed_key(x.key), audit.reversed_key(y.key))

    def test_helix_dp_against_enumerated_covers(self):
        q = list(range(8))
        stamp = [0, 50, 200, 600, 1050, 1200, 1900, 2400]
        for en in ([1, 4, 3, 6, 5, 8, 7, 9], [1, 1, 2, 3, 4, 7, 10, 9], list(range(8))):
            for a, b in [(1, 2), (2, 6), (1, 7)]:
                scores = {"same": [], "opposite": []}
                for rest in itertools.product((0, 1), repeat=7):
                    labels = (0,) + rest
                    groups = [[i for i in q if labels[i] == k] for k in (0, 1)]
                    if not all(groups):
                        continue
                    edges = [e for strand in groups for e in itertools.pairwise(strand)]
                    if any(en[i] >= en[j] for i, j in edges):
                        continue
                    misses = sum(not 299 <= stamp[j]-stamp[i]-11.1*(en[j]-en[i]) <= 1501
                                 for i, j in edges)
                    scores["same" if labels[a] == labels[b] else "opposite"].append(misses)
                actual = audit.helix_optima(q, en, stamp, a, b)
                for label, costs in scores.items():
                    score = min(costs, default=None)
                    self.assertEqual(actual[label], dict(min_misses=score, covers=costs.count(score)))


class OutputTests(unittest.TestCase):
    def test_inventory_and_available_pool(self):
        choices = R["stochastic_selector"]["unobserved_membership"]
        self.assertEqual(choices["total_matched"], 64)
        for row in choices["by_count"]:
            n = row["gaps_present"]
            self.assertEqual(row["inventories_matched"], math.comb(6, n))
            self.assertEqual(rational(row["p_specific_prefixes_per_inventory"]),
                             Fraction(1, 2**(14+n)))
        left = R["concentration"]["populations"]["all"]["available_50_before_S11"]
        extended = R["verification"]["extended_maturity_check"]["union_before_S11"]
        self.assertEqual(extended["ranks"], left["selected"]["union"]["ranks"])
        self.assertEqual(extended["exact_50_available"] - left["N"], 666)
        item, = extended["mature_above_55000_ahead_of_last_selected_including_spent"]
        self.assertEqual((item["height"], item["prior_spend"]), (55146, 55411))

    def test_report_rank_tables(self):
        text = (audit.HERE / "REPORT.md").read_text()
        tables = [line for line in text.splitlines() if line.startswith("| ")]
        def parts(line):
            return [s.strip().strip("*").strip(chr(96)) for s in line.strip("|").split("|")]
        def table_at(header, size):
            start = next(i for i, row in enumerate(tables) if row.startswith(header))
            return list(map(parts, tables[start+1:start+1+size]))
        for row, r in zip(table_at("| Grogan | All", 18), R["grogan_top18"], strict=True):
            role = r["status_through_56180"]
            self.assertEqual(row, [str(r["rank_grogan"]), str(r["rank_all"]),
                                   str(r["rank_bensig"] or "—"), f"{r['height']:,}",
                                   r["reversed_hex"][:10], f"{r['numeric_asc_grogan']:,}",
                                   "Skip" if role == "not_spent_through_S12" else role])
        global_rows = table_at("| Rank | Height | Status", 20)
        for i, r in enumerate(R["all_top40"]):
            j = 3*(i//20)
            label = r["status_through_56180"]
            if label == "spent_before":
                label = f"Spent {r['first_spend_through_56180']:,}"
            elif label == "not_spent_through_S12":
                label = "Skip" if r["rank_grogan"] else "Other"
            self.assertEqual(global_rows[i%20][j:j+3], [str(i+1), f"{r['height']:,}", label])

    @unittest.skipUnless((audit.HERE / "ranks.csv").exists(), "Requires generated ranks.csv (`python3 audit_may2010.py`)")
    def test_csv_and_unsorted_source_txids(self):
        with (audit.HERE / "ranks.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 55000)
        self.assertEqual({int(r["height"]) for r in rows}, set(range(1, 55001)))
        for key, size in [("all", 55000), ("grogan", 22368), ("bensig", 21953)]:
            inside = [r for r in rows if r["rank_"+key]]
            ordered = sorted(inside, key=lambda r: int.from_bytes(bytes.fromhex(r["cb_txid"]), "little"),
                             reverse=True)
            self.assertEqual([int(r["rank_"+key]) for r in ordered], list(range(1, size+1)))
            numeric = sorted(inside, key=lambda r: r["cb_txid"])
            self.assertEqual([int(r["numeric_asc_"+key]) for r in numeric], list(range(1, size+1)))
        self.assertEqual([int(r["height"]) for r in rows[:40]], R["windows"]["all_top40"]["heights_in_order"])
        self.assertEqual([int(r["height"]) for r in rows if r["rank_grogan"] and
                          int(r["rank_grogan"]) <= 18 and not r["first_spend_through_56180"]],
                         [16914, 15449, 1603, 12328, 46164, 29812])

    @unittest.skipUnless((audit.LEDGER / "satoshi_summary_exact.json").exists(), "Requires `python3 scripts/acquire_data.py --download`")
    def test_direct_archived_vin_parse(self):
        evidence = json.loads((audit.LEDGER / "satoshi_summary_exact.json").read_text())["evidence"]
        for which, expected in [("S11", [18, 17, 16, 13, 11, 8, 7, 5, 4, 2]), ("S12", [3, 1])]:
            result = R["transactions"][which]
            raw = bytes.fromhex(evidence["canonical"][result["txid"]]["hex"])
            self.assertEqual(hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex(), result["txid"])
            self.assertEqual(raw[4], len(expected))
            pos = 5
            vin = []
            for _ in expected:
                vin.append(raw[pos:pos+32])
                self.assertEqual(raw[pos+32:pos+36], bytes(4))
                self.assertLess(raw[pos+36], 253)
                pos += 41+raw[pos+36]
            self.assertEqual(raw[pos], 1)
            self.assertEqual(int.from_bytes(raw[pos+1:pos+9], "little"), len(expected)*5_000_000_000)
            self.assertEqual([i[::-1].hex() for i in vin], result["funding_txids"])
            self.assertEqual(vin, sorted(vin))
            self.assertEqual(expected, result["wire_desc_ranks_in_vin_order"]["grogan"])

    def test_control_and_report_margins(self):
        with (audit.HERE / "pre_may_controls.csv").open() as f:
            data = list(csv.DictReader(f))
        self.assertEqual(len(data), 625)
        self.assertTrue(all(int(row["height"]) < 56173 for row in data))
        ten = [r for r in data if r["k"] == "10"]
        self.assertEqual((len(ten), sum(r["wire_asc"] == "True" for r in ten)), (27, 14))
        q = R["concentration"]["populations"]["grogan"]["static"]["selected"]["union"]
        self.assertEqual(rational(q["p_max_rank_le_observed"]),
                         math.prod(Fraction(18-i, 22368-i) for i in range(12)))
        self.assertEqual(rational(q["p_max_rank_given_all_suffix_ff"]),
                         math.prod(Fraction(18-i, 83-i) for i in range(12)))
        self.assertEqual(rational(R["collision_by_era"]["p"]), Fraction(1, 315))


if __name__ == "__main__":
    unittest.main(verbosity=2)

