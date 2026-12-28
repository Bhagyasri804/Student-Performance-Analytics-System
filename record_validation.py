import re

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

def clean_text(form, field, label, maximum, required=True):
    value = form.get(field, "").strip()
    if required and not value:
        raise ValueError(f"{label} is required.")
    if len(value) > maximum:
        raise ValueError(f"{label} must be at most {maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f"{label} contains invalid characters.")
    return value

def student_form_values(form):
    values = {
        "roll_number": clean_text(form, "roll_number", "Roll number", 50),
        "name": clean_text(form, "name", "Student name", 100),
        "email": clean_text(form, "email", "Email", 150, required=False),
        "class_name": clean_text(form, "class_name", "Class name", 50),
    }
    if values["email"] and not EMAIL_PATTERN.fullmatch(values["email"]):
        raise ValueError("Please enter a valid email address.")
    values["email"] = values["email"] or None
    return values

def submitted_values(form, fields):
    return {field: form.get(field, "").strip() for field in fields}

def subject_form_values(form):
    return {
        "subject_code": clean_text(form, "subject_code", "Subject code", 50),
        "subject_name": clean_text(form, "subject_name", "Subject name", 150),
    }
