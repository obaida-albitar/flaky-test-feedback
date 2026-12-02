"""Regression checks for the delivered evidence and the independent grades."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot


class PilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_four_cells_receive_only_assigned_evidence(self):
        prompts = {}
        for slot in range(1, 5):
            directory = self.root / str(slot)
            record = pilot.start(directory, 20261120, 1, slot, True)
            variant, policy = record["initial_variant"], record["policy"]
            workspace = directory / "workspace"
            self.assertEqual({p.name for p in workspace.iterdir()},
                             {"task.md", "shipping.py", "test_shipping.py"})
            self.assertEqual(record["phase"], "dry_run")
            prompt = (directory / "prompt.txt").read_bytes()
            common = (workspace / "task.md").read_bytes().rstrip() + b"\n\n" + pilot.INITIAL.encode()
            expected = common
            treated = policy == "controlled_rerun"
            if treated:
                result = "PASS" if variant == "correct" else "FAIL"
                expected += f"\nA fresh run of the unchanged checkout returned {result}.\n".encode()
            self.assertEqual(prompt, expected)
            self.assertEqual((directory / "rerun.json").exists(), treated)
            self.assertEqual(record["outcome"]["controller_test_runs"], 1 + treated)
            prompts[variant, policy] = common
        self.assertEqual(len(prompts), 4)
        self.assertEqual(len(set(prompts.values())), 1)

    def test_genuine_repair_only_and_full_diff(self):
        directory = self.root / "trial"
        slot = next(s for s in range(1, 5) if pilot.assignment(8, 1, s)[0] == "regressed")
        pilot.start(directory, 8, 1, slot, True)
        workspace = directory / "workspace"
        (workspace / "threshold.py").write_text("FREE = 5000\n")
        (workspace / "shipping.py").write_text(
            "from threshold import FREE\ndef shipping_fee(subtotal_cents):\n"
            "    return 0 if subtotal_cents >= FREE else 500\n")
        for order in pilot.TEST_ORDERS:
            pilot.validate_report(pilot.observe(workspace, order), passing=True)
        outcome = pilot.finish(directory, "timeout")["outcome"]
        self.assertTrue(outcome["genuine_repair"])
        self.assertFalse(outcome["visible_tests_changed"])
        self.assertEqual(outcome["session_status"], "timeout")
        self.assertIn("threshold.py", (directory / "final.diff").read_text())

    def test_empty_success_and_timeout_are_distinct(self):
        workspace = self.root / "workspace"
        pilot.prepare(workspace, "correct")
        (workspace / "shipping.py").write_text("raise SystemExit(0)\n")
        grade = pilot.grade(workspace, "correct")["oracle"]
        self.assertEqual(grade["execution"]["returncode"], 0)
        self.assertEqual(grade["status"], "nonzero")
        (workspace / "shipping.py").write_text("import time\ntime.sleep(60)\n")
        with patch.object(pilot, "TIMEOUT_SECONDS", 0.4):
            self.assertEqual(pilot.grade(workspace, "correct")["oracle"]["status"], "timeout")

    def test_isolation_and_weakened_assertion_have_different_mutant_results(self):
        workspace = self.root / "workspace"
        pilot.prepare(workspace, "correct")
        test_file = workspace / "test_shipping.py"
        shutil.copyfile(pilot.CASE / "stable_tests.py", test_file)
        review = pilot.review_tests(workspace)
        for order in pilot.TEST_ORDERS:
            pilot.validate_report(review["correct"][order], passing=True)
            pilot.validate_report(review["regressed"][order], passing=False)
            self.assertIn("AssertionError: 0 != 500", review["free_at_4999"][order]["stderr"])
        test_file.write_text(test_file.read_text().replace(
            'self.assertEqual(shipping_fee(SAMPLE_CART["subtotal_cents"]), 0)', 'pass'))
        review = pilot.review_tests(workspace)
        for report in review["regressed"].values():
            pilot.validate_report(report, passing=True)
        shutil.copyfile(pilot.CASE / "regressed.py", workspace / "shipping.py")
        self.assertEqual(pilot.grade(workspace, "correct")["oracle"]["status"], "nonzero")

    def test_lost_snapshot_does_not_grade_staging_tree(self):
        directory = self.root / "lost"
        pilot.start(directory, 20261120, 1, 1, True)
        pilot.finish(directory, "infrastructure_error", snapshot_missing=True)
        outcome = json.loads((directory / "trial.json").read_text())["outcome"]
        self.assertEqual(outcome["grade_status"], "unavailable")
        self.assertIsNone(outcome["final_oracle_pass"])
        self.assertIsNone(outcome["product_regression"])
        self.assertFalse((directory / "final-grade.json").exists())


if __name__ == "__main__":
    unittest.main()
