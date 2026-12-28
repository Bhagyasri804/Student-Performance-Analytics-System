from route_fixtures import SeededRouteCase
class StudentAnalyticsRouteTests(SeededRouteCase):
    def test_subject_page_only_contains_own_scores(self):
        self.authenticate(2)
        page=self.client.get("/analytics/subjects")
        self.assertEqual(page.status_code,200)
        body=page.get_data(as_text=True)
        self.assertIn("Math",body)
        self.assertIn("40.00%",body)
        self.assertNotIn("Science Exclusive",body)
        self.assertNotIn("70.00%",body)
    def test_admin_sees_school_subjects(self):
        self.authenticate(1)
        page=self.client.get("/analytics/subjects")
        self.assertEqual(page.status_code,200)
        self.assertIn("Science Exclusive",page.get_data(as_text=True))
