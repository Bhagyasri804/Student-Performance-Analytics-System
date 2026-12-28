from analytics.mark_filters import matches_result, filter_marks
from route_fixtures import SeededRouteCase
from database import get_connection
class MarkResultTests(SeededRouteCase):
    def test_result_boundaries(self):
        self.assertTrue(matches_result(40,"pass"))
        self.assertTrue(matches_result(39.99,"fail"))
        self.assertTrue(matches_result(None,"missing"))
        self.assertFalse(matches_result(None,"fail"))
        self.assertTrue(matches_result(90,"A+"))
    def test_staff_and_student_filter(self):
        db=get_connection(self.path)
        try:
            db.execute("INSERT INTO marks (student_id,subject_id,exam_name,marks_obtained,max_marks) VALUES (1,1,'Low Score',30,100)")
            db.commit()
        finally:
            db.close()
        self.authenticate(1)
        body=self.client.get("/marks/?result=fail").get_data(as_text=True)
        self.assertIn("Low Score",body)
        self.assertNotIn("100.00%",body)
        self.authenticate(2)
        body=self.client.get("/student/marks?result=fail").get_data(as_text=True)
        self.assertIn("Low Score",body)
        self.assertNotIn("40.00%",body)
        self.assertEqual(self.client.get("/student/marks?result=invalid").status_code,400)
