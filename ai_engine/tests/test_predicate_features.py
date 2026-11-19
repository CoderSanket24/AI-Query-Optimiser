import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import torch

from agent.migrate_checkpoint_v1_to_v2 import expand_model_state_dict
from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
from models.model import QueryState
from vectorizer import schema_vectorizer as vectorizer


class PredicateAwareStateTests(unittest.TestCase):
    def setUp(self):
        self.stats = {
            "row_count": 1000.0,
            "page_count": 20.0,
            "col_count": 8.0,
            "index_count": 2.0,
            "has_pk": 1.0,
            "has_fk": 0.0,
            "size_bytes": 160000.0,
            "growth_rate_norm": 0.0,
        }

    def test_no_filter_appends_log_rows_selectivity_and_absent_flag(self):
        old_vector = vectorizer._build_feature_vector(self.stats)
        with patch.object(vectorizer, "_get_stats_batched", return_value={"title": self.stats}):
            state = vectorizer.build_state_tensor(["title"])

        old_tensor = torch.tensor(old_vector, dtype=torch.float32)
        self.assertEqual(state.shape, (1, 14))
        self.assertEqual(state[0, :11].numpy().tobytes(), old_tensor.numpy().tobytes())
        expected_filter_features = torch.tensor(
            [vectorizer._log_norm(self.stats["row_count"], vectorizer._MAX_ROWS), 1.0, 0.0],
            dtype=torch.float32,
        )
        self.assertEqual(state[0, 11:].numpy().tobytes(), expected_filter_features.numpy().tobytes())
        self.assertEqual(len(vectorizer.FEATURE_NAMES), 14)

    def test_migrated_model_attention_ignores_three_zero_padded_inputs(self):
        torch.manual_seed(17)
        old_model = ExplainableJoinOptimizer(input_dim=11, hidden_dim=32)
        migrated_model = ExplainableJoinOptimizer(input_dim=14, hidden_dim=32)
        migrated_model.load_state_dict(expand_model_state_dict(old_model.state_dict()))
        old_model.eval()
        migrated_model.eval()

        old_inputs = torch.randn(5, 11)
        new_inputs = torch.cat((old_inputs, torch.randn(5, 3)), dim=1)
        with torch.no_grad():
            old_weights = old_model(old_inputs)[1]
            migrated_weights = migrated_model(new_inputs)[1]
        torch.testing.assert_close(migrated_weights, old_weights, rtol=0.0, atol=1e-7)

    def test_load_checkpoint_width_mismatch_does_not_load_optimizer(self):
        trainer = PPOTrainer(ExplainableJoinOptimizer(input_dim=14, hidden_dim=32))
        checkpoint = {
            "model_state_dict": ExplainableJoinOptimizer(input_dim=11, hidden_dim=32).state_dict(),
            "optimizer_state_dict": {"state": {}, "param_groups": []},
        }
        with patch("agent.ppo_agent.os.path.exists", return_value=True), \
                patch("agent.ppo_agent.torch.load", return_value=checkpoint), \
                patch.object(trainer.optimizer, "load_state_dict") as load_optimizer:
            self.assertFalse(trainer.load_checkpoint())
        load_optimizer.assert_not_called()

    def test_self_join_filter_values_are_aligned_per_position(self):
        with patch.object(vectorizer, "_get_stats_batched", return_value={"orders": self.stats}):
            state = vectorizer.build_state_tensor(["orders", "orders"], [500.0, 10.0])

        self.assertEqual(state.shape, (2, 14))
        self.assertAlmostEqual(state[0, 11].item(), vectorizer._log_norm(500.0, vectorizer._MAX_ROWS))
        self.assertAlmostEqual(state[1, 11].item(), vectorizer._log_norm(10.0, vectorizer._MAX_ROWS))
        self.assertAlmostEqual(state[0, 12].item(), 0.5)
        self.assertAlmostEqual(state[1, 12].item(), 0.01)
        self.assertEqual(state[:, 13].tolist(), [1.0, 1.0])
        self.assertNotEqual(state[0, 11].item(), state[1, 11].item())

    def test_query_state_drops_invalid_or_unrelated_filtered_rows(self):
        query = QueryState(
            tables=["a", "b"],
            real_names=["orders", "orders"],
            join_conditions=["a,b"],
            original_sql="SELECT 1",
            filtered_rows={"a": 12, "b": float("inf"), "other": 4, "bad": -1, "x": "bad"},
        )
        self.assertEqual(query.filtered_rows, {"a": 12.0})


if __name__ == "__main__":
    unittest.main()
