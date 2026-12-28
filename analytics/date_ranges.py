from datetime import date

def validate_date_range(start="", end=""):
    for value in (start, end):
        if value:
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValueError("Use dates in YYYY-MM-DD format.") from None
    if start and end and start > end:
        raise ValueError("Start date must be on or before the end date.")
    return start, end

def attendance_date_conditions(start="", end=""):
    start, end = validate_date_range(start, end)
    clauses, params = [], []
    if start:
        clauses.append("attendance.attendance_date >= ?")
        params.append(start)
    if end:
        clauses.append("attendance.attendance_date <= ?")
        params.append(end)
    return clauses, params
