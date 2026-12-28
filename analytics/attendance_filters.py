from datetime import date
VALID_ATTENDANCE_STATUSES = ("Present", "Absent", "Late")

def filter_attendance(records, month="", status=""):
    """Filter an already authorized attendance history by calendar month and status."""
    if month:
        try:
            if date.fromisoformat(month + "-01").isoformat()[:7] != month:
                raise ValueError
        except ValueError:
            raise ValueError("Select a valid month.") from None
    if status and status not in VALID_ATTENDANCE_STATUSES:
        raise ValueError("Select a valid attendance status.")
    return [record for record in records
            if (not month or record["attendance_date"][:7] == month)
            and (not status or record["status"] == status)]
