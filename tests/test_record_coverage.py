from route_fixtures import SeededRouteCase
from database import get_connection
from analytics.record_coverage import class_record_coverage
class RecordCoverageTests(SeededRouteCase):
    def test_coverage_counts_do_not_multiply_rows(self):
        db=get_connection(self.path)
        try:
            db.execute("INSERT INTO students (roll_number,name,class_name) VALUES ('R3','No Records','A')")
            db.execute("INSERT INTO students (roll_number,name,class_name) VALUES ('R4','Other Class','B')")
            db.commit()
            row=class_record_coverage(db,["A"],[2])[0]
            self.assertEqual((row["student_count"],row["with_marks"],row["with_attendance"],row["with_both"]),(3,1,2,1))
            self.assertEqual(row["complete_rate"],33.33)
            self.assertEqual(class_record_coverage(db,[],[1]),[])
            self.assertEqual(class_record_coverage(db,["A"],[])[0]["with_marks"],0)
        finally:
            db.close()
    def test_coverage_page_roles(self):
        self.authenticate(1)
        page=self.client.get("/analytics/coverage")
        self.assertEqual(page.status_code,200)
        self.assertIn("Academic Record Coverage",page.get_data(as_text=True))
        self.authenticate(2)
        self.assertEqual(self.client.get("/analytics/coverage").status_code,403)
