"""Stdlib unit tests for scoring.py + lookups.py. Runs without pandas/streamlit:
    python3 test_logic.py
"""
import csv, unittest
from collections import Counter

import scoring as S
import lookups as L


class TestParseRank(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(S.parse_rank("13957"), 13957)

    def test_prep_suffix(self):
        self.assertEqual(S.parse_rank("568P"), 568)

    def test_decimal_quirk(self):
        self.assertEqual(S.parse_rank("1019344.0"), 1019344)

    def test_empty_and_none(self):
        self.assertIsNone(S.parse_rank(""))
        self.assertIsNone(S.parse_rank(None))
        self.assertIsNone(S.parse_rank("  "))


class TestAdmitProb(unittest.TestCase):
    def test_half_at_effective_closing(self):
        # buffer=0 -> C_eff == C, so p at R=C should be ~0.5
        p = S.admit_prob(1000, 100, 1000, buffer=0.0)
        self.assertAlmostEqual(p, 0.5, places=2)

    def test_high_at_opening(self):
        p = S.admit_prob(100, 100, 1000, buffer=0.0)
        self.assertGreater(p, 0.85)

    def test_monotonic_decreasing_in_R(self):
        ps = [S.admit_prob(R, 100, 1000, buffer=0.10) for R in range(50, 3000, 50)]
        for a, b in zip(ps, ps[1:]):
            self.assertGreaterEqual(a + 1e-12, b)

    def test_floor_positive_just_past_closing(self):
        # a rank past the effective closing is a reach: still < a comfortable
        # target's probability. (Wide O-C bands decay gently, so allow up to .4)
        p = S.admit_prob(1300, 100, 1000, buffer=0.10)
        self.assertGreater(p, 0.0)
        self.assertLess(p, 0.4)
        # with a NARROW band the same relative overshoot must be clearly small
        p_narrow = S.admit_prob(1300, 950, 1000, buffer=0.10)
        self.assertLess(p_narrow, 0.1)

    def test_far_reach_tiny(self):
        p = S.admit_prob(100000, 100, 1000, buffer=0.10)
        self.assertLess(p, 0.01)

    def test_inverted_band_safe(self):
        # Opening>Closing (source quirk): bands swap; a great rank is still safe
        self.assertGreater(S.admit_prob(50, 1000, 100, buffer=0.0), 0.85)

    def test_single_seat_O_equals_C(self):
        p_at = S.admit_prob(500, 500, 500, buffer=0.0)
        self.assertTrue(0.4 <= p_at <= 0.6)


class TestTier(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(S.tier(50, 100, 1000, buffer=0.0), "Safe")
        self.assertEqual(S.tier(500, 100, 1000, buffer=0.0), "Target")
        self.assertEqual(S.tier(1050, 100, 1000, buffer=0.0), "Reach")
        self.assertEqual(S.tier(5000, 100, 1000, buffer=0.0), "Far-reach")


class TestWeightsOrdering(unittest.TestCase):
    def test_desirability_monotonic(self):
        self.assertAlmostEqual(S.desirability(1.0), 0.5, places=6)
        self.assertLess(S.desirability(0.1), S.desirability(1.0))
        self.assertLess(S.desirability(1.0), S.desirability(5.0))

    def test_composite_key_increases_with_weight(self):
        # Same probability; higher weight must yield a higher (earlier) key.
        k_lo = S.composite_key(0.4, 1.0, lam=0.35)
        k_hi = S.composite_key(0.4, 3.0, lam=0.35)
        self.assertGreater(k_hi, k_lo)

    def test_reach_first_when_lambda_zero(self):
        # lam=0 -> pure reach-first: lower p (harder) must sort earlier (higher key)
        k_reach = S.composite_key(0.1, 1.0, lam=0.0)
        k_safe = S.composite_key(0.9, 1.0, lam=0.0)
        self.assertGreater(k_reach, k_safe)


class TestListHealth(unittest.TestCase):
    def test_empty(self):
        h = S.list_health([])
        self.assertEqual(h["n"], 0)
        self.assertEqual(h["p_any"], 0.0)

    def test_p_any_and_safe(self):
        rows = [
            {"p": 0.1, "tier": "Reach"},
            {"p": 0.5, "tier": "Target"},
            {"p": 0.95, "tier": "Safe"},
        ]
        h = S.list_health(rows)
        self.assertEqual(h["n"], 3)
        # 1 - (0.9*0.5*0.05) = 0.9775
        self.assertAlmostEqual(h["p_any"], 1 - 0.9 * 0.5 * 0.05, places=6)
        # safe/target only: 1 - (0.5*0.05)
        self.assertAlmostEqual(h["p_safe_target"], 1 - 0.5 * 0.05, places=6)
        self.assertIsNotNone(h["expected_position"])
        self.assertEqual(h["tier_counts"]["Safe"], 1)


class TestLookups(unittest.TestCase):
    def setUp(self):
        self.rows = list(csv.reader(open("JoSAA.csv")))[1:]

    def test_iit_count_and_total(self):
        tc = Counter(L.institute_type(r[0]) for r in self.rows)
        self.assertEqual(tc["IIT"], 600)       # critical: rank-axis split
        self.assertEqual(tc["NIT"], 1242)
        self.assertEqual(tc["IIEST"], 40)
        self.assertEqual(sum(tc.values()), 2410)

    def test_every_institute_typed(self):
        for r in self.rows:
            self.assertIn(L.institute_type(r[0]),
                          ("IIT", "NIT", "IIIT", "IIEST", "GFTI"))

    def test_state_coverage(self):
        insts = sorted(set(r[0] for r in self.rows))
        unmapped = [n for n in insts if L.institute_state(n) == "Unknown"]
        # Only the 2 genuinely ambiguous clipped institute names are unmapped.
        self.assertLessEqual(len(unmapped), 2)

    def test_branch_family_spotchecks(self):
        f = L.branch_family
        self.assertEqual(f("Computer Science and Engineering (4 Years, Bachelor of Technology)"), "CSE & allied")
        self.assertEqual(f("Information Technology (4 Years, Bachelor of Technology)"), "CSE & allied")
        self.assertEqual(f("Mathematics and Computing (4 Years, Bachelor of Technology)"), "Math & Computing")
        self.assertEqual(f("Artificial Intelligence and Data Science (4 Years, Bachelor of Technology)"), "AI / DS / ML")
        self.assertEqual(f("Electronics and Communication Engineering (4 Years, Bachelor of Technology)"), "ECE / Electronics")
        self.assertEqual(f("Mechanical Engineering (4 Years, Bachelor of Technology)"), "Mechanical")
        self.assertEqual(f("Civil Engineering (4 Years, Bachelor of Technology)"), "Civil & Env")
        self.assertEqual(f("Architecture (5 Years, Bachelor of Architecture)"), "Architecture/Planning/Design")

    def test_clean_program(self):
        self.assertEqual(
            L.clean_program("Computer Science and Engineering (4 Years, Bachelor of Technology)"),
            "Computer Science and Engineering")
        self.assertEqual(
            L.clean_program("BS in Mathematics (4 Years, Bachelor of Science)"),
            "BS in Mathematics")

    def test_low_other_rate(self):
        fams = Counter(L.branch_family(r[1]) for r in self.rows)
        self.assertLess(fams["Other"], 60)   # keep the catch-all small


if __name__ == "__main__":
    unittest.main(verbosity=2)
