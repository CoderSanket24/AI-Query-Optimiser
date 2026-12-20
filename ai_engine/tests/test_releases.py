import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from security.releases import load_release
from security.sign_release import publish


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp)
        key = Ed25519PrivateKey.generate()
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        self.private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo))
        self.source = self.root / "candidate"
        self.source.write_bytes(b"test artifact")
        self.enterContext(patch.dict(os.environ, {
            "JOINSENSE_RELEASE_PUBLIC_KEY": str(self.public),
            "JOINSENSE_RELEASE_STATE": str(self.root / "state.sqlite"),
        }))

    def release(self, version):
        directory = self.root / str(version)
        publish(self.source, directory, "optimizer", version, self.private)
        os.environ["JOINSENSE_RELEASE_DIR"] = str(directory)
        self.addCleanup(os.environ.pop, "JOINSENSE_RELEASE_DIR", None)
        return directory

    def test_verified_bytes_and_persistent_rollback(self):
        old = self.release(1)
        self.release(2)
        decoder = Mock(return_value=True)
        self.assertEqual(2, load_release("optimizer", decoder))
        decoder.assert_called_once_with(b"test artifact")
        os.environ["JOINSENSE_RELEASE_DIR"] = str(old)
        decoder.reset_mock()
        with self.assertRaises(ValueError):
            load_release("optimizer", decoder)
        decoder.assert_not_called()

    def test_signed_job_checkpoint_is_inference_only_and_checks_column_order(self):
        import torch
        from agent import trainer_instance
        self.source = Path(__file__).resolve().parents[1] / "checkpoints/ppo_checkpoint_JOB_12f_feedback_candidate.pt"
        self.release(1)
        with patch.dict(os.environ, JOINSENSE_TRAINING="on"):
            with self.assertRaises(ValueError):
                load_release("optimizer", trainer_instance.decode_policy)
        with patch.dict(os.environ, JOINSENSE_TRAINING="off"):
            actual = trainer_instance.decode_policy(self.source.read_bytes())
            expected = torch.load(self.source, weights_only=True, map_location="cpu")
            torch.testing.assert_close(actual.model.feature_layer.weight, expected["model_state_dict"]["feature_layer.weight"])
            expected["feature_schema"].reverse()
            self.source = self.root / "reordered"
            torch.save(expected, self.source)
            with self.assertRaises(ValueError):
                trainer_instance.decode_policy(self.source.read_bytes())

    def test_legacy_checkpoint_still_loads_for_existing_deployments(self):
        from agent import trainer_instance
        path = Path(__file__).resolve().parents[1] / "checkpoints/ppo_checkpoint_retrained_B2_median.pt"
        legacy = trainer_instance.decode_policy(path.read_bytes())
        self.assertEqual(legacy.model.feature_layer.in_features, 14)

    def test_modified_artifact_never_deserialized(self):
        directory = self.release(1)
        (directory / "optimizer.bin").write_bytes(b"changed")
        decoder = Mock()
        with self.assertRaises(ValueError):
            load_release("optimizer", decoder)
        decoder.assert_not_called()

    def test_modified_manifest_never_deserialized(self):
        directory = self.release(1)
        (directory / "optimizer.json").write_bytes(b'{}')
        decoder = Mock()
        with self.assertRaises(Exception):
            load_release("optimizer", decoder)
        decoder.assert_not_called()

    def test_incompatible_release_does_not_advance_version(self):
        old = self.release(1)
        self.release(2)
        with self.assertRaises(ValueError):
            load_release("optimizer", lambda data: False)
        os.environ["JOINSENSE_RELEASE_DIR"] = str(old)
        self.assertEqual(1, load_release("optimizer", lambda data: True))
