import unittest

from tagging import canonical_tags


class BehaviorTests(unittest.TestCase):
    def test_source_order(self):
        labels = list(set(["beta", "alpha"]))
        self.assertEqual(canonical_tags(labels), ["beta", "alpha"])

    def test_repeated_spelling(self):
        self.assertEqual(canonical_tags([" Go ", "", "GO"]), ["go"])
