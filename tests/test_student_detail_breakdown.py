from route_fixtures import SeededRouteCase
from analytics.admin_analytics import get_student_detail_analytics
from analytics.student_subject_summary import summarize_subject_marks
class StudentDetailBreakdownTests(SeededRouteCase):
    def test_scope_excludes_other_subjects(self):
        detail=get_student_detail_analytics(self.path,2,[1])
        self.assertEqual([row["subject_code"] for row in detail["subject_breakdown"]],["M_1"])
        self.assertEqual([row["exam_name"] for row in detail["exam_breakdown"]],["Mid"])
        self.assertEqual(detail["subject_breakdown"][0]["pass_rate"],100)
        self.assertEqual(get_student_detail_analytics(self.path,2,[])["subject_breakdown"],[])
    def test_missing_values_are_not_failed_scores(self):
        rows=[dict(subject_id=1,subject_name="Math",subject_code="M",percentage=value) for value in [None,20,80]]
        summary=summarize_subject_marks(rows)[0]
        self.assertEqual((summary["passed"],summary["below_pass"],summary["missing"],summary["pass_rate"]),(1,1,1,50))
    def test_staff_page_contains_breakdowns(self):
        self.authenticate(1)
        response=self.client.get("/students/1")
        self.assertEqual(response.status_code,200)
        self.assertIn("Subject Performance Summary",response.get_data(as_text=True))
