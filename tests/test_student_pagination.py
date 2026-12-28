from pagination import make_page
from route_fixtures import SeededRouteCase
from database import get_connection
class StudentPaginationTests(SeededRouteCase):
    def test_bounds_and_empty_page(self):
        empty=make_page(0,"99","bad")
        self.assertEqual((empty.number,empty.first,empty.last),(1,0,0))
        page=make_page(26,"99","10")
        self.assertEqual((page.number,page.offset,page.first,page.last,page.next),(3,20,21,26,None))
    def test_directory_pages_preserve_filter_and_order(self):
        db=get_connection(self.path)
        try:
            db.executemany("INSERT INTO students (roll_number,name,class_name) VALUES (?,?,?)",
                [(f"P{i:02}",f"Page Learner {i:02}","B") for i in range(23)])
            db.commit()
        finally:
            db.close()
        self.authenticate(1)
        first=self.client.get("/students/?search=Page+Learner&class_name=B&page_size=10&sort=name_asc")
        second=self.client.get("/students/?search=Page+Learner&class_name=B&page_size=10&sort=name_asc&page=2")
        self.assertEqual(first.status_code,200)
        self.assertIn("Rows 1–10 of 23",first.get_data(as_text=True))
        body=second.get_data(as_text=True)
        self.assertIn("Rows 11–20 of 23",body)
        self.assertIn("Page Learner 10",body)
        self.assertNotIn("Page Learner 00",body)
        self.assertNotIn("Learner Two",body)
