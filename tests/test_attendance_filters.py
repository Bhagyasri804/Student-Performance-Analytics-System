import unittest
from analytics.attendance_filters import filter_attendance
class AttendanceFilterTests(unittest.TestCase):
    def setUp(self):
        self.records=[{"attendance_date":"2026-01-10","status":"Present"},{"attendance_date":"2026-01-11","status":"Late"},{"attendance_date":"2026-02-01","status":"Absent"}]
    def test_filter_combinations(self):
        self.assertEqual(filter_attendance(self.records),self.records)
        self.assertEqual(filter_attendance(self.records,"2026-01"),self.records[:2])
        self.assertEqual(filter_attendance(self.records,"2026-01","Late"),self.records[1:2])
        self.assertEqual(filter_attendance(self.records,"2026-03"),[])
    def test_invalid_filter(self):
        for month,status in [("2026-13",""),("2026-1",""),("","Unknown")]:
            with self.subTest(month=month,status=status),self.assertRaises(ValueError):
                filter_attendance(self.records,month,status)
