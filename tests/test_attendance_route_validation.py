from route_fixtures import SeededRouteCase
class AttendanceRouteTests(SeededRouteCase):
    def test_unsupported_mode_does_not_insert(self):
        self.authenticate(1)
        result=self.client.post("/attendance/record",data={"csrf_token":"test-token","mode":"unknown",
            "student_id":"1","attendance_date":"2026-04-10","status":"Present"})
        self.assertEqual(result.status_code,200)
        self.assertIn("valid attendance recording mode",result.get_data(as_text=True))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM attendance"),3)
