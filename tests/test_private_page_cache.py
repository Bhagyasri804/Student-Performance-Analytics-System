from route_fixtures import SeededRouteCase
class PrivateCacheTests(SeededRouteCase):
    def test_authenticated_pages_are_not_cached(self):
        self.authenticate(2)
        for path in ("/student/dashboard","/student/marks","/student/profile"):
            with self.subTest(path=path):
                response=self.client.get(path)
                self.assertEqual(response.status_code,200)
                self.assertIn("no-store",response.headers["Cache-Control"])
