import unittest
from analytics.grading import calculate_grade, calculate_percentage, mark_highest_marks
class GradeBoundaryTests(unittest.TestCase):
    def test_grade_cutoffs(self):
        for value, grade in [(100,"A+"),(90,"A+"),(89.99,"A"),(80,"A"),(70,"B+"),(60,"B"),(50,"C"),(40,"D"),(39.99,"F"),(None,"N/A")]:
            with self.subTest(value=value):
                self.assertEqual(calculate_grade(value), grade)
    def test_percentage_handles_missing_and_zero(self):
        self.assertIsNone(calculate_percentage(None,100))
        self.assertIsNone(calculate_percentage(5,0))
        self.assertEqual(calculate_percentage(1,3),33.33)
    def test_tied_highest_records(self):
        records=[{"subject":1,"marks_obtained":9},{"subject":1,"marks_obtained":9},{"subject":1,"marks_obtained":2},{"subject":2,"marks_obtained":None}]
        mark_highest_marks(records,"subject")
        self.assertEqual([r["is_highest_marks"] for r in records],[True,True,False,False])
