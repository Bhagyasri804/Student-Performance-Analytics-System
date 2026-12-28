import tempfile
import unittest
from pathlib import Path
from app import create_app
from database import get_connection

class SeededRouteCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = str(Path(self.directory.name) / "test.db")
        self.app = create_app({"TESTING": True, "DATABASE": self.path})
        self.client = self.app.test_client()
        connection = get_connection(self.path)
        try:
            connection.executemany("INSERT INTO students (id,roll_number,name,class_name) VALUES (?,?,?,?)",
                [(1,"R1","Learner One","A"),(2,"R2","Learner Two","A")])
            connection.executemany("INSERT INTO subjects (id,subject_code,subject_name) VALUES (?,?,?)",
                [(1,"M_1","Math"),(2,"S1","Science Exclusive")])
            connection.executemany("INSERT INTO users (id,full_name,email,username,password_hash,role,student_id) VALUES (?,?,?,?,?,?,?)",
                [(1,"Admin","admin@example.test","admin","unused","Admin",None),
                 (2,"Learner One","one@example.test","one","unused","Student",1)])
            connection.executemany("INSERT INTO marks (student_id,subject_id,exam_name,marks_obtained,max_marks) VALUES (?,?,?,?,?)",
                [(1,1,"Mid",40,100),(2,1,"Mid",100,100),(2,2,"Final",90,100)])
            connection.executemany("INSERT INTO attendance (student_id,attendance_date,status) VALUES (?,?,?)",
                [(1,"2026-01-10","Present"),(1,"2026-02-10","Late"),(2,"2026-03-10","Absent")])
            connection.commit()
        finally:
            connection.close()

    def authenticate(self, user_id):
        with self.client.session_transaction() as session:
            session["user_id"] = user_id
            session["_csrf_token"] = "test-token"

    def scalar(self, query):
        connection = get_connection(self.path)
        try:
            return connection.execute(query).fetchone()[0]
        finally:
            connection.close()
