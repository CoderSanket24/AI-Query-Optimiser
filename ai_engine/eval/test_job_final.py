import copy
import io
import json
import unittest
from unittest.mock import patch

import job_final as job
import job_final_report as report


def example(name, before, after, applied=True):
    def run(ms):
        return dict(status="ok", client_ms=ms, execute_ms=ms - 3, jdbc_ms=ms - 2,
                    handler_ms=ms - 1, wait_ms=0, fetch_ms=1, rows=1, output="a" * 64)
    optimized = dict(run(after), source="ppo" if applied else "postgres",
                     method="leading" if applied else "postgres", applied=applied,
                     reason="measured_faster" if applied else "unprofiled",
                     selection_ms=0.5, feedback_ms=0.1, suspended=False)
    return dict(id=name, postgres=run(before), optimized=optimized, result="matched")


class TestFinal(unittest.TestCase):
    def test_client_only_retains_output_digest_and_checks_baseline_mode(self):
        body = dict(request_mode="postgres", executed_sql="SELECT 1", hint_applied=False,
                    query_status="ok", execute_ms=1, fetch_ms=0.5, jdbc_ms=1.5, handler_ms=2,
                    latency_breakdown_ms={"pool_wait_ms": 0.1},
                    result_set=dict(columns=[{"label": "example"}], rows=[["private row"]], truncated=False))

        def capture():
            response = io.BytesIO(json.dumps(body).encode())
            with patch("urllib.request.urlopen", return_value=response):
                return job.request("http://127.0.0.1", "SELECT 1", "postgres")

        sample = capture()
        self.assertEqual("ok", sample["status"])
        self.assertNotIn("private row", json.dumps(sample))
        body["result_set"]["truncated"] = True
        self.assertEqual("preview", capture()["status"])
        body["hint_applied"] = True
        with self.assertRaises(ValueError):
            capture()

    def test_full_balanced_schedule(self):
        cases = list(job.workload())
        self.assertEqual(113, len(set(row[0] for row in cases)))
        self.assertEqual(33, len(set(row[0][:-1] for row in cases)))
        self.assertEqual(57, sum(first == "postgres" for _, _, first in cases))
        self.assertEqual(cases, list(job.workload()))

    def test_only_complete_identical_rows_are_matched(self):
        a = example("1a", 100, 80)["postgres"]
        self.assertEqual("matched", job.comparison(a, a))
        self.assertEqual("different", job.comparison(a, dict(a, output="b" * 64)))
        for status in ("failed", "timeout", "preview", "http_503"):
            self.assertEqual("incomplete", job.comparison({"status": status}, a))
            self.assertEqual("incomplete", job.comparison(a, {"status": status}))

    def test_summary_distinguishes_totals_from_ratios_and_includes_fallbacks(self):
        pairs = [example("1a", 100, 50), example("2a", 200, 400, False),
                 example("3a", 100, 95), example("3b", 100, 105)]
        s = report.summary(pairs)
        self.assertAlmostEqual(s["gm"], (10000 / 9975) ** 0.25, places=5)
        self.assertEqual(500, s["postgres"]["total_ms"])
        self.assertEqual(650, s["optimized"]["total_ms"])
        self.assertEqual(400, s["optimized"]["p95_ms"])
        self.assertEqual([1, 2, 1], s["outcomes"])

    def test_template_resampling_is_deterministic(self):
        pairs = [example("1a", 100, 50), example("1b", 100, 50), example("2a", 100, 50)]
        low, high = report.bootstrap(pairs)
        self.assertAlmostEqual(2.0, low)
        self.assertAlmostEqual(low, high)

    def test_exclude_mismatched_or_incomplete_runs(self):
        rows = [example("1a", 100, 20), example("1b", 100, 20)]
        rows[0]["result"] = "different"
        rows[1]["result"] = "incomplete"
        self.assertIsNone(report.summary(rows))

    def test_reject_changed_evidence(self):
        pairs = []
        for name, sql, first in job.workload():
            pair = example(name, 100, 95, False)
            pairs.append(dict(pair, first=first, sql_sha256=job.digest(sql)))
        raw = dict(pairs=pairs, seed=job.SEED, profiles_sha256=job.digest(job.PROFILES.read_text()),
                   started_utc="2026-01-01T00:00:00+00:00", finished_utc="2026-01-01T01:00:00+00:00")
        report.validate(raw)
        for field in ("sql_sha256", "first", "id", "result"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                changed = copy.deepcopy(raw)
                changed["pairs"][0][field] = "changed"
                report.validate(changed)
        with self.assertRaises(ValueError):
            report.validate(dict(raw, profiles_sha256="bad"))
        with self.assertRaises(ValueError):
            report.validate(dict(raw, finished_utc=None))
        with self.assertRaises(ValueError):
            report.validate(dict(raw, pairs=pairs[:-1]))
        with self.assertRaises(ValueError):
            pairs[0]["postgres"]["client_ms"] = float("nan")
            report.validate(raw)
