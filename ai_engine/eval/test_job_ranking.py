import copy
import json
from pathlib import Path
import tempfile
import unittest
import job_ranking as job


class RankingTest(unittest.TestCase):
    def test_measured_hint_matches_middleware_and_rejects_non_permutations(self):
        p = dict(query="SELECT 1;", chosen_order=["a", "B", "c"])
        assert job.statement(p, ["c", "B", "a"]) == "/*+ Leading(((c b) a)) */ SELECT 1;"
        p["chosen_order"] = list("abcdefghijkl")
        assert job.statement(p, p["chosen_order"]).startswith("/*+ Set(geqo off) Leading(")
        with self.assertRaises(ValueError):
            job.statement(p, ["x"] * 12)
        with self.assertRaises(ValueError):
            job.statement(dict(query="SELECT 1; SELECT 2", chosen_order=["a", "b"]), None)

    def test_extracts_outer_loop_pressure_and_hash_size_without_using_actuals(self):
        plan = {"Node Type": "Nested Loop", "Total Cost": 50, "Plan Rows": 20, "Plans": [
            {"Node Type": "Hash", "Plan Rows": 100, "Plan Width": 8},
            {"Node Type": "Index Scan", "Plan Rows": 4, "Actual Rows": 99}]}
        features = job.features(plan)
        assert features["loop_probes"] == 100
        assert features["hash_bytes"] == 800
        assert features["join_rows"] == 20
        plan["Plans"][1]["Actual Rows"] = 1
        assert features == job.features(plan)

    def test_never_mix_templates_or_read_held_out_timings(self):
        plans = {f"{i}{v}": [{"order": [], "x": {"cost": i}},
                             {"order": ["b", "a"], "x": {"cost": i*2}},
                             {"order": ["a", "b"], "x": {"cost": i*3}}]
                 for i in range(1, 11) for v in "ab"}
        labels = {q: [(100, 4000), (None, 800)] for q in plans}
        first = job.crossfit(plans, labels)
        edited = copy.deepcopy(labels)
        edited.update({"1a": [(1, 4000), (5, 800)], "1b": [(None, 4000), (1, 800)]})
        second = job.crossfit(plans, edited)
        assert first["1a"]["fold"] == first["1b"]["fold"]
        assert first["1a"] == second["1a"]
        assert len({v["fold"] for v in first.values()}) == 5

    def test_deadline_loss_stops_penalizing_predictions_above_cancelled_time(self):
        assert job.residual(5, 3, True) == 0
        assert job.residual(2, 3, True) == -1
        assert job.residual(5, 3, False) == 2

    def test_reverse_pair_reuses_identical_candidates_and_reverses_both_arms(self):
        assert job.schedule(1, 0) == [[0, 1], [1, 0]]
        assert job.schedule(2, 1) == [[1, 2, 0], [0, 2, 1]]

    def test_rejects_timing_errors_and_inconsistent_cancellations(self):
        for value in [0, -5, float("nan"), 101]:
            with self.assertRaises(ValueError):
                job.target(value, 100)
        assert job.target(None, 100) == (100, True)
        assert job.target(80, 100) == (80, False)

    def test_group_ids_are_not_confused_by_prefix_matches(self):
        assert job.structure("11c") == 11
        with self.assertRaises(ValueError):
            job.structure("11c-12")

    def test_paired_summary_does_not_impute_times_or_hide_failed_repeats(self):
        measurements = [
            {"selected": 2, "cap": 2000, "runs": [{"0": 200, "1": 160, "2": 100},
                                                  {"0": 300, "1": 220, "2": 150}]},
            {"selected": 1, "cap": 2000, "runs": [{"0": None, "1": 300},
                                                  {"0": None, "1": 500}]},
            {"selected": 2, "cap": 2000, "runs": [{"0": 800, "1": 70, "2": 300},
                                                  {"0": 900, "1": 90, "2": None}]},
        ]
        report = job.compare(measurements, "model", "postgres")
        assert report["geomean"] == 2.0
        assert report["complete"] == 1
        assert report["repeat_wins"] == 1
        assert report["timeout_recoveries"] == 1
        assert report["new_timeouts"] == 1
        assert job.compare(measurements[1:], "model", "postgres")["geomean"] is None
        with self.assertRaises(ValueError):
            job.compare([dict(measurements[1], runs=[{"0": 100, "1": 5}])], "model", "postgres")

    def test_plan_inputs_cannot_be_silently_reassigned(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plans"
            path.write_text(json.dumps({"id": "1a", "plans": [{"order": None}, {"order": ["a", "b"]}]}))
            with self.assertRaises(ValueError):
                job.rank([dict(id="1a", orders=[["b", "a"]])], path)

    def test_invalid_prediction_fails_before_running_a_query(self):
        with self.assertRaises(ValueError):
            job.evaluate(None, [{"id": "9a", "orders": [["a", "b"]]}],
                         {"9a": dict(selected=1, order=["b", "a"])}, 2000, None)

    def test_shared_memory_failure_is_neither_timeout_nor_completed_pair(self):
        class Database:
            def execute(self, sql):
                raise job.psycopg2.errors.DiskFull('could not resize shared memory segment')

        failure = job.measure(Database(), "SELECT 1", 2000)
        assert failure == "shared_memory"
        row = {"selected": 1, "cap": 2000, "runs": [{"0": 10, "1": failure},
                                                  {"0": 11, "1": None}]}
        report = job.compare([row], "model", "postgres")
        assert report["errors"] == 1
        assert report["new_timeouts"] == report["complete"] == 0

    def test_promising_requires_both_wins_and_uses_extra_headroom_for_timeout(self):
        row = dict(id="3a", selected=2, cap=2000,
                   runs=[{"0": 200, "1": 80, "2": 180}, {"0": None, "1": 100, "2": 1600}])
        assert job.promising(row)
        row["runs"][1]["2"] = 1601
        assert not job.promising(row)
        row["runs"][1]["2"] = "shared_memory"
        assert not job.promising(row)
        row["runs"][1]["2"] = None
        assert not job.promising(row)

    def test_summary_links_to_original_ppo_and_rejects_incomplete_runs(self):
        rows = [dict(id="3a", query="SELECT 1", chosen_order=["a", "b"])]
        scores = {"3a": dict(fold=0, selected=2, order=["b", "a"])}
        trial = dict(id="3a", fold=0, selected=2, cap=2000,
                     runs=[{"0": 200, "1": 80, "2": 100}, {"0": 180, "1": 90, "2": 90}])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            job.report(rows, scores, [trial], out)
            assert json.loads((out / "shortlist.json").read_text()) == [
                dict(query="SELECT 1", chosen_order=["a", "b"], preferred_order=["b", "a"])]
            result = json.loads((out / "summary.json").read_text())
            assert result["model_vs_postgres"]["geomean"] == 2
            assert result["cost_vs_postgres"]["complete"] == 1
            assert result["model_vs_cost"]["repeat_wins"] == 0
            for trials in [[], [trial, trial], [dict(trial, fold=1)], [dict(trial, selected=1)]]:
                with self.assertRaises(ValueError):
                    job.report(rows, scores, trials, out)

    def test_rejects_invalid_labels_identifiers_and_duplicate_rows_before_collection(self):
        with self.assertRaises(ValueError):
            job.validate_inputs([{"id": "1a", "query": "SELECT 1", "orders": []}])
        row = dict(id="1a", query="SELECT 1", chosen_order=["a", "b"], orders=[["b", "a"]],
                   postgres_ms=10, candidate_ms=None, postgres_cap=100, candidate_cap=100)
        job.validate_inputs([row])
        for broken in [dict(row, candidate_ms=-1), dict(row, id="01a"), dict(row, orders=[["a", "a"]])]:
            with self.assertRaises(ValueError):
                job.validate_inputs([broken])
        with self.assertRaises(ValueError):
            job.validate_inputs([row, row])

    def test_replay_uses_the_saved_query_manifest_and_never_connects(self):
        import sys
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rows, features, timings = [], [], []
            for i in range(1, 6):
                q = f"{i}a"
                rows.append(dict(id=q, query=f"SELECT {i}", chosen_order=["a", "b"], orders=[["b", "a"]],
                                 postgres_ms=100, postgres_cap=1000, candidate_ms=70, candidate_cap=1000))
                features.append(dict(id=q, plans=[dict(order=None, x={"cost": i}),
                                                  dict(order=["b", "a"], x={"cost": 2*i})]))
            (out / "features.jsonl").write_text("\n".join(map(json.dumps, features)))
            (out / "input.json").write_text(json.dumps(rows))
            scores = job.rank(rows, out / "features.jsonl")
            (out / "predictions.json").write_text(json.dumps(scores))
            for q in scores:
                timings.append(dict(id=q, fold=scores[q]["fold"], selected=1, cap=1000,
                                    runs=[{"0": 100, "1": 70}, {"1": 70, "0": 100}]))
            (out / "trials.jsonl").write_text("\n".join(map(json.dumps, timings)))
            work = out / "supplied.json"
            work.write_text(json.dumps(rows))
            cmd = ["job_ranking.py", str(work), str(out), "--replay"]
            with patch.object(sys, "argv", cmd), patch.object(job, "connect", side_effect=AssertionError):
                job.main()
                assert len(json.loads((out / "shortlist.json").read_text())) == 5
                rows[0]["query"] = "SELECT 42"
                work.write_text(json.dumps(rows))
                with self.assertRaises(ValueError):
                    job.main()
                work.write_text((out / "input.json").read_text())
                scores["1a"]["order"] = ["a", "b"]
                (out / "predictions.json").write_text(json.dumps(scores))
                with self.assertRaises(ValueError):
                    job.main()
