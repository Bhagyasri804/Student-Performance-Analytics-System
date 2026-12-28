from route_fixtures import SeededRouteCase
class ExportCacheTests(SeededRouteCase):
    def test_each_download_is_private(self):
        self.authenticate(1)
        for fmt in ("csv","xlsx"):
            with self.subTest(format=fmt):
                response=self.client.get("/reports/export/marks/"+fmt)
                self.assertEqual(response.status_code,200)
                self.assertIn("no-store",response.headers["Cache-Control"])
                self.assertIn("attachment",response.headers["Content-Disposition"])
                response.close()
