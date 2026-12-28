from route_fixtures import SeededRouteCase
from database import get_connection
class UserDirectoryTests(SeededRouteCase):
    def test_role_paging_and_literal_search(self):
        db=get_connection(self.path)
        try:
            db.executemany("INSERT INTO users (full_name,email,username,password_hash,role) VALUES (?,?,?,?,?)",
                [(f"Staff {i:02}",f"staff{i}@example.test",f"staff_{i:02}","unused","Admin") for i in range(21)])
            db.commit()
        finally:
            db.close()
        self.authenticate(1)
        page=self.client.get("/users/?role=Admin&search=staff_&page_size=10&page=2")
        self.assertEqual(page.status_code,200)
        body=page.get_data(as_text=True)
        self.assertIn("Rows 11–20 of 21",body)
        self.assertIn("staff_10",body)
        self.assertNotIn("staff_00",body)
        self.assertNotIn("Learner One",body)
        self.authenticate(2)
        self.assertEqual(self.client.get("/users/").status_code,403)
