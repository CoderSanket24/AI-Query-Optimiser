import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

import job_search as search


class JobSearchTest(unittest.TestCase):
    def test_only_uses_bundled_queries_and_permutations(self):
        row = search.proposal({"id": "1a", "chosen_order": ["ct", "mc", "t", "mi_idx", "it"]})
        self.assertIn("movie_companies", row["query"])
        self.assertNotIn("id", row)
        with self.assertRaises(ValueError):
            search.proposal({"id": "../../1a", "chosen_order": ["x", "y"]})
        with self.assertRaises(ValueError):
            search.proposal(dict(row, id="1a", preferred_order=["bad", "order"]))

    def test_checks_snapshot_and_rolls_back_on_mismatched_outputs(self):
        cursor = MagicMock()
        cursor.description = [MagicMock()]
        cursor.fetchmany.side_effect = [[(42,)], [(43,)]]
        with self.assertRaisesRegex(ValueError, "differ"):
            search.verify(cursor, {"query": "SELECT 1", "chosen_order": ["a", "b"]}, ["b", "a"])
        calls = [args.args[0] for args in cursor.execute.call_args_list]
        self.assertIn("REPEATABLE READ READ ONLY", calls[0])
        cursor.execute.assert_any_call("SET LOCAL statement_timeout = %s", (120000,))
        self.assertEqual(calls[-1], "ROLLBACK")

    def test_slow_reference_gets_more_time_only_inside_output_snapshot(self):
        cursor = MagicMock()
        cursor.description = [MagicMock()]
        cursor.fetchmany.side_effect = [[(42,)], [(42,)]]
        row = {"query": "SELECT 1", "chosen_order": ["a", "b"]}
        data = search.verify(cursor, row, ["b", "a"], output_timeout_ms=1800000)
        self.assertTrue(data["matched"])
        cursor.execute.assert_any_call("SET LOCAL statement_timeout = %s", (1800000,))
        self.assertEqual(cursor.execute.call_args.args[0], "ROLLBACK")
        self.assertFalse(any("EXPLAIN" in call.args[0] for call in cursor.execute.call_args_list))

    def test_rejects_stale_or_mismatched_profile_selection(self):
        row = dict(query="SELECT 1", chosen_order=["a", "b"])
        key = search.key(row, row["chosen_order"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / (key + ".choice")).write_text("postgres")
            self.assertIsNone(search.selected(row, path, key + " unproven (no confirmed alternative)"))
            (path / (key + ".choice")).write_text(key)
            for line in [key + " profile_stale (4 pairs) order=[a, b]",
                         key + " measured_faster (4 pairs) order=[b, a]"]:
                with self.assertRaises(ValueError):
                    search.selected(row, path, line)

    def test_reconstructs_a_confirmed_order_and_matches_the_real_pilot_manifest(self):
        row = search.proposal({"id": "1a", "chosen_order": ["ct", "mc", "t", "mi_idx", "it"]})
        winning = ["mi_idx", "it", "mc", "ct", "t"]
        seed, winner = search.key(row, row["chosen_order"]), search.key(row, winning)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / (seed + ".choice")).write_text(winner)
            check = winner + " measured_faster (4 pairs) order=[" + ", ".join(winning) + "]\n"
            self.assertEqual(search.selected(row, path, check), winning)

        for name in ["pilot", "followup", "prefix"]:
            manifest = Path(__file__).with_name("results") / f"job_search_{name}.json"
            for item in json.loads(manifest.read_text()):
                self.assertEqual(search.proposal(item)["chosen_order"], item["chosen_order"])

    def test_never_accepts_an_empty_or_multirow_result_as_a_job_aggregate(self):
        for data in [[], [(1,), (2,)]]:
            cursor = MagicMock()
            cursor.fetchmany.return_value = data
            with self.assertRaisesRegex(ValueError, "one aggregate"):
                search.verify(cursor, {"query": "SELECT 1", "chosen_order": ["a", "b"]}, ["b", "a"])
            cursor.execute.assert_called_with("ROLLBACK")

    def test_cancellations_never_become_finite_speedups(self):
        pairs = [dict(postgres=dict(executionMs=None, timedOut=True),
                      candidate=dict(executionMs=5000, timedOut=False), candidateFirst=bool(i%2))
                 for i in range(4)]
        stats = search.summarize(pairs)
        self.assertEqual(stats["default_timeouts"], 4)
        self.assertIsNone(stats["speedup"])
        self.assertIsNone(stats["default_ms"])
        self.assertEqual(stats["candidate_ms"], 5000)
        with self.assertRaises(ValueError):
            search.summarize(pairs[:3])
        pairs[0]["candidate"]["executionMs"] = 42000
        with self.assertRaises(ValueError):
            search.summarize(pairs)
