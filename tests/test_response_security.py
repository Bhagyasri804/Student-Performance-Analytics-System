import tempfile
import unittest
from pathlib import Path
from app import create_app
class ResponseSecurityTests(unittest.TestCase):
    def test_headers_and_invalid_csrf(self):
        with tempfile.TemporaryDirectory() as temp:
            app=create_app({"TESTING":True,"DATABASE":str(Path(temp)/"db.sqlite")})
            client=app.test_client()
            login=client.get("/auth/login")
            self.assertIn("no-store",login.headers["Cache-Control"])
            self.assertEqual(login.headers["X-Frame-Options"],"DENY")
            self.assertEqual(login.headers["X-Content-Type-Options"],"nosniff")
            self.assertEqual(login.headers["Referrer-Policy"],"same-origin")
            with client.session_transaction() as session:
                session["_csrf_token"]="abc123"
            response=client.post("/auth/login",data={"csrf_token":"å"})
            self.assertEqual(response.status_code,400)
            self.assertIn("no-store",response.headers["Cache-Control"])
