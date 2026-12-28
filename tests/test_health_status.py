import tempfile
import unittest
from pathlib import Path
from app import create_app
class HealthTests(unittest.TestCase):
    def test_health_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            app=create_app({"TESTING":True,"DATABASE":str(Path(temp)/"db.sqlite")})
            response=app.test_client().get("/health")
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json["database_status"],"ok")
            self.assertEqual(response.json["status"],"Running")
