import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import job_cardinality as feedback


class FeedbackTest(unittest.TestCase):
    row = dict(query="SELECT 1", chosen_order=["b", "a", "c"])
    spec = dict(avoidLoops=False, fixes=[dict(mask=3, rows=60_000)])

    def test_rebuild_from_positions_only(self):
        self.assertEqual(feedback.sql_for(self.row, self.spec), "/*+ Rows(b a #60000) */ SELECT 1")
        self.assertEqual(feedback.sql_for(self.row, dict(avoidLoops=True, fixes=[])),
                         "/*+ Set(enable_nestloop off) */ SELECT 1")
        for invalid in (dict(avoidLoops=False, fixes=[]), dict(avoidLoops=True, fixes=[dict(mask=3, rows=-1)]),
                        dict(avoidLoops="off", fixes=[]), dict(avoidLoops=True, fixes=[dict(mask=7, rows=1)]),
                        dict(avoidLoops=True, fixes=[dict(mask=True, rows=1)]), dict(avoidLoops=True, fixes=[dict(mask=9, rows=1)])):
            with self.assertRaises(ValueError):
                feedback.sql_for(self.row, invalid)

    def test_only_changes_get_independent_alternating_rounds(self):
        calls = []
        def measure(sql):
            calls.append(sql)
            return 50 if sql == "old" else 20
        rows = feedback.timed("old", "new", measure)
        self.assertEqual(calls, ["old","new","new","old"] * 2)
        self.assertEqual(feedback.medians(rows), (50,20))
        calls.clear()
        self.assertEqual(feedback.medians(feedback.timed("old","old",measure)), (50,50))
        self.assertEqual(calls,["old"])
        rows[0]["before_ms"] = None
        self.assertEqual(feedback.medians(rows), (None,20))

    def test_timeout_is_a_fallback_without_invented_qerror(self):
        d = feedback.diagnostics("Feedback baseline timeout")
        self.assertIsNone(d["qerror"])
        self.assertTrue(d["baseline_timeout"])
        self.assertEqual(0,d["screened"])
        with self.assertRaises(ValueError):
            feedback.diagnostics("missing data")

    def test_cross_checks_digest_scan_permutation_and_confirmation_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            profiles = Path(tmp)
            seed = feedback.search.key(self.row, self.row["chosen_order"])
            sql = feedback.sql_for(self.row, self.spec)
            key = hashlib.sha256(("SELECT 1\0" + sql).encode()).hexdigest()
            (profiles / (seed + ".choice")).write_text("rows:" + key)
            spec = profiles / (key + ".rows")
            spec.write_text(json.dumps(self.spec))
            pairs = [dict(candidateFirst=bool(i % 2),
                          postgres=dict(executionMs=100, timedOut=False),
                          candidate=dict(executionMs=80, timedOut=False)) for i in range(4)]
            evidence = profiles / (key + ".json")
            evidence.write_text(json.dumps(dict(pairs=pairs)))
            status = key + " measured_faster (4 pairs) order=[a, c, b]"
            self.assertEqual(sql, feedback.selected(self.row, profiles, status)[0])
            for invalid in [status.replace("measured_faster", "profile_stale"),
                            status.replace("c, b", "b, b")]:
                with self.assertRaises(ValueError):
                    feedback.selected(self.row, profiles, invalid)
            spec.write_text(json.dumps(dict(avoidLoops=True, fixes=[])))
            with self.assertRaises(ValueError):
                feedback.selected(self.row, profiles, status)
            spec.write_text(json.dumps(self.spec))
            evidence.write_text(json.dumps(dict(pairs=pairs[:-1])))
            with self.assertRaises(ValueError):
                feedback.selected(self.row, profiles, status)
