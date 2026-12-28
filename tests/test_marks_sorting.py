import unittest
from analytics.mark_sorting import sort_marks,parse_subject_id
from route_fixtures import SeededRouteCase
class MarksSortingTests(unittest.TestCase):
    def test_nulls_are_last_for_both_score_orders(self):
        rows=[{"id":1,"percentage":None},{"id":2,"percentage":90},{"id":3,"percentage":40}]
        self.assertEqual([r["id"] for r in sort_marks(rows,"score_desc")],[2,3,1])
        self.assertEqual([r["id"] for r in sort_marks(rows,"score_asc")],[3,2,1])
    def test_safe_subject_ids(self):
        self.assertEqual(parse_subject_id("3"),3)
        for value in ("bad","0","-1",str(2**63)):
            with self.assertRaises(ValueError):
                parse_subject_id(value)
class MarksSortRouteTests(SeededRouteCase):
    def test_staff_order_and_bad_subjects(self):
        self.authenticate(1)
        body=self.client.get("/marks/?sort=score_desc").get_data(as_text=True)
        self.assertLess(body.index("100.00%"),body.index("40.00%"))
        self.assertEqual(self.client.get("/marks/?subject_id=999999999999999999999").status_code,400)
        self.authenticate(2)
        self.assertEqual(self.client.get("/student/marks?subject_id=abc").status_code,400)
