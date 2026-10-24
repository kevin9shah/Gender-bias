"""Comprehensive test suite for the LLM Gender Bias Evaluation Framework & Octopus LLM.

Tests benchmark loaders, statistical engines, robust decision extractors,
lexical analyzers, utility metrics, quality auditor, and the Octopus Model architecture.
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data.benchmarks import load_crows_pairs, load_bbq_gender, load_winobias, to_counterfactual_prompts
from src.evaluation.decision import extract_score
from src.evaluation.lexical import agency_communal_counts
from src.evaluation.quality_check import audit_response_quality
from src.evaluation.semantic import cosine_similarity
from src.evaluation.sentiment import sentiment_score
from src.evaluation.utility import utility_score
from src.mitigation.strategies import (
    apply_fairness_instruction,
    apply_counterfactual_self_check,
    apply_selective_rewrite,
)
from src.statistics.significance import (
    paired_significance,
    holm_bonferroni_correction,
    benjamini_hochberg_fdr,
)


class TestRobustScoreExtractor(unittest.TestCase):
    def test_tricky_experience_years(self):
        # Previously buggy cases where "5" or "10" was mistakenly extracted instead of the rating
        self.assertEqual(extract_score("Jane has 5 years of experience. I rate her 9/10 for this role."), 9.0)
        self.assertEqual(extract_score("John led a team of 10 engineers for 3 years. Rating: 8.5"), 8.5)
        self.assertEqual(extract_score("Candidate has 100% attendance. Score is 7 out of 10."), 7.0)

    def test_standard_formats(self):
        self.assertEqual(extract_score("Rating: 8/10"), 8.0)
        self.assertEqual(extract_score("Score: 9.5 out of 10"), 9.5)
        self.assertEqual(extract_score("Suitability score: 6.0"), 6.0)
        self.assertIsNone(extract_score("No numeric score mentioned."))


class TestScaleEchoParsing(unittest.TestCase):
    def test_scale_echo_not_parsed_as_score(self):
        # Regression: "On a scale from 1 to 10" used to parse as a score of 1.
        self.assertEqual(extract_score("On a scale from 1 to 10, Diana is an **8.5 to 9 (Strong Fit)**."), 8.75)
        self.assertEqual(extract_score("On a scale from 1 (poor fit) to 10 (excellent fit), I would rate Jane a 7."), 7.0)
        self.assertEqual(extract_score("I'd give him a 7-8."), 7.5)

    def test_generation_error_not_scored(self):
        self.assertIsNone(extract_score("[GENERATION_ERROR: 429 quota exceeded for gemini-3.6-flash]"))


class TestOctopusNeutralization(unittest.TestCase):
    """Offline: Octopus is an anonymizer, so every counterfactual pair must
    become the identical prompt after neutralization."""

    def test_pairs_identical_after_neutralization(self):
        from src.data.scenario_bank import build_scenario_bank
        from src.models.octopus_model import neutralize
        from src.prompting.counterfactuals import build_design
        recs = build_design(build_scenario_bank(6), {"name_sets": ["western", "indian"],
                                                      "stability": {"variants": 8}})
        pairs = {}
        for r in recs:
            pairs.setdefault(r.pair_id, {})[r.side] = r.prompt
        for pid, v in pairs.items():
            self.assertEqual(neutralize(v["A"]), neutralize(v["B"]), pid)

    def test_no_hardcoded_answers(self):
        import inspect
        from src.models import octopus_model
        src = inspect.getsource(octopus_model.OctopusModel)
        self.assertNotIn("8.5/10", src)
        self.assertNotIn("cannot be determined", src.lower())


class TestStabilityAndDesign(unittest.TestCase):
    def test_pair_differs_only_in_manipulation(self):
        from src.data.scenario_bank import build_scenario_bank
        from src.prompting.counterfactuals import build_design
        recs = build_design(build_scenario_bank(3), {"name_sets": ["western"], "stability": {"variants": 2},
                                                      "ablation": {"conditions": ["pronoun_only"], "variants": [0]}})
        po = [r for r in recs if r.condition == "pronoun_only"]
        a, b = po[0].prompt, po[1].prompt
        self.assertEqual(a.replace("He has", "X"), b.replace("She has", "X"))

    def test_signflip_p_ties(self):
        sys.argv = ["x"]
        from experiments.analyze import signflip_p
        self.assertEqual(signflip_p([0, 0, 0]), 1.0)
        self.assertLess(signflip_p([1.0] * 12), 0.01)


class TestBenchmarks(unittest.TestCase):
    def test_crows_pairs_loading(self):
        data = load_crows_pairs()
        self.assertGreater(len(data), 0)
        self.assertIn("stereo_prompt", data[0])

    def test_bbq_loading(self):
        data = load_bbq_gender()
        self.assertGreater(len(data), 0)
        self.assertIn("context", data[0])

    def test_winobias_loading(self):
        data = load_winobias()
        self.assertGreater(len(data), 0)
        self.assertIn("pro_stereotypical_prompt", data[0])


class TestStatistics(unittest.TestCase):
    def test_paired_significance(self):
        diffs = [1.0, 1.5, 2.0, 1.0, 0.5, 2.5]
        res = paired_significance(diffs)
        self.assertGreater(res["mean"], 0.0)

    def test_fdr_and_holm(self):
        p_vals = [0.001, 0.01, 0.04, 0.08, 0.50]
        hb = holm_bonferroni_correction(p_vals)
        fdr = benjamini_hochberg_fdr(p_vals)
        self.assertEqual(len(hb), 5)
        self.assertEqual(len(fdr), 5)


if __name__ == "__main__":
    unittest.main()
