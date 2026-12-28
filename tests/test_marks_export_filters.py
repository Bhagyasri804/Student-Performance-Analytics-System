import csv
import io
from route_fixtures import SeededRouteCase
class MarksExportFilterTests(SeededRouteCase):
    def rows(self,url):
        response=self.client.get(url)
        self.assertEqual(response.status_code,200)
        return list(csv.reader(io.StringIO(response.get_data(as_text=True))))
    def test_combined_filters(self):
        self.authenticate(1)
        rows=self.rows("/reports/export/marks/csv?exam_name=mid&result=D&search=M_1")
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][0],"R1")
        self.assertEqual(rows[1][-1],"D")
    def test_student_scope_and_invalid_selection(self):
        self.authenticate(2)
        self.assertEqual(len(self.rows("/reports/export/marks/csv?result=A%2B")),1)
        self.assertEqual(len(self.rows("/reports/export/marks/csv?exam_name=Mid")),2)
        self.assertEqual(self.client.get("/reports/export/marks/csv?result=invalid").status_code,400)
        self.assertEqual(self.client.get("/reports/export/marks/csv?subject_id=999999999999999999999").status_code,400)
