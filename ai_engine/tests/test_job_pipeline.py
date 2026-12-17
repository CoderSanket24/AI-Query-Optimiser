import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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


if __name__ == "__main__":
    unittest.main()
