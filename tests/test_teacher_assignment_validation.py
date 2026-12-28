from route_fixtures import SeededRouteCase
from database import get_connection
class TeacherAssignmentValidationTests(SeededRouteCase):
    def test_invalid_subject_selection_preserves_existing_assignment(self):
        db=get_connection(self.path)
        try:
            db.execute("INSERT INTO teachers (id,full_name) VALUES (1,'Teacher')")
            db.execute("INSERT INTO teacher_subject_assignments (teacher_id,subject_id) VALUES (1,1)")
            db.commit()
        finally:
            db.close()
        self.authenticate(1)
        for values in (["2","999"],["2",str(2**63)],["bad"]):
            response=self.client.post("/teachers/1/assignments",data={"csrf_token":"test-token","action":"save_subjects","subject_ids":values},follow_redirects=True)
            self.assertEqual(response.status_code,200)
            self.assertEqual(self.scalar("SELECT subject_id FROM teacher_subject_assignments WHERE teacher_id=1"),1)
        self.client.post("/teachers/1/assignments",data={"csrf_token":"test-token","action":"save_subjects","subject_ids":["2","2"]})
        self.assertEqual(self.scalar("SELECT subject_id FROM teacher_subject_assignments WHERE teacher_id=1"),2)
    def test_oversized_teacher_fields_rejected(self):
        self.authenticate(1)
        response=self.client.post("/teachers/add",data={"csrf_token":"test-token","full_name":"Teacher One",
            "email":"teacher@example.test","username":"teacher1","password":"Password!8","confirm_password":"Password!8",
            "employee_id":"X"*51,"department":"Y"*101})
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM teachers"),0)
