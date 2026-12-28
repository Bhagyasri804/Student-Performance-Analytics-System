from analytics.grading import PASS_THRESHOLD, GRADE_BANDS, calculate_grade

RESULT_OPTIONS = (
    ("pass", "Passed"), ("fail", "Below pass threshold"),
    ("missing", "Unavailable"),
) + tuple((grade, "Grade " + grade) for grade, _, _ in GRADE_BANDS)
ALLOWED_RESULTS = {value for value, _ in RESULT_OPTIONS}

def matches_result(percentage, selected):
    if not selected:
        return True
    grade = calculate_grade(percentage)
    if selected == "missing":
        return grade == "N/A"
    if selected in ("pass", "fail"):
        if grade == "N/A":
            return False
        return percentage >= PASS_THRESHOLD if selected == "pass" else percentage < PASS_THRESHOLD
    return grade == selected

def filter_marks(records, selected):
    return [record for record in records if matches_result(record.get("percentage"), selected)]
