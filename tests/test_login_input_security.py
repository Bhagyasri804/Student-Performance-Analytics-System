import unittest
from auth_utils import is_safe_redirect_url
from route_fixtures import SeededRouteCase
class RedirectTests(unittest.TestCase):
    def test_safe_local_paths(self):
        for path in ("/students/","/students/?search=A%20B","/"):
            self.assertTrue(is_safe_redirect_url(path))
    def test_unsafe_paths(self):
        for path in ("//evil.test","/%2fevil.test","/%5cevil.test","/\\evil.test","/\tevil.test","/%0aevil.test","https://evil.test","//[","/"+"a"*2048):
            self.assertFalse(is_safe_redirect_url(path))
class LoginInputTests(SeededRouteCase):
    def test_overlength_credentials_rejected(self):
        self.client.get("/auth/login")
        with self.client.session_transaction() as session:
            token=session["_csrf_token"]
        for identifier,password in [("x"*151,"secret"),("admin","x"*129)]:
            response=self.client.post("/auth/login",data={"csrf_token":token,"identifier":identifier,"password":password})
            self.assertEqual(response.status_code,400)
