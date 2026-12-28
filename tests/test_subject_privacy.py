import tempfile
import unittest
from pathlib import Path
from analytics.subject_analysis import get_subject_analysis
from database import init_db,get_connection
class SubjectPrivacyTests(unittest.TestCase):
    def test_student_scope_excludes_other_marks_and_subjects(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"db.sqlite"
            init_db(path)
            db=get_connection(path)
            try:
                db.executemany("INSERT INTO students (id,roll_number,name,class_name) VALUES (?,?,?,?)",[(1,"R1","One","A"),(2,"R2","Two","A")])
                db.executemany("INSERT INTO subjects (id,subject_code,subject_name) VALUES (?,?,?)",[(1,"M","Math"),(2,"S","Science")])
                db.executemany("INSERT INTO marks (student_id,subject_id,exam_name,marks_obtained,max_marks) VALUES (?,?,?,?,?)",[(1,1,"Mid",40,100),(2,1,"Mid",100,100),(2,2,"Mid",90,100)])
                db.commit()
            finally:
                db.close()
            own=get_subject_analysis(path,1)
            self.assertEqual([(r["subject_id"],r["average_percentage"],r["student_count"]) for r in own],[(1,40.0,1)])
            self.assertEqual(len(get_subject_analysis(path)),2)
            self.assertEqual(get_subject_analysis(path,999),[])
