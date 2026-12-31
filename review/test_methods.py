"""Falsification and exact small-state tests. Run with python review/test_methods.py."""

from collections import Counter
from fractions import Fraction
from itertools import combinations, product
import unittest
from unittest.mock import patch
import random

from audit_replay import polynomial_test, clock_test, occupancy
from helix_audit import graph
from raw import W, D1, from_disk, prefix, sha, chain_check
import six_headers
from clock_check import dist_test
from evidence import signflip
from headers import make


class ExactTests(unittest.TestCase):
    def test_twin_track_bound(self):
        from twin import track_support, maximum_test, sizes

        rng = random.Random(1400)
        for _ in range(15):
            sample = [
                dict(
                    component=k,
                    color=rng.randint(0, 1),
                    control=rng.randint(0, 3),
                    early=rng.randint(0, 2),
                )
                for k in range(6)
                for event in range(3)
            ]
            expected = Counter()
            largest = Fraction()
            least = 1000
            width = max(abs(r["control"] - r["early"]) for r in sample)
            for flips in product((0, 1), repeat=6):
                diff = [
                    r["control"] - r["early"] for r in sample if r["color"] == flips[r["component"]]
                ]
                least = min(least, len(diff))
                hist = Counter(abs(v) for v in diff)
                expected[(sum(diff), *[hist[k] for k in range(1, width + 1)])] += 1
                result = signflip(diff)
                largest = max(largest, Fraction(result["favorable"], result["possible"]))
            self.assertEqual(expected, track_support(sample))
            self.assertEqual(sizes(sample)["min_per_track"], least)
            actual = maximum_test(sample)
            self.assertEqual(largest, Fraction(actual["numerator"], actual["denominator"]))

    def test_twin_binomial(self):
        from twin import K, P, binom_tail
        import scipy.stats

        for n in (1, 12, 63, 121):
            for k in (0, 1, 2, 5, 8, 12, 20, 25):
                a = binom_tail(n * K, k)
                b = scipy.stats.binom.cdf(k, n * K, P)
                self.assertAlmostEqual(a / b, 1.0, places=6)

    def test_signflip(self):
        # Zeros, repeated weights, mixed signs, both possible directions.
        for values in product((-2, -1, 0, 1, 2), repeat=5):
            w = [abs(v) for v in values if v]
            scores = [sum(a * b for a, b in zip(w, s)) for s in product((-1, 1), repeat=len(w))]
            num = sum(v >= sum(values) for v in scores)
            a, b = polynomial_test(values), signflip(values)
            self.assertEqual((num, len(scores)), (a["numerator"], a["denominator"]))
            self.assertEqual((num, len(scores)), (b["favorable"], b["possible"]))

    def test_interaction(self):
        rng = random.Random(54316)
        for _ in range(24):
            groups = [[rng.randint(-3, 3) for i in range(4)] for r in range(4)]
            obs = sum(b + c - a - d for a, b, c, d in groups)
            splits = list(combinations(range(4), 2))
            scores = [
                sum(
                    x if j in group else -x
                    for row, group in zip(groups, perm)
                    for j, x in enumerate(row)
                )
                for perm in product(splits, repeat=4)
            ]
            num = sum(v >= obs for v in scores)
            result = dist_test(groups)
            self.assertEqual(
                (obs, num, len(scores)), (result["observed"], result["tail"], result["total"])
            )
            # The second implementation includes another 24 neutral strata.
            bins = Counter()
            for k, row in enumerate(groups):
                for j, value in enumerate(row, 5):
                    bins[2000 + 500 * k, j, -11] = max(value, 0)
                    bins[2000 + 500 * k, j, -12] = max(-value, 0)
            second = clock_test(bins)
            self.assertEqual(second["observed"], obs)
            self.assertEqual(Fraction(num, len(scores)), Fraction(second["tail"], second["total"]))

    def test_occupancy(self):
        jumps = [1, 1, 2, 3, 3, 3, 4, 5, 6, 6, 6, 6, 7]
        flags = [int(i in (0, 1, 3, 4, 8)) for i in range(len(jumps))]
        cases = list(combinations(range(len(jumps)), sum(flags)))
        at_most_three = sum(len({jumps[i] for i in idx}) <= 3 for idx in cases)
        self.assertEqual(
            occupancy(jumps, flags)["conditional_probability"], at_most_three / len(cases)
        )

    def test_graph(self):
        # Include equal counter values, which cannot share a rising track.
        valid = invalid = 0
        for v in product(range(4), repeat=5):
            assignments = []
            for colors in product(range(2), repeat=len(v) - 1):
                colors = (0,) + colors
                paths = [[i for i, c in enumerate(colors) if c == j] for j in (0, 1)]
                links = {(a, b) for path in paths for a, b in zip(path, path[1:])}
                if all(v[a] < v[b] for a, b in links):
                    assignments.append(links)
            if not assignments:
                with self.assertRaises(AssertionError):
                    graph(list(range(len(v))), v)
                invalid += 1
                continue
            s, f, _, _ = graph(list(range(len(v))), v)
            self.assertEqual(s["assignments"], len(assignments))
            self.assertEqual(set(f), set.intersection(*assignments))
            valid += 1
        self.assertTrue(valid and invalid)


class DataChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.headers, cls.coins = from_disk()

    def test_chain_rejects_damage(self):
        chain_check(self.headers)
        bad = bytearray(self.headers)
        bad[80 * 1400 + 68] ^= 1
        with self.assertRaises(AssertionError):
            chain_check(bad)

    def test_alternative_rejects_damage(self):
        cases = list(six_headers.CASES)
        h, actual, other, pub = cases[0]
        cases[0] = (h, actual, "00000000", pub)
        with patch.object(six_headers, "CASES", cases):
            with self.assertRaises(AssertionError):
                six_headers.proof(verbose=False)

    def test_prefix_at_counter_boundaries(self):
        from common import e

        seen = set()
        for i, coin in self.coins.items():
            if i < 2000 or i >= 16000 or int(e[i]) not in (2, 127, 128, 129, 255, 256, 257):
                continue
            seen.add(int(e[i]))
            for dt in (-11, 11, -12):
                rebuilt = prefix(self.headers[i * 80 : (i + 1) * 80], coin, -1, dt)
                self.assertEqual(rebuilt, make(i, -1, dt)[:76])
        self.assertEqual(seen, {2, 127, 128, 129, 255, 256, 257})

    def test_six_headers(self):
        points, top, bottom, gap = six_headers.proof(self.headers, False)
        self.assertTrue(top < Fraction(4, 10) < 6 < bottom and gap > W / 8)
        for i, header, k, digest in six_headers.CASES:
            self.assertEqual(self.headers[i * 80 : (i + 1) * 80].hex(), header)
            self.assertLessEqual(int.from_bytes(sha(bytes.fromhex(header[:152] + k)), "little"), D1)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O.")
    unittest.main(verbosity=2)
