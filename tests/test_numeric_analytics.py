import unittest
from analytics.grading import calculate_percentage, calculate_grade,format_percentage
class NumericAnalyticsTests(unittest.TestCase):
    def test_invalid_scores(self):
        for score,maximum in [(float("nan"),100),(1,float("inf")),(-1,100),(101,100)]:
            self.assertIsNone(calculate_percentage(score,maximum))
    def test_large_finite_scores(self):
        self.assertEqual(calculate_percentage(1e308,1e308),100.0)
    def test_invalid_display_values(self):
        for value in [None,float("inf"),float("nan"),-1,101]:
            self.assertEqual(calculate_grade(value),"N/A")
            self.assertEqual(format_percentage(value),"—")
