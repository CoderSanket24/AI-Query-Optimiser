import json
import unittest

import job_beam as beam


class BeamBenchmarkTest(unittest.TestCase):
    def test_entire_job_corpus_is_matched_to_frozen_inputs(self):
        jobs = beam.workload()
        self.assertEqual(113, len(jobs))
        self.assertEqual(33, len({q[:-1] for q, _ in jobs}))
        self.assertEqual(5, sum(bool(row["preferred_order"]) for _, row in jobs))
        self.assertEqual({"adaptive", "beam"}, set(beam.modes(0)))
        self.assertEqual(beam.modes(0)[::-1], beam.modes(1))
        rows = json.loads(beam.MANIFEST.read_text())
        for invalid in [rows[:-1], rows + rows[:1], rows[1:] + rows[1:2],
                        [dict(rows[0], sql_sha256="0" * 64)] + rows[1:]]:
            with self.assertRaises(ValueError):
                beam.workload(invalid)

    def test_logs_separate_beam_and_legacy_winners_and_count_screen_timeouts(self):
        log = """Search abc distinct plans=61 generated=64 legacy=32
Screening candidates=8 beam_only=2
Adaptive round=1 candidates=8 deadline_ms=3000 reverse=false
Adaptive PostgreSQL Timing[executionMs=null, timedOut=true]
Adaptive [a, b] Timing[executionMs=1600.0, timedOut=false]
Adaptive screening_ms=2950 finalists=[[a, b]]
Pair 1 postgres=Timing[executionMs=null, timedOut=true] candidate=Timing[executionMs=2100.0, timedOut=false]"""
        details = beam.details(log)
        self.assertEqual(64, details["generated"])
        self.assertEqual(2, details["beam_only"])
        self.assertEqual(1, details["screen_timeouts"])
        self.assertEqual(2, details["screen_trials"])
        self.assertEqual(2950, details["screen_ms"])

    def test_missing_timing_log_is_an_error(self):
        with self.assertRaises(ValueError):
            beam.details("unexpected failure")
