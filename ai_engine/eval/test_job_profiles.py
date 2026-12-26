import json
from pathlib import Path
import tempfile
import unittest

import job_profiles as profiles


class ServingProfilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory())) / "profiles"
        self.data = json.loads(profiles.BUNDLE.read_text(encoding="utf-8"))

    def test_repeated_regressions_use_postgres_on_first_request(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        fallback = set()
        for entry in self.data["entries"]:
            choice = (self.dir / (entry["seed"] + ".choice")).read_text()
            if choice == "postgres":
                fallback.add(entry["id"])
            else:
                prefix = "rows:" if "rows" in entry else ""
                self.assertEqual(prefix + entry["profile"]["key"], choice, entry["id"])
        self.assertEqual({"14b", "17a", "19d"}, fallback)

    def test_only_confirmed_choices_and_preserve_suspensions(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual(38, len(list(self.dir.glob("*.choice"))))
        self.assertEqual(28, len(list(self.dir.glob("*.beam"))))
        self.assertEqual(10, len(list(self.dir.glob("*.rows"))))
        for choice in self.dir.glob("*.choice"):
            key = choice.read_text().removeprefix("rows:")
            if key == "postgres":
                continue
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

    def test_existing_install_is_updated_once_without_resetting_local_state(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT, original=True)
        choices = {e["id"]: self.dir / (e["seed"] + ".choice") for e in self.data["entries"]}
        self.assertTrue(choices["19d"].read_text().startswith("rows:"))
        key = choices["2c"].read_text().removeprefix("rows:")
        path = self.dir / (key + ".json")
        path.write_text(json.dumps(dict(json.loads(path.read_text()), suspendedAfterMs=12345)))
        before = {p: p.read_bytes() for p in self.dir.iterdir()}
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        changed = {p for p in self.dir.iterdir() if p.read_bytes() != before[p]}
        self.assertEqual({choices[q] for q in ("14b", "17a", "19d")}, changed)
        self.assertTrue(all(p.read_text() == "postgres" for p in changed))
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual(12345, json.loads(path.read_text())["suspendedAfterMs"])
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, profiles.CHECKPOINT, original=True)
        self.assertEqual("postgres", choices["19d"].read_text())

    def test_revalidation_requires_four_losses_by_the_applied_plan(self):
        pg = dict(status="ok", client_ms=100)
        opt = dict(status="ok", client_ms=106, applied=True)
        loss = dict(postgres=pg, optimized=opt, result="matched")
        timeout = dict(postgres=pg, optimized=dict(status="timeout", applied=True), result="incomplete")
        self.assertTrue(profiles.repeated_loss([timeout, timeout, timeout, loss]))
        self.assertFalse(profiles.repeated_loss([loss] * 3))
        for other in [dict(loss, optimized=dict(opt, client_ms=105)),
                      dict(loss, optimized=dict(opt, applied=False)),
                      dict(loss, result="different"),
                      dict(timeout, postgres=dict(status="timeout"))]:
            with self.subTest(other=other):
                self.assertFalse(profiles.repeated_loss([loss, loss, loss, other]))

    def test_upgrade_respects_recalibration_or_absent_choice(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT, original=True)
        choices = {e["id"]: self.dir / (e["seed"] + ".choice") for e in self.data["entries"]}
        choices["14b"].write_text("rows:" + "a" * 64)
        choices["17a"].unlink()
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual("rows:" + "a" * 64, choices["14b"].read_text())
        self.assertFalse(choices["17a"].exists())
        self.assertEqual("postgres", choices["19d"].read_text())

    def test_review_rejects_a_different_release_with_the_same_calibration_times(self):
        self.data["entries"][0]["seed"] = "b" * 64
        with self.assertRaises(ValueError):
            profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertFalse(self.dir.exists())

    def test_local_recalibration_can_select_the_same_hint_again(self):
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        entry = next(e for e in self.data["entries"] if e["id"] == "14b")
        profile = dict(entry["profile"], measuredAt="2027-01-01T00:00:00Z")
        (self.dir / (profile["key"] + ".json")).write_text(json.dumps(profile))
        choice = self.dir / (entry["seed"] + ".choice")
        choice.write_text("rows:" + profile["key"])
        profiles.install(self.data, self.dir, profiles.CHECKPOINT)
        self.assertEqual("rows:" + profile["key"], choice.read_text())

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
