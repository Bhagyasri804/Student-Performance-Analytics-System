from route_fixtures import SeededRouteCase
class SubjectSearchTests(SeededRouteCase):
    def test_wildcard_matches_only_literal_subject_code(self):
        self.authenticate(1)
        response=self.client.get("/subjects/?search=_")
        self.assertEqual(response.status_code,200)
        body=response.get_data(as_text=True)
        self.assertIn("Math",body)
        self.assertNotIn("Science Exclusive",body)
