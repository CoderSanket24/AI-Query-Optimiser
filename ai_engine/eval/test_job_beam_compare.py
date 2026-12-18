import unittest
from unittest.mock import MagicMock

import job_beam_compare as comparison


class DecisionComparisonTest(unittest.TestCase):
    def test_identical_default_runs_once(self):
        calls = []
        def execute(sql):
            calls.append(sql)
            return 55.5
        rows = comparison.execute_choices({"postgres": "A", "adaptive": "A", "beam": "A"}, execute)
        self.assertEqual(calls, ["A"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["postgres_ms"], 55.5)
        self.assertEqual(rows[0]["adaptive_ms"], rows[0]["beam_ms"])

    def test_alternates_different_orders_and_reuses_fallback(self):
        calls = []
        def execute(sql):
            calls.append(sql)
            return 100 if sql == "a" else 75
        rows = comparison.execute_choices({"postgres": "a", "adaptive": "a", "beam": "b"}, execute)
        self.assertEqual(calls, list("abbaabba"))
        self.assertEqual(comparison.medians(rows), {"postgres":100, "adaptive":100, "beam":75})
        self.assertTrue(all(r["adaptive_ms"]==100 and r["beam_ms"]==75 for r in rows))

    def test_three_distinct_plans_reverse_including_default(self):
        calls = []
        def execute(sql):
            calls.append(sql)
            return 30
        comparison.execute_choices({"postgres": "a","adaptive": "b","beam": "c"}, execute)
        self.assertEqual(calls, list("abccbaabccba"))

    def test_cancellations_leave_median_unknown(self):
        rows = comparison.execute_choices({"postgres":"a","adaptive":"b","beam":"c"},
                                          lambda sql: None if sql == "a" else 47)
        self.assertEqual(comparison.medians(rows), {"postgres":None,"adaptive":47,"beam":47})

    def test_raises_on_non_timing_failures(self):
        cur = MagicMock()
        cur.execute.side_effect = ValueError("missing relation")
        with self.assertRaisesRegex(ValueError, "missing relation"):
            comparison.execute_one(cur, "SELECT 1")
