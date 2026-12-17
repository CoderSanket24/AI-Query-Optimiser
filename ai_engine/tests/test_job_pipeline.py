import csv
import hashlib
import json
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import torch
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import project_checkpoint_14_to_12 as projection
from agent.ppo_agent import ExplainableJoinOptimizer
from benchmarks.job import job_pipeline as job
from vectorizer import schema_vectorizer as live
from benchmarks.job.job_pipeline import load_workload, parse_job_query


class JobPipelineParserTests(unittest.TestCase):
    def test_bundled_corpus_has_113_queries_across_33_structures(self):
        workload = load_workload()
        self.assertEqual(len(workload), 113)
        self.assertEqual(len({item["structure_id"] for item in workload}), 33)
        self.assertTrue(all(len(item["aliases"]) >= 2 for item in workload))

    def test_comma_join_where_edges_and_alias_local_between_filter(self):
        parsed = parse_job_query(
            "SELECT min(t.title) FROM title AS t, movie_companies AS mc "
            "WHERE t.id = mc.movie_id AND t.production_year BETWEEN 2000 AND 2020 "
            "AND mc.note LIKE '%award%'"
        )
        self.assertEqual(parsed["edges"], [("mc", "t")])
        self.assertEqual(len(parsed["filters"]["t"]), 1)
        self.assertIn("BETWEEN 2000 AND 2020", parsed["filters"]["t"][0])
        self.assertEqual(len(parsed["filters"]["mc"]), 1)

    def test_self_join_aliases_remain_distinct(self):
        parsed = parse_job_query(
            "SELECT min(t1.title) FROM title AS t1, title AS t2, movie_link AS ml "
            "WHERE t1.id = ml.movie_id AND t2.id = ml.linked_movie_id "
            "AND t1.production_year > 2000"
        )
        self.assertEqual(parsed["aliases"], ["t1", "t2", "ml"])
        self.assertEqual(len(parsed["edges"]), 2)


class JobEvaluationTests(unittest.TestCase):
    def evaluate_one(self, vetoed, seed=0):
        item = load_workload()[0]
        result = dict(execution_ms=15.0, wall_ms=16.0, timeout=False, error="", hint_used=False)
        measurements = []

        def measure(_conn, sql):
            measurements.append("baseline" if sql == item["sql"] else "candidate")
            return dict(result)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(job, "load_workload", return_value=[item]),
            patch.object(job, "connect"),
            patch.object(job, "assert_schema"),
            patch.object(job, "fetch_catalog_stats"),
            patch.object(job, "build_query_state", return_value=(torch.ones(len(item["refs"]), 12), {})),
            patch.object(job, "_plan_and_guard", return_value=(100, 2 if vetoed else 1, True, vetoed, False)),
            patch.object(job, "execution", side_effect=measure),
        ):
            output = Path(folder) / "eval.csv"
            job.evaluate(SimpleNamespace(checkpoint=job.BOOTSTRAP, output=output, repeats=1,
                                         seed=seed, successful_baselines_from=None))
            with output.open(encoding="utf-8", newline="") as stream:
                rows = {r["arm"]: r for r in csv.DictReader(stream)}
            summary = json.loads(output.with_suffix(".summary.json").read_text())
        return measurements, rows["policy_greedy"], summary

    def test_guard_fallback_is_a_single_successful_default_execution(self):
        calls, policy, summary = self.evaluate_one(vetoed=True)
        self.assertEqual(calls, ["baseline"])
        self.assertEqual(policy["error"], "")
        self.assertEqual(policy["guard_vetoed"], "True")
        self.assertEqual(policy["hint_used"], "False")
        self.assertEqual(policy["execution_ms"], policy["baseline_execution_ms"])
        self.assertEqual(summary["guard_fallback_runs"], 1)
        self.assertEqual(summary["candidate_attempt_runs"], 0)

    def test_collection_keeps_a_sample_per_repeat_and_resumes_without_duplicates(self):
        item = load_workload()[0]
        success = dict(execution_ms=23.0, wall_ms=24.0, timeout=False, error="", hint_used=False)
        timeout = dict(execution_ms=None, wall_ms=50000, timeout=True, error="timeout", hint_used=False)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(job, "load_workload", return_value=[item]),
            patch.object(job, "connect"),
            patch.object(job, "assert_schema"),
            patch.object(job, "fetch_catalog_stats", return_value={}),
            patch.object(job, "build_query_state", return_value=(torch.ones(len(item["refs"]), 12), {})),
            patch.object(job, "_plan_and_guard", return_value=(100, 2, True, True, False)),
            patch.object(job, "execution", side_effect=[success, timeout]) as execute,
        ):
            output = Path(folder) / "measurements.csv"
            args = SimpleNamespace(checkpoint=job.BOOTSTRAP, output=output, repeats=2,
                                   seed=0, resume=False)
            job.collect(args)
            records = output.read_bytes()
            args.resume = True
            job.collect(args)
            self.assertEqual(output.read_bytes(), records)
            self.assertEqual(execute.call_count, 2)
            with output.open(encoding="utf-8", newline="") as stream:
                samples = [r for r in csv.DictReader(stream) if "policy_sample" in r["arm"].split("+")]
        self.assertEqual([r["repeat"] for r in samples], ["1", "2"])
        self.assertEqual(samples[0]["execution_ms"], "23.0")
        self.assertEqual(samples[0]["guard_vetoed"], "True")
        self.assertEqual(samples[1]["execution_ms"], "")
        self.assertEqual(samples[1]["error"], "baseline_timeout")

    def test_eligible_pair_honors_seeded_execution_order(self):
        for seed, expected in [(0, ["baseline", "candidate"]), (1, ["candidate", "baseline"])]:
            calls, policy, summary = self.evaluate_one(vetoed=False, seed=seed)
            self.assertEqual(calls, expected)
            self.assertEqual(policy["hint_used"], "True")
            self.assertEqual(summary["candidate_attempt_runs"], 1)


class JobIsolationTests(unittest.TestCase):
    def test_offline_state_drops_only_the_two_static_columns(self):
        item = parse_job_query("SELECT min(a.id) FROM title a, title b WHERE a.id=b.id AND a.id>1")
        stats = {"title": dict(live._NEUTRAL_STATS, growth_rate_norm=0.0)}
        with patch.object(job, "_estimate_filter_rows", side_effect=[10, None]):
            state, _ = job.build_query_state(None, item, stats)
        with patch.object(live, "_get_stats_batched", return_value=stats):
            serving = live.build_state_tensor(["title", "title"], [10, None])
        self.assertEqual(serving.shape, (2, 14))
        self.assertEqual(state.shape, (2, 12))
        self.assertEqual(job.FEATURE_NAMES, live.FEATURE_NAMES[:9] + live.FEATURE_NAMES[11:])
        torch.testing.assert_close(state, torch.cat((serving[:, :9], serving[:, 11:]), dim=1))
        self.assertEqual(state[:, 11].tolist(), [1., 0.])

    def test_projected_b2_keeps_attention_for_static_tables(self):
        source = torch.load(projection.SOURCE, map_location="cpu", weights_only=True)["model_state_dict"]
        original = ExplainableJoinOptimizer(14, 32)
        original.load_state_dict(source)
        original.eval()
        projected, _ = job.load_model(job.BOOTSTRAP)
        for key, weight in projection.project_state_dict(source).items():
            torch.testing.assert_close(projected.state_dict()[key], weight, rtol=0, atol=0)
        wide = torch.linspace(0, 1, 56).reshape(4, 14)
        wide[:, 9], wide[:, 10] = 1.0, 0.0
        with torch.no_grad():
            torch.testing.assert_close(original(wide)[1], projected(wide[:, projection.KEEP])[1])

    def test_rejects_serving_checkpoint_or_wrong_column_order(self):
        with self.assertRaises(ValueError):
            job.load_model(projection.SOURCE)
        payload = torch.load(job.BOOTSTRAP, map_location="cpu", weights_only=True)
        payload["feature_schema"].reverse()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "swapped.pt"
            torch.save(payload, path)
            with self.assertRaises(ValueError):
                job.load_model(path)

    def test_training_refuses_to_replace_an_existing_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing.pt"
            path.write_bytes(b"previous checkpoint")
            with self.assertRaises(FileExistsError):
                job.train(SimpleNamespace(output=path, measurements=Path(tmp) / "absent.csv"))
            self.assertEqual(path.read_bytes(), b"previous checkpoint")

    def test_archived_states_and_query_hashes_match_the_bundled_corpus(self):
        queries = {item["query_id"]: item for item in load_workload()}
        with (job.RESULTS_DIR / "job_initial.csv").open(encoding="utf-8", newline="") as stream:
            saved = [r for r in csv.DictReader(stream) if "policy_sample" in r["arm"].split("+")]
        self.assertEqual(len(saved), 113)
        self.assertEqual(set(queries), {r["query_id"] for r in saved})
        for row in saved:
            q = queries[row["query_id"]]
            self.assertEqual(row["query_sha256"], q["sha256"])
            self.assertEqual(json.loads(row["aliases_json"]), q["aliases"])
            self.assertEqual(torch.tensor(json.loads(row["state_json"])).shape, (len(q["aliases"]), 12))

    def test_archived_checkpoints_match_their_training_sources(self):
        for name in ["ppo_checkpoint_JOB_12f_candidate.pt", "ppo_checkpoint_JOB_12f_feedback_candidate.pt"]:
            path = job.BOOTSTRAP.with_name(name)
            job.load_model(path)
            payload = torch.load(path, map_location="cpu", weights_only=True)
            if "feedback_source_sha256" in payload:
                digests = payload["feedback_source_sha256"]
                self.assertEqual(len(digests), 5)
            else:
                digests = {"job_initial.csv": payload["source_measurements_sha256"]}
            for filename, digest in digests.items():
                data = (job.RESULTS_DIR / filename).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest, filename)


if __name__ == "__main__":
    unittest.main()
