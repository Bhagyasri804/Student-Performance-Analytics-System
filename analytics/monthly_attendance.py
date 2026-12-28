from datetime import date

def summarize_months(records):
    groups = {}
    for record in records:
        try:
            recorded_date = date.fromisoformat(record["attendance_date"])
        except (TypeError, ValueError):
            continue
        month = recorded_date.strftime("%Y-%m")
        status = record["status"]
        if status not in ("Present", "Absent", "Late"):
            continue
        summary = groups.setdefault(month, {"month": month, "total": 0, "Present": 0, "Absent": 0, "Late": 0})
        summary[status] += 1
        summary["total"] += 1
    for summary in groups.values():
        summary["percentage"] = round(summary["Present"] * 100 / summary["total"], 2)
    return [groups[month] for month in sorted(groups, reverse=True)]
