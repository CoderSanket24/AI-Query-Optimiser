import copy
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import job_final as job


class CaptureTests(unittest.TestCase):
    def test_capture_binds_the_executed_sql_to_the_plan_key(self):
        body = dict(query_status="ok", request_mode="optimized", optimizer_features=12,
                    executed_sql="/*+ Leading(t k) */ SELECT 1", hint_applied=True, plan_source="ppo",
                    plan_method="leading", guard_reason="measured_faster", profile_suspended=False,
                    jdbc_ms=5, execute_ms=4, fetch_ms=1, handler_ms=8,
                    latency_breakdown_ms=dict(extract_ms=1, filter_estimate_ms=2, optimize_http_ms=3,
                                              guard_ms=1, feedback_http_ms=1, pool_wait_ms=0),
                    result_set=dict(columns=["private"], rows=[["secret"]], truncated=False))
        response = io.BytesIO(json.dumps(body).encode())
        with patch("urllib.request.urlopen", return_value=response):
            record = job.request("http://127.0.0.1", "SELECT 1", "optimized", trace_plan=True)
        self.assertEqual(job.digest("SELECT 1\0/*+ Leading(t k) */ SELECT 1"), record["plan_key"])
        self.assertNotIn("secret", json.dumps(record))

    def test_each_statement_runs_in_all_five_arms_with_balanced_positions(self):
        import job_ablation as study
        passes = study.design()
        self.assertEqual(5, len(passes))
        for cases in passes:
            self.assertEqual(113, len({c.id for c in cases}))
            self.assertEqual([22, 22, 23, 23, 23], sorted(Counter(c.arm for c in cases).values()))
        groups = list(zip(*passes))
        for column in groups:
            self.assertEqual(1, len({(c.id, c.sql) for c in column}))
            self.assertEqual({"pg", "ppo", "search", "orders", "full"}, {c.arm for c in column})
        counts = Counter(c.arm for cases in passes for c in cases if c.enabled)
        self.assertEqual({"ppo": 4, "search": 24, "orders": 28, "full": 35}, counts)
        for cases in passes:
            for c in cases:
                if c.id in {"14b", "17a", "19d"}:
                    self.assertFalse(c.enabled)
                if c.id == "11a":
                    self.assertEqual(c.arm in ("ppo", "orders", "full"), c.enabled)
                if c.id == "11c":
                    self.assertEqual(c.arm in ("search", "orders", "full"), c.enabled)
                if c.id == "2c":
                    self.assertEqual(c.arm == "full", c.enabled)

    def test_prepare_only_disables_choices_in_a_new_private_session(self):
        import job_ablation as study
        cases = study.design()[0]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            profiles = study.prepare(root, 1, cases)
            for c in cases:
                if not c.entry:
                    continue
                choice = (profiles / (c.entry["seed"] + ".choice")).read_text()
                expected = ("rows:" if c.kind == "cardinality" else "") + c.entry["profile"]["key"]
                self.assertEqual(expected if c.enabled else "postgres", choice)
            with self.assertRaises(FileExistsError):
                study.prepare(root, 1, cases)
            study.check_profiles(profiles, cases)
            next(profiles.glob("*.choice")).write_text("stale")
            with self.assertRaises(ValueError):
                study.check_profiles(profiles, cases)

    def test_reject_fallback_and_wrong_hints_including_on_timeouts(self):
        import job_ablation as study
        case = next(c for cases in study.design() for c in cases if c.id == "2c" and c.arm == "full")
        record = dict(status="timeout", plan_key=case.entry["profile"]["key"], source="search",
                      method="cardinality", applied=True, reason="measured_faster")
        study.check_plan(case, record)
        for change in [dict(plan_key="a"*64), dict(source="ppo"), dict(applied=False),
                       dict(reason="error"), dict(method="leading"), dict(status="failed")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.check_plan(case, dict(record, **change))

    def test_unprofiled_and_masked_requests_must_use_the_original_sql(self):
        import job_ablation as study
        cases = study.design()
        for q, reason in (("11a", "unproven"), ("14b", "unproven"), ("1a", "unprofiled")):
            case = next(c for row in cases for c in row if c.id == q and c.arm == "search")
            fallback = dict(status="ok", plan_key=job.digest(case.sql + "\0" + case.sql),
                            source="postgres", method="postgres", applied=False, reason=reason)
            study.check_plan(case, fallback)
            with self.assertRaises(ValueError):
                study.check_plan(case, dict(fallback, reason="error"))


class AblationReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import job_ablation as study
        cls.passes = []
        for i, cases in enumerate(study.design(), 1):
            records = []
            for c in cases:
                ms = 80 if c.enabled else 100
                r = dict(id=c.id, arm=c.arm, sql_sha256=job.digest(c.sql), plan_key=c.plan_key,
                         status="ok", output="a" * 64, rows=1, client_ms=ms, wait_ms=0, handler_ms=ms-1,
                         jdbc_ms=ms-2, execute_ms=ms-3, fetch_ms=1)
                if c.arm != "pg":
                    source, method = study.METHOD[c.kind if c.enabled else "default"]
                    r.update(source=source, method=method, applied=c.enabled, suspended=False,
                             selection_ms=.2, feedback_ms=.1, reason="measured_faster" if c.enabled else
                             ("unproven" if c.entry else "unprofiled"))
                records.append(r)
            cls.passes.append(dict(number=i, records=records, seed=job.SEED, release=study.release(),
                                   started_utc=f"2026-12-27T0{i}:01:00+00:00", warmup="a" * 64,
                                   finished_utc=f"2026-12-27T0{i}:30:00+00:00"))

    def test_reject_invalid_schedules_release_and_timings(self):
        import job_ablation_report as report
        for key in ("missing", "duplicate", "partial", "order", "checkpoint", "timing", "warmup", "plan"):
            raw = copy.deepcopy(self.passes)
            row = raw[1]["records"][0]
            if key == "missing":
                raw.pop()
            elif key == "duplicate":
                raw[3] = raw[1]
            elif key == "partial":
                raw[2]["records"].pop()
            elif key == "order":
                row["arm"] = "pg"
            elif key == "checkpoint":
                raw[1]["release"]["checkpoint"] = "f" * 64
            elif key == "timing":
                row["client_ms"] = float("nan")
            elif key == "warmup":
                raw[4]["warmup"] = "b" * 64
            else:
                row["plan_key"] = "f" * 64
            with self.subTest(failure=key), self.assertRaises(ValueError):
                report.analyze(raw)

    def test_common_set_and_actual_contributions(self):
        import job_ablation_report as report
        result = report.analyze(self.passes)
        self.assertEqual(113, len(result["common"]))
        self.assertEqual(78, len(result["defaults"]))
        self.assertEqual(10600, result["groups"]["full"]["optimized"]["total_ms"])
        self.assertEqual(11220, result["groups"]["ppo"]["optimized"]["total_ms"])
        self.assertEqual([4, 24, 7], [len(result["changes"][k]) for k in ("ppo", "search", "cardinality")])
        self.assertTrue(all(p["optimized"]["client_ms"] == 80 and p["postgres"]["client_ms"] == 100
                            for group in result["changes"].values() for p in group))

    def test_a_timeout_and_one_changed_row_exclude_whole_ids(self):
        import job_ablation_report as report
        raw = copy.deepcopy(self.passes)
        timeout, mismatch = raw[0]["records"][:2]
        timeout["status"] = "timeout"
        del timeout["output"], timeout["rows"]
        mismatch["output"] = "b" * 64
        result = report.analyze(raw)
        self.assertEqual(111, len(result["common"]))
        self.assertEqual([mismatch["id"]], result["different"])
        self.assertEqual(1, result["timeouts"][timeout["arm"]])
        self.assertTrue(all(s["n"] == 111 for s in result["groups"].values()))
        self.assertNotIn(timeout["id"], result["common"])

    def test_publish_replays_every_timing_and_preserves_timeouts(self):
        import job_ablation_report as report
        raw = copy.deepcopy(self.passes)
        r = next(r for p in raw for r in p["records"] if r["id"] == "28a" and r["arm"] == "pg")
        del r["rows"], r["output"]
        r.update(status="timeout", client_ms=50050)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for p in raw:
                (path / f"pass-{p['number']}.json").write_text(json.dumps(p), encoding="utf8")
            report.publish(path, path / "a")
            archive = path / "a/job_ablation.json"
            self.assertEqual(raw, json.loads(archive.read_text(encoding="utf8")))
            report.publish(archive, path / "b")
            markdown = (path / "a/job_ablation_report.md").read_text(encoding="utf8")
            self.assertEqual(markdown, (path / "b/job_ablation_report.md").read_text(encoding="utf8"))
            for item in ("112 of 113", "28a", "timeout", "23 |", "-20.00%"):
                self.assertIn(item, markdown)

    def test_timeout_table_attributes_the_plan_that_actually_ran(self):
        import job_ablation_report as report
        def timeout(applied):
            return dict(status="timeout", applied=applied)
        row = {"pg": timeout(False), "ppo": timeout(False), "search": timeout(True),
               "orders": dict(status="ok", client_ms=1212.55), "full": dict(status="ok", client_ms=703.08)}
        self.assertEqual("timeout (original SQL) | timeout (original SQL) | timeout (hint) | 1212.5 | 703.1",
                         report.times(row))

    def test_archived_report_separates_plan_changes_and_unchanged_timing(self):
        import job_ablation_report as report
        results = job.HERE / "results"
        with tempfile.TemporaryDirectory() as folder:
            text = report.publish(results / "job_ablation.json", Path(folder))
            self.assertIn("32 changed plans", text)
            self.assertIn("103 unchanged plans", text)
            self.assertIn("13d, 28c", text)
            self.assertIn("15c, 20b", text)
            for filename in ("job_ablation_report.md", "job_ablation.json"):
                self.assertEqual((results / filename).read_text(encoding="utf8"),
                                 (Path(folder) / filename).read_text(encoding="utf8"))
