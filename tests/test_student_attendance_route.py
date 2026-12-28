from route_fixtures import SeededRouteCase
class StudentAttendanceRouteTests(SeededRouteCase):
    def test_filters_remain_student_scoped(self):
        self.authenticate(2)
        response=self.client.get("/student/attendance?month=2026-02&status=Late")
        self.assertEqual(response.status_code,200)
        body=response.get_data(as_text=True)
        self.assertIn("2026-02-10",body)
        self.assertNotIn("2026-01-10",body)
        self.assertNotIn("2026-03-10",body)
    def test_invalid_month_returns_400(self):
        self.authenticate(2)
        self.assertEqual(self.client.get("/student/attendance?month=2026-13").status_code,400)
