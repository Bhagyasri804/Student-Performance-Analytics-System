import unittest
from analytics.monthly_attendance import summarize_months
from route_fixtures import SeededRouteCase
class MonthlyAttendanceTests(unittest.TestCase):
    def test_month_buckets_and_percentages(self):
        records=[{"attendance_date":d,"status":s} for d,s in [
            ("2026-01-01","Present"),("2026-01-02","Late"),("2026-01-03","Absent"),
            ("2026-02-01","Present"),("broken","Present")]]
        months=summarize_months(records)
        self.assertEqual([r["month"] for r in months],["2026-02","2026-01"])
        self.assertEqual(months[1]["percentage"],33.33)
        self.assertEqual(months[1]["total"],3)
        self.assertEqual(summarize_months([]),[])
class MonthlyAttendanceRouteTests(SeededRouteCase):
    def test_student_months_are_private(self):
        self.authenticate(2)
        body=self.client.get("/student/attendance").get_data(as_text=True)
        self.assertIn("Monthly Attendance",body)
        self.assertIn("2026-02",body)
        self.assertNotIn("2026-03",body)
