import tempfile
import unittest
from pathlib import Path
from database import init_db,get_connection
class DatabaseIndexTests(unittest.TestCase):
    def test_indexes_are_idempotent_and_ordered(self):
        with tempfile.TemporaryDirectory() as temp:
            db_path=Path(temp)/"db.sqlite"
            init_db(db_path)
            init_db(db_path)
            db=get_connection(db_path)
            try:
                self.assertEqual([r["name"] for r in db.execute("PRAGMA index_info(idx_students_name_roll)")],["name","roll_number"])
                self.assertEqual([r["name"] for r in db.execute("PRAGMA index_info(idx_marks_student_created)")],["student_id","created_at","id"])
            finally:
                db.close()
