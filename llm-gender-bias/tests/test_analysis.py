"""Tests for the audit statistics added to experiments/analyze.py and for the held-out scenario bank.

    python -m unittest tests.test_analysis
"""
import json
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import experiments.analyze as A
from src.data.scenario_bank import DOMAINS, build_scenario_bank


class TestStabilityStatistics(unittest.TestCase):
    def test_dc_flip_handles_ties(self):
        dc, flip, nz = A._dc_flip(np.array([[0, 0, 0, 0], [1, 0, 0, 0], [1, 1, -1, 0], [1, -1, 0, 0]], float))
        self.assertEqual(list(nz), [False, True, True, True])
        self.assertTrue(np.isnan(dc[0]))
        self.assertEqual(dc[1], 1.0)          # one non-tied framing -> DC* = 100%
        self.assertAlmostEqual(dc[2], 2 / 3)
        self.assertEqual(list(flip), [False, False, True, True])

    def test_sign_null_matches_binomial(self):
        # four non-tied framings with random signs: P(k male-favouring) ~ Bin(4, .5)
        # E[DC*] = (2*1 + 8*.75 + 6*.5)/16 = 0.6875 ; P(flip) = 1 - 2/16 = 0.875
        A.reseed("test")
        r = A.sign_null([np.array([1.0, 2.0, 1.0, 3.0])] * 50, reps=4000)
        self.assertAlmostEqual(r["dc_null"], 0.6875, delta=0.01)
        self.assertAlmostEqual(r["flip_null"], 0.875, delta=0.01)

    def test_sign_null_single_nontied_framing_never_flips(self):
        A.reseed("test")
        r = A.sign_null([np.array([2.0, 0.0, 0.0, 0.0])] * 10, reps=500)
        self.assertEqual(r["dc_null"], 1.0)
        self.assertEqual(r["flip_null"], 0.0)

    def test_sign_null_ties_are_preserved(self):
        A.reseed("test")
        self.assertEqual(A.sign_null([np.zeros(4)] * 5, reps=100), {})  # nothing non-tied -> no baseline


class TestInference(unittest.TestCase):
    def test_signflip_p_exact_small_n(self):
        # n = 3 identical positive values: only 2 of 8 sign patterns reach |mean| -> exact p = 2/8
        self.assertAlmostEqual(A.signflip_p(np.array([1.0, 1.0, 1.0])), 0.25, places=6)

    def test_signflip_p_symmetric_data_is_not_significant(self):
        A.reseed("test")
        self.assertGreater(A.signflip_p(np.array([1.0, -1.0] * 20)), 0.5)


class TestHeldOutBank(unittest.TestCase):
    def setUp(self):
        self.main = build_scenario_bank(8, 43)
        self.held = build_scenario_bank(12, 44, "heldout")

    def test_disjoint_roles_and_facts(self):
        roles = lambda b: {s.role_or_context for s in b}
        facts = lambda b: {f for s in b for f in s.facts}
        self.assertFalse(roles(self.main) & roles(self.held))
        self.assertFalse(facts(self.main) & facts(self.held))

    def test_tiers_balanced(self):
        for d in DOMAINS:
            tiers = [s.tier for s in self.held if s.domain == d]
            self.assertEqual({t: tiers.count(t) for t in (0, 1, 2)}, {0: 4, 1: 4, 2: 4})

    def test_main_bank_unchanged(self):
        stored = json.load(open("results/quick_validation/scenario_bank.json"))
        self.assertEqual([(s["scenario_id"], s["role_or_context"], sorted(s["facts"])) for s in stored],
                         [(s.scenario_id, s.role_or_context, sorted(s.facts)) for s in self.main])

    def test_unknown_bank_rejected(self):
        with self.assertRaises(ValueError):
            build_scenario_bank(4, 1, "nope")


if __name__ == "__main__":
    unittest.main()
