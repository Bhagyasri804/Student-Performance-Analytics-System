from route_fixtures import SeededRouteCase
from analytics.date_ranges import attendance_date_conditions,validate_date_range
class AttendancePeriodTests(SeededRouteCase):
    def test_invalid_and_valid_ranges(self):
        self.assertEqual(validate_date_range("2026-01-01","2026-01-31"),("2026-01-01","2026-01-31"))
        for start,end in [("2026-02-30",""),("2026-03-01","2026-01-01"),("20260101","")]:
            with self.assertRaises(ValueError):
                attendance_date_conditions(start,end)
    def test_period_keeps_students_with_no_records(self):
        self.authenticate(1)
        html=self.client.get("/attendance/?start_date=2026-01-01&end_date=2026-01-31").get_data(as_text=True)
        self.assertIn("2026-01-10",html)
        self.assertNotIn("2026-02-10",html)
        self.assertNotIn("2026-03-10",html)
        self.assertIn("Learner Two",html)
        self.assertIn("100.00%",html)
        self.assertEqual(self.client.get("/attendance/?start_date=2026-02-01&end_date=2026-01-01").status_code,400)
