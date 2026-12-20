import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

ENGINE_DIR = Path(__file__).resolve().parents[1]
EVAL_DIR = ENGINE_DIR / "eval"
sys.path.insert(0, str(ENGINE_DIR))
sys.path.insert(0, str(EVAL_DIR))

from agent.ppo_agent import ExplainableJoinOptimizer, PPOTrainer
from agent.experience_buffer import pop_pending, store_pending
import run_eval
from models.feedback_model import FeedbackPayload
from routers import feedback, queryOptimizer


def run_sync_endpoint(coroutine):
    """Drive the await-free FastAPI handler without opening a Windows event loop."""
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    raise AssertionError("receive_feedback unexpectedly awaited an asynchronous operation")


class DeploymentModeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(feedback.optimizer_release, {"verified": True}))
        self.enterContext(patch.dict(feedback.forest_release, {"verified": True}))

    def test_job_policy_uses_its_training_columns_in_inference_feedback_and_xai(self):
        from models.model import QueryState
        model = ExplainableJoinOptimizer(12, 32)
        policy = PPOTrainer(model)
        state = QueryState(tables=["t", "ci"], join_conditions=["t,ci"], original_sql="SELECT 1")
        features = torch.arange(28, dtype=torch.float32).reshape(2, 14) / 28
        with patch.dict(os.environ, JOINSENSE_POLICY_MODE="greedy", JOINSENSE_TRAINING="off"), \
                patch.object(queryOptimizer, "trainer", policy), \
                patch.object(queryOptimizer, "build_state_tensor", return_value=features):
            result = run_sync_endpoint(queryOptimizer.optimize_query(state))
        pending = pop_pending(result["query_id"])
        expected = torch.cat((features[:, :9], features[:, 11:]), dim=1)
        torch.testing.assert_close(pending["state_tensor"], expected)
        self.assertEqual(result["optimizer_features"], 12)
        explain = result["xai_details"]["feature_attribution"]
        self.assertIn("Integrated Gradients", explain["method"])
        self.assertTrue(explain["effects"])
        self.assertFalse({"is_in_query", "row_growth_rate"} & {e["feature"] for e in explain["effects"]})

    def test_unverified_optimizer_falls_back_before_feature_extraction(self):
        from models.model import QueryState
        state = QueryState(tables=["t", "ci"], join_conditions=["t,ci"], original_sql="SELECT 1")
        with patch.dict(queryOptimizer.release_status, {"verified": False}), \
                patch.object(queryOptimizer, "build_state_tensor") as vectorize:
            result = run_sync_endpoint(queryOptimizer.optimize_query(state))
        self.assertFalse(result["hint_applied"])
        self.assertEqual("postgres_fallback", result["status"])
        vectorize.assert_not_called()

    def test_greedy_mode_matches_harness_on_synthetic_state(self):
        torch.manual_seed(101)
        aliases = ["t", "ci", "mk", "k"]
        edges = ["t,ci", "t,mk", "mk,k"]
        state = torch.randn(4, 14)
        model = ExplainableJoinOptimizer(14, 32)
        trainer = PPOTrainer(model)
        expected = run_eval.order_for_agent(
            trainer, state, aliases,
            [("t", "ci"), ("t", "mk"), ("mk", "k")], True)
        actual, _ = queryOptimizer._choose_action(
            trainer, state, aliases, edges, mode="greedy")
        self.assertEqual(expected, tuple(actual))

    def test_training_off_does_not_enqueue_or_write_checkpoint(self):
        query_id = 980001
        store_pending(query_id, torch.zeros(1, 14), 0.0, ["t"], ["title"], [])
        payload = FeedbackPayload(
            tables=["t"], chosen_order=["t"], latency_ms=3.0,
            exec_time_ms=2.0, wait_time_ms=0.0, active_connections=0,
            query_id=query_id)
        before_buffer = len(feedback.get_replay_buffer())
        before_batch = len(feedback._ppo_batch)
        before_forest = len(feedback._forest_samples)

        with patch.dict(os.environ, {"JOINSENSE_TRAINING": "off"}), \
                patch.object(feedback.detector, "predict", return_value=(False, 1.0)) as anomaly, \
                patch.object(feedback, "_enqueue") as enqueue, \
                patch.object(feedback.trainer, "save_checkpoint") as save_checkpoint, \
                patch.object(feedback, "_accumulate_forest_sample") as forest_sample:
            result = run_sync_endpoint(feedback.receive_feedback(payload))
            feedback._process_item("checkpoint", None)

        self.assertEqual("training_disabled", result["training"]["mode"])
        self.assertTrue(anomaly.called)
        enqueue.assert_not_called()
        save_checkpoint.assert_not_called()
        forest_sample.assert_not_called()
        self.assertEqual(before_buffer, len(feedback.get_replay_buffer()))
        self.assertEqual(before_batch, len(feedback._ppo_batch))
        self.assertEqual(before_forest, len(feedback._forest_samples))
        self.assertIsNone(pop_pending(query_id))

    def test_vetoed_feedback_is_excluded_from_training_and_analytics_is_flagged(self):
        query_id = 980002
        store_pending(query_id, torch.zeros(1, 14), 0.0, ["t"], ["title"], [])
        payload = FeedbackPayload(
            tables=["t"], chosen_order=["t"], latency_ms=3.0,
            exec_time_ms=2.0, wait_time_ms=0.0, active_connections=0,
            query_id=query_id, hint_vetoed=True, cost_ratio=1.7)
        before_buffer = len(feedback.get_replay_buffer())
        before_batch = len(feedback._ppo_batch)
        before_forest = len(feedback._forest_samples)

        with patch.dict(os.environ, {"JOINSENSE_TRAINING": "on"}), \
                patch.object(feedback.detector, "predict", return_value=(False, 1.0)) as anomaly, \
                patch.object(feedback, "_enqueue") as enqueue, \
                patch.object(feedback, "complete_record") as complete:
            result = run_sync_endpoint(feedback.receive_feedback(payload))

        self.assertTrue(anomaly.called)
        self.assertEqual("skipped_guard_veto", result["training"]["mode"])
        self.assertTrue(result["hint_vetoed"])
        self.assertEqual(1.7, result["cost_ratio"])
        enqueue.assert_not_called()
        complete.assert_called_once()
        self.assertTrue(complete.call_args.kwargs["hint_vetoed"])
        self.assertEqual(1.7, complete.call_args.kwargs["cost_ratio"])
        self.assertEqual(before_buffer, len(feedback.get_replay_buffer()))
        self.assertEqual(before_batch, len(feedback._ppo_batch))
        self.assertEqual(before_forest, len(feedback._forest_samples))
        self.assertIsNone(pop_pending(query_id))


if __name__ == "__main__":
    unittest.main()
