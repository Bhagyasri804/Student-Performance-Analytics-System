import csv
import io
import unittest
from flask import Flask
from openpyxl import load_workbook
from routes.reports import _sanitize_cell, _build_csv_response, _build_xlsx_response
class SpreadsheetSafetyTests(unittest.TestCase):
    def test_dangerous_values(self):
        for value in ["=1+1"," +4","@SUM(A1)","\ttext","\n=42","-3"]:
            self.assertEqual(_sanitize_cell(value),"'"+value)
        self.assertEqual(_sanitize_cell(-3),-3)
        self.assertEqual(_sanitize_cell("A normal name"),"A normal name")
    def test_csv_and_workbook_cells(self):
        with Flask(__name__).test_request_context():
            csv_response=_build_csv_response("test",["=unsafe"],[[" +1"]])
            self.assertEqual(list(csv.reader(io.StringIO(csv_response.get_data(as_text=True)))),[["'=unsafe"],["' +1"]])
            xlsx=_build_xlsx_response("test","Report",["=unsafe"],[[" +1"]])
            xlsx.direct_passthrough=False
            book=load_workbook(io.BytesIO(xlsx.get_data()))
            self.assertEqual(book.active["A1"].value,"'=unsafe")
            self.assertEqual(book.active["A2"].data_type,"s")
            book.close()
