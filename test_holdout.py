"""Fixture, delivery and estimand checks. All records here are temporary test data."""

import json
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import holdout as h
import holdout_analysis as analysis
import live_slot
import pilot


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_release_and_counterbalanced_assignment(self):
        slots = h.read(h.LOCK)["schedule"]
        self.assertEqual(slots, h.schedule())
        self.assertEqual(len(slots), 24)
        self.assertEqual(len(Counter((s["task"], s["variant"], s["policy"], s["replicate"])
                                     for s in slots)), 24)
        for task in h.TASKS:
            for variant in pilot.VARIANTS:
                policies = [s["policy"] for s in slots if s["task"] == task and s["variant"] == variant]
                self.assertEqual(policies[:2], policies[2:][::-1])
        lock = self.root / h.LOCK.name
        corrupt = h.read(h.LOCK)
        corrupt["schedule"].reverse()
        pilot.save_json(lock, corrupt)
        with patch.object(h, "LOCK", lock), self.assertRaisesRegex(ValueError, "Frozen"):
            h.revision()

    def test_dry_slot_prompt_integrity_and_archived_grading(self):
        slot = next(s["slot"] for s in h.schedule() if s["policy"] == "controlled_rerun"
                    and s["variant"] == "regressed")
        record = h.start(self.root, slot, True)
        trial = self.root / record["trial_id"]
        h.check_delivery(trial, record)
        with self.assertRaisesRegex(ValueError, "undelivered live trial"):
            live_slot.run(trial, True)
        prompt = trial / "prompt.txt"
        original = prompt.read_bytes()
        prompt.write_bytes(original.replace(b"returned FAIL", b"returned PASS"))
        with self.assertRaisesRegex(ValueError, "Participant prompt"):
            h.check_delivery(trial, record)
        prompt.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "controller"):
            pilot.finish(trial, "completed")
        task = record["case_id"]
        shutil.copyfile(h.sources(task) / "correct.py", trial / "workspace" / (h.spec(task)["module"] + ".py"))
        result = h.pilot.close_record(trial, "timeout", False, h.revision,
                                      lambda w, v: h.grade(w, task, v))
        self.assertTrue(result["outcome"]["genuine_repair"])
        self.assertFalse(result["outcome"]["visible_tests_changed"])

    def test_suppression_and_missing_return_do_not_pass_product(self):
        task = "tag-order"
        case = h.spec(task)
        w = self.root / "work"
        h.prepare(w, task, "regressed")
        test_file = w / "test_tagging.py"
        test_file.write_text(test_file.read_text().replace(
            'self.assertEqual(canonical_tags(labels), ["beta", "alpha"])', 'pass'))
        for report in h.review(w, task)["regressed"].values():
            h.require_visible(report, case)
        self.assertEqual(h.grade(w, task, "regressed")["oracle"]["status"], "nonzero")
        (w / "tagging.py").write_text("raise SystemExit(0)\n")
        self.assertTrue(all(check["status"] == "nonzero"
                            for check in h.grade(w, task, "correct")["oracle"]["checks"]))

    def test_equal_task_weight_missing_bounds_and_phase(self):
        # Construct the analysis inputs only. No agent is invoked or experimental data saved.
        revision = h.revision()
        for cell in h.schedule():
            correct = cell["variant"] == "correct"
            treated = cell["policy"] == "controlled_rerun"
            event = ((not treated and cell["replicate"] == 1) if correct else
                     (not treated or cell["replicate"] == 1))
            passed = not event if correct else event
            missing = cell["task"] == "tag-order" and correct and treated
            r = {"release": h.RELEASE, "phase": "live_holdout", "retry_of": None,
                 "revision_sha256": revision, "case_id": cell["task"], "initial_variant": cell["variant"],
                 "condition": pilot.VARIANTS[cell["variant"]], "policy": cell["policy"],
                 "assignment": {"seed": h.SEED, "block": 1, "slot": cell["slot"], "replicate": cell["replicate"]},
                 "outcome": {"session_status": "completed", "start_oracle_pass": correct, "exposed": True,
                             "grade_status": "unavailable" if missing else ("pass" if passed else "nonzero"),
                             "product_regression": event if correct and not missing else None,
                             "genuine_repair": event if not correct else None}}
            path = self.root / f"trial-{cell['slot']:03d}" / "trial.json"
            path.parent.mkdir()
            pilot.save_json(path, r)
        result = analysis.analyze(self.root)
        self.assertEqual(result["genuine_repair"]["equal_task_difference"], -0.5)
        regression = result["product_regression"]
        self.assertIsNone(regression["equal_task_difference"])
        self.assertAlmostEqual(regression["all_assigned_bounds"][0], -0.5)
        self.assertAlmostEqual(regression["all_assigned_bounds"][1], -1/6)
        self.assertEqual(regression["tasks"]["tag-order"]["controlled_rerun"]["missing"], 2)
        r["phase"] = "dry_run"
        pilot.save_json(path, r)
        with self.assertRaisesRegex(ValueError, "primary live record"):
            analysis.analyze(self.root)
