import io
import unittest
from flask import Flask
from openpyxl import load_workbook
from routes.reports import _build_xlsx_response
class ExcelLayoutTests(unittest.TestCase):
    def test_layout_and_values(self):
        with Flask(__name__).test_request_context():
            response=_build_xlsx_response("test","Marks",["Student","Score"],[["X"*100,99.5]])
            response.direct_passthrough=False
            book=load_workbook(io.BytesIO(response.get_data()))
            sheet=book.active
            self.assertEqual(sheet.freeze_panes,"A2")
            self.assertEqual(sheet.auto_filter.ref,"A1:B2")
            self.assertTrue(sheet["A1"].font.bold)
            self.assertEqual(sheet.column_dimensions["A"].width,45)
            self.assertEqual(sheet["B2"].value,99.5)
            book.close()
