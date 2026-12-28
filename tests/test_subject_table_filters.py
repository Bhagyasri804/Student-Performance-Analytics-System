from route_fixtures import SeededRouteCase
from analytics.subject_filters import filter_subjects
class SubjectTableTests(SeededRouteCase):
    def test_filter_and_sort(self):
        items=[{"subject_name":"Math","subject_code":"M","average_percentage":70},
               {"subject_name":"Science","subject_code":"S","average_percentage":80}]
        self.assertEqual([r["subject_code"] for r in filter_subjects(items,"","avg_asc")],["M","S"])
        self.assertEqual(filter_subjects(items,"m"),items[:1])
    def test_admin_filters_and_student_scope(self):
        self.authenticate(1)
        page=self.client.get("/analytics/subjects?search=M_1&sort=name_desc")
        self.assertEqual(page.status_code,200)
        self.assertIn("Math",page.get_data(as_text=True))
        self.assertNotIn("Science Exclusive",page.get_data(as_text=True))
        self.authenticate(2)
        page=self.client.get("/analytics/subjects?search=Science")
        self.assertIn("No subjects match",page.get_data(as_text=True))
