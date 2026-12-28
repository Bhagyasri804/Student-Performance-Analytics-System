import unittest
from analytics.exam_summary import summarize_exams
from route_fixtures import SeededRouteCase
class ExamSummaryTests(unittest.TestCase):
    def test_pass_rate_ignores_missing_marks(self):
        rows=[{"exam_name":"Mid","percentage":value} for value in (40,20,None,100)]
        result=summarize_exams(rows)[0]
        self.assertEqual((result["entry_count"],result["subject_count"],result["passed_count"],result["below_pass_count"],result["missing_count"]),(4,3,2,1,1))
        self.assertEqual(result["pass_rate"],66.67)
        self.assertEqual(result["average_percentage"],53.33)
    def test_empty_and_missing_only(self):
        self.assertEqual(summarize_exams([]),[])
        self.assertIsNone(summarize_exams([{"exam_name":"Final","percentage":None}])[0]["pass_rate"])
class ExamSummaryRouteTests(SeededRouteCase):
    def test_page_displays_only_personal_exams(self):
        self.authenticate(2)
        body=self.client.get("/student/performance").get_data(as_text=True)
        self.assertIn("Exam-wise Breakdown",body)
        self.assertIn("exam_name=Mid",body)
        self.assertNotIn("exam_name=Final",body)
