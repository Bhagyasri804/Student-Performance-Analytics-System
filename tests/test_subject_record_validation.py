from route_fixtures import SeededRouteCase
class SubjectRecordTests(SeededRouteCase):
    def test_invalid_subject_code_keeps_name(self):
        self.authenticate(1)
        response=self.client.post("/subjects/add",data={"csrf_token":"test-token","subject_code":"X"*51,"subject_name":"New Course"})
        self.assertEqual(response.status_code,400)
        self.assertIn("New Course",response.get_data(as_text=True))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM subjects"),2)
    def test_duplicate_subject_code_and_invalid_edit(self):
        self.authenticate(1)
        duplicate=self.client.post("/subjects/add",data={"csrf_token":"test-token","subject_code":"M_1","subject_name":"Duplicate"})
        self.assertEqual(duplicate.status_code,409)
        response=self.client.post("/subjects/edit/1",data={"csrf_token":"test-token","subject_code":"M_1","subject_name":""})
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.scalar("SELECT subject_name FROM subjects WHERE id=1"),"Math")
