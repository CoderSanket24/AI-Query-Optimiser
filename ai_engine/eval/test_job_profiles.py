import json
from pathlib import Path
import tempfile
import unittest

import job_profiles as profiles


class ServingProfilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory())) / "profiles"
        self.data = json.loads(profiles.BUNDLE.read_text(encoding="utf-8"))

    def test_only_confirmed_choices_and_preserve_suspensions(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual(38, len(list(self.dir.glob("*.choice"))))
        self.assertEqual(28, len(list(self.dir.glob("*.beam"))))
        self.assertEqual(10, len(list(self.dir.glob("*.rows"))))
        for choice in self.dir.glob("*.choice"):
            key = choice.read_text().removeprefix("rows:")
            path = self.dir / (key + ".json")
            profile = json.loads(path.read_text())
            self.assertEqual(key, profile["key"])
            self.assertEqual(4, len(profile["pairs"]))
        profile["suspendedAfterMs"] = 99999
        path.write_text(json.dumps(profile))
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual(99999, json.loads(path.read_text())["suspendedAfterMs"])

    def test_wrong_checkpoint_never_installs(self):
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, Path(__file__))
        self.assertFalse(self.dir.exists())

    def test_a_changed_timing_cannot_be_released_as_measured(self):
        self.data["entries"][0]["profile"]["pairs"][0]["candidate"]["executionMs"] = 1.0
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertFalse(self.dir.exists())

    def test_invalid_keys_or_incomplete_evidence_leave_no_partial_install(self):
        item = self.data["entries"][-1]
        seed = item["seed"]
        item["seed"] = "../outside"
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertFalse(self.dir.exists())
        item["seed"] = seed
        item["profile"]["pairs"].pop()
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertFalse(self.dir.exists())
