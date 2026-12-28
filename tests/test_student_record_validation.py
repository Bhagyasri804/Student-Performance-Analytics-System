from route_fixtures import SeededRouteCase
from record_validation import student_form_values
class StudentRecordValidationTests(SeededRouteCase):
    def test_blank_email_and_unicode_name(self):
        values=student_form_values({"roll_number":" R22 ","name":"లక్ష్మి","class_name":"A","email":""})
        self.assertEqual(values["roll_number"],"R22")
        self.assertIsNone(values["email"])
    def test_create_invalid_and_duplicate(self):
        self.authenticate(1)
        data={"csrf_token":"test-token","roll_number":"NEW","name":"New Learner","class_name":"A","email":"a@@example.com"}
        response=self.client.post("/students/add",data=data)
        self.assertEqual(response.status_code,400)
        self.assertIn("New Learner",response.get_data(as_text=True))
        data.update(email="",roll_number="R1")
        self.assertEqual(self.client.post("/students/add",data=data).status_code,409)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM students"),2)
    def test_invalid_edit_does_not_change_record(self):
        self.authenticate(1)
        response=self.client.post("/students/edit/1",data={"csrf_token":"test-token","roll_number":"R1","name":"X"*101,"class_name":"B"})
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.scalar("SELECT class_name FROM students WHERE id=1"),"A")
        duplicate=self.client.post("/students/edit/1",data={"csrf_token":"test-token","roll_number":"R2","name":"Revised Learner","class_name":"B"})
        self.assertEqual(duplicate.status_code,409)
        self.assertIn("Revised Learner",duplicate.get_data(as_text=True))
