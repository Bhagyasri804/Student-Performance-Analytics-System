from route_fixtures import SeededRouteCase
from database import get_connection
class TeacherDirectoryTests(SeededRouteCase):
    def test_assignment_filter_options(self):
        db=get_connection(self.path)
        try:
            db.executemany("INSERT INTO teachers (id,full_name,employee_id) VALUES (?,?,?)",[(1,"Ready Teacher","T1"),(2,"Waiting Teacher","T2")])
            db.execute("INSERT INTO teacher_class_assignments (teacher_id,class_name) VALUES (1,'A')")
            db.execute("INSERT INTO teacher_subject_assignments (teacher_id,subject_id) VALUES (1,1)")
            db.commit()
        finally:
            db.close()
        self.authenticate(1)
        ready=self.client.get("/teachers/?assignment=ready").get_data(as_text=True)
        self.assertIn("Ready Teacher",ready)
        self.assertIn("M_1",ready)
        self.assertNotIn("Waiting Teacher",ready)
        missing=self.client.get("/teachers/?assignment=no_subjects").get_data(as_text=True)
        self.assertIn("Waiting Teacher",missing)
        self.assertNotIn("Ready Teacher",missing)
        self.authenticate(2)
        self.assertEqual(self.client.get("/teachers/?assignment=ready").status_code,403)
