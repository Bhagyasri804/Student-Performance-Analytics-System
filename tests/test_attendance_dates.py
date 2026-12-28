import unittest
from routes.attendance import _is_valid_date
class AttendanceDateTests(unittest.TestCase):
    def test_calendar_dates(self):
        self.assertTrue(_is_valid_date("2024-02-29"))
        self.assertTrue(_is_valid_date("2026-12-28"))
    def test_noncanonical_dates(self):
        for value in ["20260201","2026-W01-1","2026-2-01","2026-02-30","2025-02-29","",None]:
            with self.subTest(value=value):
                self.assertFalse(_is_valid_date(value))
