from route_fixtures import SeededRouteCase
class MarksRouteTests(SeededRouteCase):
    def test_nonfinite_post_cannot_add_marks(self):
        self.authenticate(1)
        result = self.client.post("/marks/add",data={"csrf_token":"test-token","student_id":"1",
            "subject_id":"1","exam_name":"Invalid","marks_obtained":"NaN","max_marks":"100"})
        self.assertEqual(result.status_code,200)
        self.assertIn("finite numbers",result.get_data(as_text=True))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM marks"),3)
