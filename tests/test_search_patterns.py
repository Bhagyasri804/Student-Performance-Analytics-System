import sqlite3
import unittest
from search_utils import contains_pattern
class SearchPatternTests(unittest.TestCase):
    def test_sql_wildcards_are_literal(self):
        db=sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE names (name TEXT)")
            db.executemany("INSERT INTO names VALUES (?)",[("A_1",),("AB1",),("A%1",),("A\\1",)])
            for value, expected in [("_",["A_1"]),("%",["A%1"]),("\\",["A\\1"]),("B",["AB1"])]:
                result=db.execute("SELECT name FROM names WHERE name LIKE ? ESCAPE '\\'",(contains_pattern(value),)).fetchall()
                self.assertEqual([r[0] for r in result],expected)
        finally:
            db.close()
