import unittest
from datetime import datetime, timezone

from archiving import archive_day


class BehaviorTests(unittest.TestCase):
    def test_month_start(self):
        midnight = datetime(2024, 3, 1, 0, 30, tzinfo=timezone.utc)
        self.assertEqual(archive_day(int(midnight.timestamp())), "2024-03-01")

    def test_leap_day(self):
        noon = datetime(2024, 2, 29, 12, tzinfo=timezone.utc)
        self.assertEqual(archive_day(int(noon.timestamp())), "2024-02-29")
