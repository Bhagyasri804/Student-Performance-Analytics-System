from analytics.grading import calculate_grade, PASS_THRESHOLD, grade_badge_class

def summarize_subject_marks(marks):
    groups = {}
    for mark in marks:
        group = groups.setdefault(mark["subject_id"], {
            "subject_id": mark["subject_id"],
            "subject_name": mark["subject_name"],
            "subject_code": mark["subject_code"],
            "entries": 0,
            "scores": [],
        })
        group["entries"] += 1
        if calculate_grade(mark.get("percentage")) != "N/A":
            group["scores"].append(mark["percentage"])
    rows = []
    for group in groups.values():
        scores = group.pop("scores")
        group["average_percentage"] = round(sum(scores) / len(scores), 2) if scores else None
        group["grade"] = calculate_grade(group["average_percentage"])
        group["grade_badge"] = grade_badge_class(group["grade"])
        group["passed"] = sum(pct >= PASS_THRESHOLD for pct in scores)
        group["below_pass"] = len(scores) - group["passed"]
        group["missing"] = group["entries"] - len(scores)
        group["pass_rate"] = round(group["passed"] * 100 / len(scores), 2) if scores else None
        rows.append(group)
    return sorted(rows, key=lambda row: (row["subject_name"].casefold(), row["subject_code"].casefold()))
