# Student Performance Analytics System

A web-based academic management and performance analytics platform built with **Python Flask**, **SQLite**, **Bootstrap 5**, **JavaScript**, **Chart.js**, and **OpenPyXL**.

## Features

- **Landing page & health check**: Public overview at `/` (authenticated users redirect to their role dashboard) and live SQLite health check at `/health`.
- **Authentication & security**: Werkzeug password hashing, session authentication (`HttpOnly`, `SameSite=Lax`), CSRF protection on state-changing requests, safe post-login redirects, and strict role-based access control (RBAC).
- **Three independent dashboards**:
  - **Admin** (`/admin/dashboard`): full management of students, teachers & assignments, subjects, marks, attendance, users, analytics, and reports.
  - **Teacher** (`/teacher/dashboard`): strictly scoped to assigned classes, subjects, and students.
  - **Student** (`/student/dashboard`): strictly personal profile, marks, attendance, performance analysis, progress trends, and reports.
- **Reports & exports**: Role-scoped CSV and Excel (`.xlsx`) downloads for students, subjects, classes, attendance, and marks.

## Setup & Launch (Windows PowerShell)

```powershell
cd C:\Projects\Student-Performance-Analytics-System

# Initialize or safely migrate the SQLite database
.\.venv\Scripts\python.exe -m flask --app app init-db

# Inspect all registered Flask routes
.\.venv\Scripts\python.exe -m flask --app app routes

# Provision the first Admin account securely (no default Admin is seeded)
.\.venv\Scripts\python.exe -m flask --app app create-admin

# Run the local development server
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000/` in your browser.

### Environment Variables (Production)

- `SECRET_KEY`: Strong random secret key for Flask sessions.
- `SESSION_COOKIE_SECURE`: Set to `true` when serving over HTTPS.

## Automated Tests

Tests use an isolated temporary SQLite database and never modify `instance/student_analytics.db`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Roles & Access Summary

| Role | Dashboard | Permissions |
|---|---|---|
| **Admin** | `/admin/dashboard` | Full CRUD across students, teachers, assignments, subjects, marks, attendance, users (including creating Admin accounts), analytics, and all exports. |
| **Teacher** | `/teacher/dashboard` | View assigned students/classes/subjects; enter/edit marks and attendance within assigned scope; view scoped analytics and exports. |
| **Student** | `/student/dashboard` | Read-only access to own profile, marks, attendance, performance, aggregate subject analysis, and personal CSV/Excel reports. |
