import os
import unittest
from unittest.mock import patch

from reporting import output_format


class BehaviorTests(unittest.TestCase):
    def test_configured_format(self):
        self.assertEqual(output_format(None, "json"), "json")

    def test_explicit_format(self):
        with patch.dict(os.environ, {"REPORT_FORMAT": "text"}):
            self.assertEqual(output_format("csv", "json"), "csv")
