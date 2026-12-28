import unittest
from flask import Flask
from routes.marks import get_form_data
class MarksValidationTests(unittest.TestCase):
    def parse(self, **overrides):
        form=dict(student_id="1",subject_id="2",exam_name=" Mid ",marks_obtained="0",max_marks="100")
        form.update(overrides)
        with Flask(__name__).test_request_context(method="POST",data=form):
            return get_form_data()
    def test_valid_zero_and_trimmed_name(self):
        self.assertEqual(self.parse(),(1,2,"Mid",0.0,100.0))
    def test_invalid_inputs(self):
        for overrides in [{"marks_obtained":"nan"},{"max_marks":"inf"},{"marks_obtained":"-1"},{"max_marks":"0"},{"marks_obtained":"101"},{"student_id":"0"},{"subject_id":str(2**63)},{"exam_name":"x"*151}]:
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                self.parse(**overrides)
