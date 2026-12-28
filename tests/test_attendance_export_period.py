import csv
import io
from route_fixtures import SeededRouteCase
from openpyxl import load_workbook
class AttendanceExportTests(SeededRouteCase):
    def test_csv_matches_date_and_status(self):
        self.authenticate(1)
        response=self.client.get("/reports/export/attendance/csv?start_date=2026-01-01&end_date=2026-02-28&status=Late&search=Learner")
        self.assertEqual(response.status_code,200)
        rows=list(csv.reader(io.StringIO(response.get_data(as_text=True))))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][0],"2026-02-10")
        self.assertEqual(rows[1][-1],"Late")
    def test_excel_keeps_student_scope(self):
        self.authenticate(2)
        response=self.client.get("/reports/export/attendance/xlsx?start_date=2026-03-01")
        book=load_workbook(io.BytesIO(response.data))
        self.assertEqual(book.active.max_row,1)
        book.close()
        self.assertEqual(self.client.get("/reports/export/attendance/csv?status=wrong").status_code,400)
