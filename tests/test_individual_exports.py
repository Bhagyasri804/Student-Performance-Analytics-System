import csv
import io
from route_fixtures import SeededRouteCase
from database import get_connection
class IndividualExportTests(SeededRouteCase):
    def test_admin_can_export_one_student(self):
        self.authenticate(1)
        for report in ("students","marks","attendance"):
            response=self.client.get(f"/reports/export/{report}/csv?student_id=1")
            self.assertEqual(response.status_code,200)
            records=list(csv.reader(io.StringIO(response.get_data(as_text=True))))
            self.assertGreater(len(records),1)
            self.assertIn("Learner One",str(records))
            self.assertNotIn("Learner Two",str(records))
    def test_student_and_teacher_scope(self):
        self.authenticate(2)
        self.assertEqual(self.client.get("/reports/export/marks/csv?student_id=2").status_code,403)
        db=get_connection(self.path)
        try:
            db.execute("INSERT INTO users (id,full_name,email,username,password_hash,role) VALUES (3,'Teacher','t@example.test','teacher','unused','Teacher')")
            db.execute("INSERT INTO teachers (id,user_id,full_name,email) VALUES (3,3,'Teacher','t@example.test')")
            db.execute("INSERT INTO teacher_class_assignments (teacher_id,class_name) VALUES (3,'B')")
            db.commit()
        finally:
            db.close()
        self.authenticate(3)
        self.assertEqual(self.client.get("/reports/export/attendance/csv?student_id=1").status_code,403)
