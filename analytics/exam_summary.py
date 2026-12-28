from analytics.grading import calculate_grade, PASS_THRESHOLD

def summarize_exams(marks):
    """Summarize each recorded exam using valid percentages only."""
    groups = {}
    for mark in marks:
        name = mark["exam_name"]
        group = groups.setdefault(name, {"scores": [], "total": 0})
        group["total"] += 1
        percentage = mark.get("percentage")
        if calculate_grade(percentage) != "N/A":
            group["scores"].append(percentage)

    result = []
    for name, group in groups.items():
        scores = group["scores"]
        count = len(scores)
        average = round(sum(scores) / count, 2) if count else None
        passed = sum(score >= PASS_THRESHOLD for score in scores)
        result.append({
            "exam_name": name,
            "entry_count": group["total"],
            "subject_count": count,
            "average_percentage": average,
            "highest_percentage": max(scores) if scores else None,
            "lowest_percentage": min(scores) if scores else None,
            "passed_count": passed,
            "below_pass_count": count - passed,
            "missing_count": group["total"] - count,
            "pass_rate": round(passed * 100 / count, 2) if count else None,
        })
    return result
