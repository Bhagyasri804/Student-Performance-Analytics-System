import io
import json
import os
import re
import sqlite3
import tempfile
import unittest

from openpyxl import load_workbook

from app import create_app
from database import get_connection, init_db


def _extract_csrf(html):
    match = re.search(
        r'name=["\']csrf_token["\']\s+value=["\']([^"\']+)["\']',
        html,
    )
    if not match:
        raise AssertionError("CSRF token input not found in HTML")
    return match.group(1)


class FullApplicationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_analytics.db")
        self.app = create_app({"DATABASE": self.db_path, "TESTING": True})
        self.client = self.app.test_client()
        self.runner = self.app.test_cli_runner()

    def tearDown(self):
        self.tmpdir.cleanup()

    def _csrf(self, path="/auth/login"):
        return _extract_csrf(self.client.get(path).get_data(as_text=True))

    def _session_csrf(self):
        with self.client.session_transaction() as sess:
            return sess["_csrf_token"]

    def _login(self, identifier, password):
        csrf = self._csrf("/auth/login")
        return self.client.post(
            "/auth/login",
            data={
                "csrf_token": csrf,
                "identifier": identifier,
                "password": password,
            },
        )

    def _logout(self):
        with self.client.session_transaction() as sess:
            csrf = sess.get("_csrf_token")
        if csrf:
            return self.client.post("/auth/logout", data={"csrf_token": csrf})
        return None

    def _create_first_admin(self):
        result = self.runner.invoke(
            args=[
                "create-admin",
                "--full-name", "System Admin",
                "--email", "admin@school.edu",
                "--username", "sysadmin",
            ],
            input="AdminPass!2026\nAdminPass!2026\n",
        )
        self.assertEqual(result.exit_code, 0, result.output)
        return result

    def test_landing_page_and_health_endpoint(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("text/html", home.content_type)
        body = home.get_data(as_text=True)
        self.assertIn("Student Performance Analytics System", body)
        self.assertIn("/auth/login", body)
        self.assertIn("/auth/register", body)

        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        payload = json.loads(health.get_data(as_text=True))
        self.assertEqual(payload["status"], "Running")
        self.assertEqual(payload["database"], "SQLite")
        self.assertEqual(payload["database_status"], "ok")

        missing = self.client.get("/does-not-exist")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("Page Not Found", missing.get_data(as_text=True))

    def test_create_admin_cli_validation_and_duplicate_checks(self):
        # Weak password rejected
        weak = self.runner.invoke(
            args=[
                "create-admin",
                "--full-name", "Bad Admin",
                "--email", "bad@school.edu",
                "--username", "badadmin",
            ],
            input="weak\nweak\n",
        )
        self.assertNotEqual(weak.exit_code, 0)

        # Valid Admin created
        ok = self._create_first_admin()
        self.assertIn("created successfully", ok.output)

        # Duplicate email/username rejected
        dup = self.runner.invoke(
            args=[
                "create-admin",
                "--full-name", "Dup Admin",
                "--email", "ADMIN@SCHOOL.EDU",
                "--username", "dupadmin",
            ],
            input="AdminPass!2026\nAdminPass!2026\n",
        )
        self.assertNotEqual(dup.exit_code, 0)
        self.assertIn("already exists", dup.output)

    def test_empty_database_dashboards_render_without_errors(self):
        self._create_first_admin()
        resp = self._login("sysadmin", "AdminPass!2026")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers["Location"], "/admin/dashboard")

        # Authenticated landing page redirects to dashboard
        self.assertEqual(
            self.client.get("/").headers["Location"], "/admin/dashboard"
        )

        dash = self.client.get("/admin/dashboard")
        self.assertEqual(dash.status_code, 200)
        text = dash.get_data(as_text=True)
        self.assertIn("No student records yet", text)
        self.assertIn("No graded subjects yet", text)
        self.assertIn("No attendance records available", text)
        self.assertIn("Insufficient historical data", text)
        self.assertNotIn("Coming Soon", text)

        for path in [
            "/students/", "/teachers/", "/subjects/", "/marks/",
            "/attendance/", "/analytics/", "/analytics/subjects",
            "/reports/", "/users/", "/auth/register",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_full_end_to_end_admin_teacher_student_workflow(self):
        # 1. Create first Admin via CLI & verify login (both username & email)
        self._create_first_admin()
        self.assertEqual(
            self._login("admin@school.edu", "WrongPass!1").status_code, 401
        )
        resp = self._login("admin@school.edu", "AdminPass!2026")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers["Location"], "/admin/dashboard")
        csrf = self._session_csrf()

        # CSRF rejection without token
        self.assertEqual(
            self.client.post(
                "/subjects/add",
                data={"subject_code": "X", "subject_name": "Y"},
            ).status_code,
            400,
        )

        # 2. Add subjects
        self.assertEqual(
            self.client.post("/subjects/add", data={
                "csrf_token": csrf, "subject_code": "MATH101", "subject_name": "Mathematics"
            }).status_code,
            302,
        )
        self.assertEqual(
            self.client.post("/subjects/add", data={
                "csrf_token": csrf, "subject_code": "SCI101", "subject_name": "Science"
            }).status_code,
            302,
        )

        # 3. Add students in two classes
        self.assertEqual(
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": "R001", "name": "Aarav Rao",
                "email": "aarav@school.edu", "class_name": "10A",
            }).status_code,
            302,
        )
        self.assertEqual(
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": "R002", "name": "Meera Nair",
                "email": "meera@school.edu", "class_name": "10B",
            }).status_code,
            302,
        )

        # 4. Create Teacher account & assign ONLY class 10A and MATH101 (id=1)
        self.assertEqual(
            self.client.post("/teachers/add", data={
                "csrf_token": csrf, "full_name": "Priya Teacher",
                "email": "priya@school.edu", "username": "priya_t",
                "employee_id": "EMP001", "department": "Mathematics",
                "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
            }).status_code,
            302,
        )
        # Missing email rejected when editing linked teacher
        bad_edit = self.client.post("/teachers/edit/1", data={
            "csrf_token": csrf, "full_name": "Priya Teacher",
            "email": "", "employee_id": "EMP001", "department": "Math",
        })
        self.assertEqual(bad_edit.status_code, 400)

        self.assertEqual(
            self.client.post("/teachers/1/assignments", data={
                "csrf_token": csrf, "action": "add_class", "class_name": "10A"
            }).status_code,
            302,
        )
        dup_cls = self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10a"
        }, follow_redirects=True)
        self.assertIn("already assigned", dup_cls.get_data(as_text=True).lower())
        self.assertEqual(
            self.client.post("/teachers/1/assignments", data={
                "csrf_token": csrf, "action": "save_subjects", "subject_ids": ["1"]
            }).status_code,
            302,
        )

        # 5. Enter marks across two dates for real trend chart & improvement delta
        conn = get_connection(self.db_path)
        conn.execute(
            "INSERT INTO marks (student_id, subject_id, exam_name, marks_obtained, max_marks, created_at) "
            "VALUES (1, 1, 'Midterm', 70, 100, '2026-12-10 09:00:00')"
        )
        conn.execute(
            "INSERT INTO marks (student_id, subject_id, exam_name, marks_obtained, max_marks, created_at) "
            "VALUES (1, 1, 'Final', 90, 100, '2026-12-20 09:00:00')"
        )
        conn.execute(
            "INSERT INTO marks (student_id, subject_id, exam_name, marks_obtained, max_marks, created_at) "
            "VALUES (1, 2, 'Midterm', 82, 100, '2026-12-10 09:00:00')"
        )
        conn.execute(
            "INSERT INTO marks (student_id, subject_id, exam_name, marks_obtained, max_marks, created_at) "
            "VALUES (2, 1, 'Midterm', 44, 100, '2026-12-10 09:00:00')"
        )
        conn.commit()
        conn.close()

        # Duplicate marks rejected cleanly
        dup_mark = self.client.post("/marks/add", data={
            "csrf_token": csrf, "student_id": "1", "subject_id": "1",
            "exam_name": "Midterm", "marks_obtained": "80", "max_marks": "100",
        })
        self.assertIn("already exist", dup_mark.get_data(as_text=True).lower())

        # 6. Bulk & single attendance + duplicate prevention
        bulk = self.client.post("/attendance/record", data={
            "csrf_token": csrf, "mode": "bulk", "class_name": "10A",
            "attendance_date": "2026-12-20", "status_1": "Present",
        }, follow_redirects=True)
        self.assertIn("Recorded attendance for 1 student", bulk.get_data(as_text=True))

        dup_att = self.client.post("/attendance/record", data={
            "csrf_token": csrf, "mode": "single", "student_id": "1",
            "attendance_date": "2026-12-20", "status": "Absent",
        })
        self.assertIn("already exists", dup_att.get_data(as_text=True).lower())

        # 7. Verify Admin Dashboard, analytics, users, CSV & Excel exports
        adash = self.client.get("/admin/dashboard").get_data(as_text=True)
        self.assertIn("Class-wise Performance Summary", adash)
        self.assertIn("performanceTrendChart", adash)
        self.assertIn("Meera Nair", adash)  # 44% -> attention table
        self.assertNotIn("scrypt:", adash)

        subj_page = self.client.get("/analytics/subjects").get_data(as_text=True)
        self.assertIn("Mathematics", subj_page)
        self.assertIn("Grade", subj_page)

        for rtype in ("students", "subjects", "classes", "attendance", "marks"):
            c_resp = self.client.get(f"/reports/export/{rtype}/csv")
            self.assertEqual(c_resp.status_code, 200)
            x_resp = self.client.get(f"/reports/export/{rtype}/xlsx")
            self.assertEqual(x_resp.status_code, 200)
            wb = load_workbook(io.BytesIO(x_resp.data))
            self.assertGreaterEqual(wb.active.max_row, 2)

        users_html = self.client.get("/users/").get_data(as_text=True)
        self.assertNotIn("scrypt:", users_html)
        self.assertIn("Total matching accounts: 2", users_html)

        self._logout()

        # 8. Public student registration (linked to student 1)
        reg_csrf = self._csrf("/auth/register")
        # Public Admin registration rejected with 403
        self.assertEqual(
            self.client.post("/auth/register", data={
                "csrf_token": reg_csrf, "full_name": "Evil Admin",
                "email": "evil@school.edu", "username": "evil_admin",
                "password": "StrongPassword!1", "confirm_password": "StrongPassword!1",
                "role": "Admin",
            }).status_code,
            403,
        )
        reg_ok = self.client.post("/auth/register", data={
            "csrf_token": reg_csrf, "full_name": "Aarav Rao",
            "email": "aarav.user@school.edu", "username": "aarav_u",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })
        self.assertEqual(reg_ok.status_code, 302)
        self.assertEqual(reg_ok.headers["Location"], "/auth/login")

        # 9. Teacher workflow & strict scoping
        t_login = self._login("priya_t", "TeacherPass!2026")
        self.assertEqual(t_login.status_code, 302)
        self.assertEqual(t_login.headers["Location"], "/teacher/dashboard")
        t_csrf = self._session_csrf()

        tdash = self.client.get("/teacher/dashboard").get_data(as_text=True)
        self.assertIn("Aarav Rao", tdash)
        self.assertNotIn("Meera Nair", tdash)

        self.assertEqual(self.client.get("/teacher/classes").status_code, 200)
        self.assertEqual(self.client.get("/students/1").status_code, 200)
        self.assertEqual(self.client.get("/students/2").status_code, 403)
        self.assertEqual(self.client.get("/subjects/1").status_code, 200)
        self.assertEqual(self.client.get("/subjects/2").status_code, 403)
        self.assertEqual(self.client.get("/admin/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/teachers/").status_code, 403)
        self.assertEqual(self.client.get("/users/").status_code, 403)

        # Authorized marks & attendance entry
        self.assertEqual(
            self.client.post("/marks/add", data={
                "csrf_token": t_csrf, "student_id": "1", "subject_id": "1",
                "exam_name": "Quiz", "marks_obtained": "18", "max_marks": "20",
            }).status_code,
            302,
        )
        self.assertEqual(
            self.client.post("/marks/add", data={
                "csrf_token": t_csrf, "student_id": "2", "subject_id": "1",
                "exam_name": "Quiz", "marks_obtained": "18", "max_marks": "20",
            }).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/attendance/record", data={
                "csrf_token": t_csrf, "mode": "single", "student_id": "1",
                "attendance_date": "2026-12-21", "status": "Late",
            }).status_code,
            302,
        )
        self.assertEqual(
            self.client.post("/attendance/record", data={
                "csrf_token": t_csrf, "mode": "single", "student_id": "2",
                "attendance_date": "2026-12-21", "status": "Present",
            }).status_code,
            403,
        )

        # Scoped export excludes unassigned student
        t_csv = self.client.get("/reports/export/students/csv").get_data(as_text=True)
        self.assertIn("Aarav Rao", t_csv)
        self.assertNotIn("Meera Nair", t_csv)
        self.assertEqual(
            self.client.get("/reports/export/marks/csv?class_name=10B").status_code, 403
        )
        self._logout()

        # 10. Student workflow & strict personal isolation
        s_login = self._login("aarav_u", "StudentPass!2026")
        self.assertEqual(s_login.status_code, 302)
        self.assertEqual(s_login.headers["Location"], "/student/dashboard")

        sdash = self.client.get("/student/dashboard").get_data(as_text=True)
        self.assertIn("Aarav Rao", sdash)
        self.assertNotIn("Meera Nair", sdash)
        self.assertIn("Progress Indicator", sdash)

        for path in [
            "/student/profile", "/student/marks", "/student/attendance",
            "/student/performance", "/student/reports",
        ]:
            self.assertEqual(self.client.get(path).status_code, 200, path)

        for forbidden in [
            "/admin/dashboard", "/teacher/dashboard", "/students/",
            "/students/1", "/students/2", "/subjects/", "/marks/",
            "/attendance/", "/teachers/", "/users/", "/analytics/",
            "/reports/export/subjects/csv", "/reports/export/classes/xlsx",
        ]:
            self.assertEqual(self.client.get(forbidden).status_code, 403, forbidden)

        # Personal CSV & Excel exports ignore spoofed student_id query param
        s_csv = self.client.get("/reports/export/marks/csv?student_id=2").get_data(as_text=True)
        self.assertIn("Aarav Rao", s_csv)
        self.assertNotIn("Meera Nair", s_csv)

        s_xlsx = self.client.get("/reports/export/attendance/xlsx")
        self.assertEqual(s_xlsx.status_code, 200)
        wb = load_workbook(io.BytesIO(s_xlsx.data))
        cells = [c.value for r in wb.active.iter_rows() for c in r]
        self.assertIn("Aarav Rao", cells)
        self.assertNotIn("Meera Nair", cells)

        # 11. Logout locks protected routes again & re-login works
        self._logout()
        self.assertEqual(self.client.get("/student/dashboard").status_code, 302)
        self.assertEqual(
            self._login("aarav_u", "StudentPass!2026").headers["Location"],
            "/student/dashboard",
        )

    def test_legacy_migration_preserves_data_and_upgrades_indexes(self):
        legacy_path = os.path.join(self.tmpdir.name, "legacy.db")
        conn = sqlite3.connect(legacy_path)
        conn.executescript("""
            CREATE TABLE students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                roll_number TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                class_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_code TEXT UNIQUE NOT NULL,
                subject_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                exam_name TEXT NOT NULL,
                marks_obtained REAL NOT NULL,
                max_marks REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                attendance_date DATE NOT NULL,
                status TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX idx_attendance_student_date
                ON attendance (student_id, attendance_date);
            INSERT INTO students (roll_number, name, email, class_name)
                VALUES ('L001', 'Legacy Student', 'legacy@school.edu', '9A');
        """)
        conn.commit()
        conn.close()

        init_db(legacy_path)
        check = get_connection(legacy_path)
        try:
            self.assertEqual(
                check.execute("SELECT COUNT(*) FROM students").fetchone()[0], 1
            )
            att_idxs = {
                r[1]: r[2]
                for r in check.execute("PRAGMA index_list(attendance)").fetchall()
            }
            self.assertEqual(att_idxs.get("idx_attendance_student_date"), 1)
        finally:
            check.close()


    def test_dashboard_refresh_button_and_live_updates(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")

        admin_html = self.client.get("/admin/dashboard").get_data(as_text=True)
        self.assertIn("data-dashboard-refresh", admin_html)
        self.assertIn("data-dashboard-last-updated", admin_html)
        self.assertIn("Last updated:", admin_html)
        self.assertIn('id="dashboardRefreshError"', admin_html)
        self.assertIn("dashboard_refresh.js", admin_html)

        conn = get_connection(self.db_path)
        conn.execute(
            "INSERT INTO students (roll_number, name, email, class_name) "
            "VALUES ('R100', 'Live Student', 'live@school.edu', '10A')"
        )
        conn.execute(
            "INSERT INTO subjects (subject_code, subject_name) "
            "VALUES ('PHY101', 'Physics')"
        )
        conn.commit()
        conn.close()

        refreshed_admin = self.client.get(
            "/admin/dashboard",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        self.assertEqual(refreshed_admin.status_code, 200)
        refreshed_html = refreshed_admin.get_data(as_text=True)
        self.assertIn("Live Student", refreshed_html)
        self.assertIn("Physics", refreshed_html)

        csrf = self._session_csrf()
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Refresh Teacher",
            "email": "rt@school.edu", "username": "refresh_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A"
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "save_subjects", "subject_ids": ["1"]
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Live Student",
            "email": "live.user@school.edu", "username": "live_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })
        self._logout()

        self._login("refresh_t", "TeacherPass!2026")
        t_html = self.client.get("/teacher/dashboard").get_data(as_text=True)
        self.assertIn("data-dashboard-refresh", t_html)
        self.assertIn("data-dashboard-last-updated", t_html)
        self.assertIn("Last updated:", t_html)
        self.assertIn('id="dashboardRefreshError"', t_html)
        self.assertIn("dashboard_refresh.js", t_html)

        conn = get_connection(self.db_path)
        conn.execute(
            "INSERT INTO marks (student_id, subject_id, exam_name, marks_obtained, max_marks) "
            "VALUES (1, 1, 'Unit Test', 88, 100)"
        )
        conn.commit()
        conn.close()

        t_refreshed = self.client.get("/teacher/dashboard").get_data(as_text=True)
        self.assertIn("88.00%", t_refreshed)
        self._logout()

        self._login("live_s", "StudentPass!2026")
        s_html = self.client.get("/student/dashboard").get_data(as_text=True)
        self.assertIn("data-dashboard-refresh", s_html)
        self.assertIn("data-dashboard-last-updated", s_html)
        self.assertIn("Last updated:", s_html)
        self.assertIn('id="dashboardRefreshError"', s_html)
        self.assertIn("dashboard_refresh.js", s_html)
        self.assertIn("88.00%", s_html)

        conn = get_connection(self.db_path)
        conn.execute(
            "INSERT INTO attendance (student_id, attendance_date, status) "
            "VALUES (1, '2026-12-24', 'Present')"
        )
        conn.commit()
        conn.close()

        s_refreshed = self.client.get("/student/dashboard").get_data(as_text=True)
        self.assertIn("100.00%", s_refreshed)
        self.assertIn("1/1 present", s_refreshed)


    def test_clickable_kpi_card_links_and_rbac(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        admin_html = self.client.get("/admin/dashboard").get_data(as_text=True)
        for href in ("/students/", "/subjects/", "/teachers/", "/marks/", "/attendance/"):
            self.assertIn(f'<a href="{href}"', admin_html)
            self.assertEqual(self.client.get(href).status_code, 200, href)

        # Provision Teacher & Student accounts
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "K001", "name": "KPI Student",
            "email": "kpi@school.edu", "class_name": "10A",
        })
        self.client.post("/subjects/add", data={
            "csrf_token": csrf, "subject_code": "KPI101", "subject_name": "Analytics",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "KPI Teacher",
            "email": "kt@school.edu", "username": "kpi_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "save_subjects", "subject_ids": ["1"],
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "KPI Student",
            "email": "kpi.u@school.edu", "username": "kpi_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })
        self._logout()

        # Teacher KPI links all resolve to 200; Admin-only /teachers/ remains 403
        self._login("kpi_t", "TeacherPass!2026")
        teacher_html = self.client.get("/teacher/dashboard").get_data(as_text=True)
        for href in ("/students/", "/teacher/classes", "/subjects/", "/marks/", "/attendance/", "/analytics/"):
            self.assertIn(f'<a href="{href}"', teacher_html)
            self.assertEqual(self.client.get(href).status_code, 200, href)
        self.assertEqual(self.client.get("/teachers/").status_code, 403)
        self._logout()

        # Student KPI links all resolve to 200; Admin/Teacher pages remain 403
        self._login("kpi_s", "StudentPass!2026")
        student_html = self.client.get("/student/dashboard").get_data(as_text=True)
        for href in ("/student/performance", "/student/marks", "/student/reports", "/student/attendance"):
            self.assertIn(f'<a href="{href}"', student_html)
            self.assertEqual(self.client.get(href).status_code, 200, href)
        for forbidden in ("/students/", "/teachers/", "/marks/", "/attendance/"):
            self.assertEqual(self.client.get(forbidden).status_code, 403, forbidden)


    def test_admin_quick_student_search_and_rbac(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        # Admin dashboard includes quick search widget & script
        admin_html = self.client.get("/admin/dashboard").get_data(as_text=True)
        self.assertIn("quickStudentSearch", admin_html)
        self.assertIn("quickStudentResults", admin_html)
        self.assertIn("quick_student_search.js", admin_html)

        # Seed students & Teacher/Student accounts
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "CS-101", "name": "Aarav Sharma",
            "email": "aarav.secret@school.edu", "class_name": "10A",
        })
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "EC-205", "name": "Meera Nair",
            "email": "meera.secret@school.edu", "class_name": "10B",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Search Teacher",
            "email": "st@school.edu", "username": "search_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Aarav Sharma",
            "email": "aarav.u@school.edu", "username": "search_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        # Empty query returns empty results cleanly
        empty_resp = self.client.get("/students/quick-search?q=   ")
        self.assertEqual(empty_resp.status_code, 200)
        self.assertEqual(empty_resp.get_json(), {"query": "", "results": []})

        # Full name, partial name, case-insensitive
        for q in ("Aarav Sharma", "aarav", "SHARM"):
            resp = self.client.get(f"/students/quick-search?q={q}")
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(len(data["results"]), 1)
            item = data["results"][0]
            self.assertEqual(item["name"], "Aarav Sharma")
            self.assertEqual(item["roll_number"], "CS-101")
            self.assertEqual(item["url"], "/students/1")
            # No sensitive fields exposed
            self.assertNotIn("email", item)
            self.assertEqual(self.client.get(item["url"]).status_code, 200)

        # Full & partial roll number, case-insensitive
        for q in ("EC-205", "ec-2", "205"):
            data = self.client.get(f"/students/quick-search?q={q}").get_json()
            self.assertEqual(len(data["results"]), 1)
            self.assertEqual(data["results"][0]["name"], "Meera Nair")
            self.assertEqual(data["results"][0]["url"], "/students/2")

        # No-result state + LIKE wildcard escaped properly
        for q in ("nonexistent-student", "%", "_"):
            data = self.client.get(f"/students/quick-search?q={q}").get_json()
            self.assertEqual(data["results"], [], f"Unexpected matches for {q!r}")

        # Non-admin roles strictly blocked (403)
        self._logout()
        self.assertEqual(self.client.get("/students/quick-search?q=aarav").status_code, 302)

        self._login("search_t", "TeacherPass!2026")
        self.assertEqual(self.client.get("/students/quick-search?q=aarav").status_code, 403)
        self._logout()

        self._login("search_s", "StudentPass!2026")
        self.assertEqual(self.client.get("/students/quick-search?q=aarav").status_code, 403)


    def test_back_to_top_button_single_instance_across_pages(self):
        # Public pages
        for path in ("/", "/auth/login", "/auth/register"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertEqual(html.count('id="backToTopBtn"'), 1, path)
            self.assertIn('type="button"', html)
            self.assertIn('aria-label="Back to top"', html)
            self.assertIn("back_to_top.css", html)
            self.assertIn("back_to_top.js", html)

        # Provision Admin, Teacher, Student
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "BT01", "name": "Scroll Student",
            "email": "bt@school.edu", "class_name": "10A",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Scroll Teacher",
            "email": "btt@school.edu", "username": "bt_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Scroll Student",
            "email": "bt.u@school.edu", "username": "bt_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        for path in ("/admin/dashboard", "/students/", "/analytics/"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertEqual(html.count('id="backToTopBtn"'), 1, path)
        self._logout()

        self._login("bt_t", "TeacherPass!2026")
        t_html = self.client.get("/teacher/dashboard").get_data(as_text=True)
        self.assertEqual(t_html.count('id="backToTopBtn"'), 1)
        self._logout()

        self._login("bt_s", "StudentPass!2026")
        s_html = self.client.get("/student/dashboard").get_data(as_text=True)
        self.assertEqual(s_html.count('id="backToTopBtn"'), 1)


    def test_student_name_sorting_and_filters(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        # Mixed capitalization to verify case-insensitive sorting
        for roll, name, cls in [
            ("S1", "zoya Khan", "10A"),
            ("S2", "Aarav Rao", "10A"),
            ("S3", "meera Nair", "10B"),
            ("S4", "Kiran Das", "10A"),
        ]:
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": roll, "name": name,
                "email": f"{roll.lower()}@school.edu", "class_name": cls,
            })

        def order_positions(html, names):
            return [html.index(n) for n in names]

        # Default order unchanged (case-insensitive ascending)
        default_html = self.client.get("/students/").get_data(as_text=True)
        pos = order_positions(default_html, ["Aarav Rao", "Kiran Das", "meera Nair", "zoya Khan"])
        self.assertEqual(pos, sorted(pos))
        self.assertIn('<option value="" selected>Default Order</option>', default_html)

        # Name A-Z
        asc_html = self.client.get("/students/?sort=name_asc").get_data(as_text=True)
        pos = order_positions(asc_html, ["Aarav Rao", "Kiran Das", "meera Nair", "zoya Khan"])
        self.assertEqual(pos, sorted(pos))
        self.assertIn('<option value="name_asc" selected>Name: A–Z</option>', asc_html)

        # Name Z-A (case-insensitive)
        desc_html = self.client.get("/students/?sort=name_desc").get_data(as_text=True)
        pos = order_positions(desc_html, ["zoya Khan", "meera Nair", "Kiran Das", "Aarav Rao"])
        self.assertEqual(pos, sorted(pos))
        self.assertIn('<option value="name_desc" selected>Name: Z–A</option>', desc_html)

        # Preserves search & class filter with Z-A sorting
        filtered_html = self.client.get(
            "/students/?search=a&class_name=10A&sort=name_desc"
        ).get_data(as_text=True)
        self.assertNotIn("meera Nair", filtered_html)
        pos = order_positions(filtered_html, ["zoya Khan", "Kiran Das", "Aarav Rao"])
        self.assertEqual(pos, sorted(pos))
        self.assertIn('value="a"', filtered_html)
        self.assertIn('value="10A" selected', filtered_html)
        self.assertIn('<option value="name_desc" selected>', filtered_html)

        # Invalid/SQLi sort parameter safely ignored (falls back to default order)
        bad_html = self.client.get(
            "/students/?sort=name;DROP%20TABLE%20students"
        ).get_data(as_text=True)
        pos = order_positions(bad_html, ["Aarav Rao", "Kiran Das", "meera Nair", "zoya Khan"])
        self.assertEqual(pos, sorted(pos))
        self.assertIn('<option value="" selected>Default Order</option>', bad_html)


    def test_student_record_count_and_teacher_scoping(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        # Empty DB state
        empty_html = self.client.get("/students/").get_data(as_text=True)
        self.assertIn("Total Records:", empty_html)
        self.assertIn("No student records available yet.", empty_html)
        self.assertIn('Showing <strong class="text-dark">0</strong> of', empty_html)

        # Add 3 students across 2 classes + 1 Teacher assigned ONLY to 10A
        for roll, name, cls in [
            ("C1", "Aarav Rao", "10A"),
            ("C2", "Kiran Das", "10A"),
            ("C3", "Meera Nair", "10B"),
        ]:
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": roll, "name": name,
                "email": f"{roll.lower()}@school.edu", "class_name": cls,
            })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Count Teacher",
            "email": "ct@school.edu", "username": "count_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })

        # Admin unfiltered count: 3 of 3
        all_html = self.client.get("/students/").get_data(as_text=True)
        self.assertIn('Showing <strong class="text-dark">3</strong> of', all_html)
        self.assertIn('Total Records: <strong class="text-dark">3</strong>', all_html)
        self.assertIn('Matching: <strong class="text-dark">3</strong>', all_html)

        # Sorting A-Z / Z-A does not change counts
        for s in ("name_asc", "name_desc"):
            s_html = self.client.get(f"/students/?sort={s}").get_data(as_text=True)
            self.assertIn('Total Records: <strong class="text-dark">3</strong>', s_html)
            self.assertIn('Matching: <strong class="text-dark">3</strong>', s_html)

        # Class filter + search + sort: 2 of 3 (both 10A students contain 'a')
        filtered = self.client.get(
            "/students/?search=a&class_name=10A&sort=name_desc"
        ).get_data(as_text=True)
        self.assertIn('Total Records: <strong class="text-dark">3</strong>', filtered)
        self.assertIn('Matching: <strong class="text-dark">2</strong>', filtered)
        self.assertIn("Filtered", filtered)

        # Zero-result state keeps total=3, matching=0
        zero = self.client.get("/students/?search=zzznomatch").get_data(as_text=True)
        self.assertIn('Total Records: <strong class="text-dark">3</strong>', zero)
        self.assertIn('Matching: <strong class="text-dark">0</strong>', zero)
        self.assertIn("No students match your current search or filter criteria.", zero)
        self._logout()

        # Teacher only sees assigned class count (2 total, never 3!)
        self._login("count_t", "TeacherPass!2026")
        t_html = self.client.get("/students/").get_data(as_text=True)
        self.assertIn('Total Records: <strong class="text-dark">2</strong>', t_html)
        self.assertIn('Matching: <strong class="text-dark">2</strong>', t_html)

        t_zero = self.client.get("/students/?class_name=10B").get_data(as_text=True)
        self.assertIn('Total Records: <strong class="text-dark">2</strong>', t_zero)
        self.assertIn('Matching: <strong class="text-dark">0</strong>', t_zero)

    def test_copy_student_details_buttons_and_privacy(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "CP-01", "name": "Aarav Rao",
            "email": "aarav.private@school.edu", "class_name": "10A",
        })
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "CP-02", "name": "Meera Nair",
            "email": "meera.private@school.edu", "class_name": "10B",
        })

        html = self.client.get("/students/?sort=name_asc").get_data(as_text=True)
        self.assertIn("copy_student_details.js", html)
        self.assertIn('id="copyDetailsFeedback"', html)
        self.assertEqual(html.count("data-copy-student"), 2)

        # Verify each row carries its own name, roll, class and NO email attribute
        self.assertIn('data-student-name="Aarav Rao"', html)
        self.assertIn('data-student-roll="CP-01"', html)
        self.assertIn('data-student-class="10A"', html)
        self.assertIn('data-student-name="Meera Nair"', html)
        self.assertIn('data-student-roll="CP-02"', html)
        self.assertIn('data-student-class="10B"', html)
        self.assertIn('aria-label="Copy details for Aarav Rao (CP-01)"', html)
        self.assertIn('aria-label="Copy details for Meera Nair (CP-02)"', html)
        self.assertNotIn("data-student-email", html)

        # Existing features intact: profile link, record count, sorting
        self.assertIn('/students/1', html)
        self.assertIn('/students/2', html)
        self.assertIn('Total Records: <strong class="text-dark">2</strong>', html)
        self.assertIn('<option value="name_asc" selected>Name: A–Z</option>', html)


    def test_clear_student_filters_visibility_and_reset(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        for roll, name, cls in [
            ("F1", "Zoya Khan", "10A"),
            ("F2", "Aarav Rao", "10A"),
            ("F3", "Meera Nair", "10B"),
        ]:
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": roll, "name": name,
                "email": f"{roll.lower()}@school.edu", "class_name": cls,
            })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Filter Teacher",
            "email": "ft@school.edu", "username": "filter_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })

        # Hidden when no search, class filter, or non-default sort is active
        base_html = self.client.get("/students/").get_data(as_text=True)
        self.assertNotIn("data-clear-student-filters", base_html)

        # Hidden on invalid/ignored sort parameter
        bad_sort_html = self.client.get("/students/?sort=invalid").get_data(as_text=True)
        self.assertNotIn("data-clear-student-filters", bad_sort_html)

        # Visible when search only, class filter only, sort only, or all combined
        for qs in (
            "search=Aarav",
            "class_name=10A",
            "sort=name_asc",
            "sort=name_desc",
            "search=a&class_name=10A&sort=name_desc",
        ):
            html = self.client.get(f"/students/?{qs}").get_data(as_text=True)
            self.assertIn("data-clear-student-filters", html, qs)
            self.assertIn('href="/students/"', html, qs)
            self.assertIn(">Clear Filters</a>", html, qs)

        # Following /students/ resets default order, full count, and keeps copy/profile links
        reset_html = self.client.get("/students/").get_data(as_text=True)
        self.assertIn('<option value="" selected>Default Order</option>', reset_html)
        self.assertIn('Total Records: <strong class="text-dark">3</strong>', reset_html)
        self.assertIn('Matching: <strong class="text-dark">3</strong>', reset_html)
        self.assertIn("data-copy-student", reset_html)
        self.assertIn("/students/1", reset_html)
        self._logout()

        # Teacher restrictions preserved after clearing filters
        self._login("filter_t", "TeacherPass!2026")
        t_filtered = self.client.get("/students/?search=Aarav").get_data(as_text=True)
        self.assertIn("data-clear-student-filters", t_filtered)
        t_reset = self.client.get("/students/").get_data(as_text=True)
        self.assertNotIn("data-clear-student-filters", t_reset)
        self.assertIn('Total Records: <strong class="text-dark">2</strong>', t_reset)
        self.assertNotIn("Meera Nair", t_reset)


    def test_student_profile_print_controls_and_rbac(self):
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "PR-01", "name": "Print Student One",
            "email": "p1@school.edu", "class_name": "10A",
        })
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "PR-02", "name": "Print Student Two",
            "email": "p2@school.edu", "class_name": "10B",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Print Teacher",
            "email": "pt@school.edu", "username": "print_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Print Student One",
            "email": "p1.u@school.edu", "username": "print_s1",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        # Admin sees Print Profile button and print stylesheet on /students/1
        admin_detail = self.client.get("/students/1").get_data(as_text=True)
        self.assertIn("student_profile_print.css", admin_detail)
        self.assertIn("data-print-profile", admin_detail)
        self.assertIn('onclick="window.print()"', admin_detail)
        self.assertIn('aria-label="Print student profile"', admin_detail)
        self.assertIn("Print Student One", admin_detail)
        self.assertIn("PR-01", admin_detail)
        self.assertIn("no-print", admin_detail)
        self._logout()

        # Teacher authorized for 10A sees Print button; blocked from 10B
        self._login("print_t", "TeacherPass!2026")
        t_detail = self.client.get("/students/1").get_data(as_text=True)
        self.assertIn("data-print-profile", t_detail)
        self.assertIn("student_profile_print.css", t_detail)
        self.assertEqual(self.client.get("/students/2").status_code, 403)
        self._logout()

        # Student sees Print Profile on own /student/profile; blocked from /students/<id>
        self._login("print_s1", "StudentPass!2026")
        s_profile = self.client.get("/student/profile").get_data(as_text=True)
        self.assertIn("student_profile_print.css", s_profile)
        self.assertIn("data-print-profile", s_profile)
        self.assertIn('onclick="window.print()"', s_profile)
        self.assertIn("Print Student One", s_profile)
        self.assertIn("PR-01", s_profile)
        self.assertEqual(self.client.get("/students/1").status_code, 403)
        self.assertEqual(self.client.get("/students/2").status_code, 403)


    def test_marks_percentage_calculation_and_display(self):
        from analytics.grading import calculate_percentage, format_percentage

        # Unit checks for formula and all edge cases
        self.assertEqual(calculate_percentage(85, 100), 85.0)
        self.assertEqual(format_percentage(calculate_percentage(85, 100)), "85.00%")
        self.assertEqual(calculate_percentage(18, 25), 72.0)
        self.assertEqual(format_percentage(calculate_percentage(18, 25)), "72.00%")
        self.assertEqual(format_percentage(calculate_percentage(1, 3)), "33.33%")
        self.assertEqual(calculate_percentage(0, 100), 0.0)
        self.assertEqual(format_percentage(calculate_percentage(0, 100)), "0.00%")
        self.assertIsNone(calculate_percentage(None, 100))
        self.assertEqual(format_percentage(calculate_percentage(None, 100)), "—")
        self.assertIsNone(calculate_percentage(50, 0))
        self.assertEqual(format_percentage(calculate_percentage(50, 0)), "—")
        self.assertIsNone(calculate_percentage(50, None))
        self.assertEqual(format_percentage(calculate_percentage(50, None)), "—")
        self.assertIsNone(calculate_percentage(50, -10))
        self.assertEqual(format_percentage(calculate_percentage(50, -10)), "—")

        # Integration checks across Admin, Teacher, and Student views
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "MP-01", "name": "Pct Student",
            "email": "mp@school.edu", "class_name": "10A",
        })
        self.client.post("/subjects/add", data={
            "csrf_token": csrf, "subject_code": "MTH101", "subject_name": "Math",
        })
        self.client.post("/subjects/add", data={
            "csrf_token": csrf, "subject_code": "ENG101", "subject_name": "English",
        })
        self.client.post("/marks/add", data={
            "csrf_token": csrf, "student_id": "1", "subject_id": "1",
            "exam_name": "Midterm", "marks_obtained": "0", "max_marks": "100",
        })
        self.client.post("/marks/add", data={
            "csrf_token": csrf, "student_id": "1", "subject_id": "2",
            "exam_name": "Midterm", "marks_obtained": "18", "max_marks": "25",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Pct Teacher",
            "email": "mpt@school.edu", "username": "pct_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "save_subjects", "subject_ids": ["1"],
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Pct Student",
            "email": "mp.u@school.edu", "username": "pct_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        # Admin sees 2-decimal percentages for both subjects (0.00% and 72.00%)
        admin_marks = self.client.get("/marks/").get_data(as_text=True)
        self.assertIn("0.00%", admin_marks)
        self.assertIn("72.00%", admin_marks)
        admin_detail = self.client.get("/students/1").get_data(as_text=True)
        self.assertIn("0.00%", admin_detail)
        self.assertIn("72.00%", admin_detail)
        admin_subj = self.client.get("/subjects/2").get_data(as_text=True)
        self.assertIn("72.00%", admin_subj)
        self._logout()

        # Teacher sees ONLY assigned subject (Math 0.00%, NOT English 72.00%)
        self._login("pct_t", "TeacherPass!2026")
        t_marks = self.client.get("/marks/").get_data(as_text=True)
        self.assertIn("0.00%", t_marks)
        self.assertNotIn("72.00%", t_marks)
        self._logout()

        # Student sees own marks & subject-wise percentages (0.00% and 72.00%)
        self._login("pct_s", "StudentPass!2026")
        s_marks = self.client.get("/student/marks").get_data(as_text=True)
        self.assertIn("0.00%", s_marks)
        self.assertIn("72.00%", s_marks)
        s_perf = self.client.get("/student/performance").get_data(as_text=True)
        self.assertIn("0.00%", s_perf)
        self.assertIn("72.00%", s_perf)


    def test_grade_legend_boundaries_and_pages(self):
        from analytics.grading import calculate_grade, get_grade_legend

        # Exact boundary checks match existing grading thresholds
        expected_boundaries = [
            (100, "A+"), (90, "A+"),
            (89.99, "A"), (80, "A"),
            (79.99, "B+"), (70, "B+"),
            (69.99, "B"), (60, "B"),
            (59.99, "C"), (50, "C"),
            (49.99, "D"), (40, "D"),
            (39.99, "F"), (0, "F"),
            (None, "N/A"),
        ]
        for score, expected in expected_boundaries:
            self.assertEqual(calculate_grade(score), expected, f"Score {score}")

        legend = get_grade_legend()
        self.assertEqual(
            [(item["grade"], item["range"]) for item in legend],
            [
                ("A+", "90% – 100%"),
                ("A", "80% – 89.99%"),
                ("B+", "70% – 79.99%"),
                ("B", "60% – 69.99%"),
                ("C", "50% – 59.99%"),
                ("D", "40% – 49.99%"),
                ("F", "Below 40%"),
                ("N/A", "No marks"),
            ],
        )

        # Verify legend renders on Admin, Teacher, and Student academic pages
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()
        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "GL-01", "name": "Legend Student",
            "email": "gl@school.edu", "class_name": "10A",
        })
        self.client.post("/subjects/add", data={
            "csrf_token": csrf, "subject_code": "GL101", "subject_name": "History",
        })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "Legend Teacher",
            "email": "glt@school.edu", "username": "gl_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Legend Student",
            "email": "gl.u@school.edu", "username": "gl_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        for path in ("/admin/dashboard", "/marks/", "/students/1", "/subjects/1", "/analytics/subjects"):
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("data-grade-legend", html, path)
            self.assertIn("90% – 100%", html, path)
            self.assertIn("Below 40%", html, path)
            self.assertIn("No marks", html, path)
        self._logout()

        self._login("gl_t", "TeacherPass!2026")
        self.assertIn("data-grade-legend", self.client.get("/teacher/dashboard").get_data(as_text=True))
        self._logout()

        self._login("gl_s", "StudentPass!2026")
        for path in ("/student/dashboard", "/student/marks", "/student/performance"):
            self.assertIn("data-grade-legend", self.client.get(path).get_data(as_text=True), path)


    def test_highest_marks_highlight_ties_empty_missing_and_scoping(self):
        from analytics.grading import mark_highest_marks

        # Empty list
        self.assertEqual(mark_highest_marks([]), [])

        # Unique highest mark
        unique = [
            {"subject_id": 1, "marks_obtained": 70},
            {"subject_id": 1, "marks_obtained": 92},
            {"subject_id": 1, "marks_obtained": 81},
        ]
        mark_highest_marks(unique, group_key="subject_id")
        self.assertEqual(
            [r["is_highest_marks"] for r in unique],
            [False, True, False],
        )

        # Tied highest marks + separate subject group
        tied = [
            {"subject_id": 1, "marks_obtained": 88},
            {"subject_id": 1, "marks_obtained": 88},
            {"subject_id": 1, "marks_obtained": 65},
            {"subject_id": 2, "marks_obtained": 74},
            {"subject_id": 2, "marks_obtained": 50},
        ]
        mark_highest_marks(tied, group_key="subject_id")
        self.assertEqual(
            [r["is_highest_marks"] for r in tied],
            [True, True, False, True, False],
        )

        # Missing marks never highlighted (even when all missing)
        missing = [
            {"subject_id": 1, "marks_obtained": None},
            {"subject_id": 1, "marks_obtained": None},
        ]
        mark_highest_marks(missing, group_key="subject_id")
        self.assertEqual([r["is_highest_marks"] for r in missing], [False, False])

        # Mix of missing and valid zero -> valid zero highlighted as max
        mixed = [
            {"subject_id": 1, "marks_obtained": None},
            {"subject_id": 1, "marks_obtained": 0},
        ]
        mark_highest_marks(mixed, group_key="subject_id")
        self.assertEqual([r["is_highest_marks"] for r in mixed], [False, True])

        # Integration checks across Admin, Teacher, and Student views
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        for roll, name, cls in [("H1", "Aarav", "10A"), ("H2", "Meera", "10A"), ("H3", "Kiran", "10B")]:
            self.client.post("/students/add", data={
                "csrf_token": csrf, "roll_number": roll, "name": name,
                "email": f"{roll.lower()}@school.edu", "class_name": cls,
            })
        self.client.post("/subjects/add", data={
            "csrf_token": csrf, "subject_code": "HM101", "subject_name": "Math",
        })
        # Tie between Aarav & Meera (90/100) in 10A; Kiran has 95/100 in 10B
        for sid, score in [(1, "90"), (2, "90"), (3, "95")]:
            self.client.post("/marks/add", data={
                "csrf_token": csrf, "student_id": sid, "subject_id": "1",
                "exam_name": "Midterm", "marks_obtained": score, "max_marks": "100",
            })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "HM Teacher",
            "email": "hmt@school.edu", "username": "hm_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "add_class", "class_name": "10A",
        })
        self.client.post("/teachers/1/assignments", data={
            "csrf_token": csrf, "action": "save_subjects", "subject_ids": ["1"],
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Aarav",
            "email": "hm.s@school.edu", "username": "hm_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        # Admin sees single highest mark (Kiran 95)
        admin_marks = self.client.get("/marks/").get_data(as_text=True)
        self.assertEqual(admin_marks.count("data-highest-marks-badge"), 1)
        admin_subj = self.client.get("/subjects/1").get_data(as_text=True)
        self.assertEqual(admin_subj.count("data-highest-marks-badge"), 1)
        self._logout()

        # Teacher scoped to 10A sees tied highest marks (Aarav 90 & Meera 90)
        self._login("hm_t", "TeacherPass!2026")
        t_marks = self.client.get("/marks/").get_data(as_text=True)
        self.assertEqual(t_marks.count("data-highest-marks-badge"), 2)
        self.assertNotIn("Kiran", t_marks)
        self._logout()

        # Student sees only own marks & highlight
        self._login("hm_s", "StudentPass!2026")
        s_marks = self.client.get("/student/marks").get_data(as_text=True)
        self.assertEqual(s_marks.count("data-highest-marks-badge"), 1)
        s_perf = self.client.get("/student/performance").get_data(as_text=True)
        self.assertEqual(s_perf.count("data-highest-marks-badge"), 1)
        self.assertNotIn("Kiran", s_marks)


    def test_subject_performance_sorting_and_scoping(self):
        from analytics.grading import sort_subject_performance

        sample = [
            {"subject_name": "zoology", "subject_code": "Z1", "average_percentage": 82.0, "grade": "A"},
            {"subject_name": "Algebra", "subject_code": "A1", "average_percentage": 82.0, "grade": "A"},
            {"subject_name": "Chemistry", "subject_code": "C1", "average_percentage": None, "grade": "N/A"},
            {"subject_name": "Biology", "subject_code": "B1", "average_percentage": 91.0, "grade": "A+"},
            {"subject_name": "Physics", "subject_code": "P1", "average_percentage": 45.0, "grade": "D"},
        ]

        # Default & invalid sort fall back to avg desc (nulls last), name tie-break A-Z
        for key in ("", "invalid_sort"):
            self.assertEqual(
                [s["subject_name"] for s in sort_subject_performance(sample, key)],
                ["Biology", "Algebra", "zoology", "Physics", "Chemistry"],
            )

        self.assertEqual(
            [s["subject_name"] for s in sort_subject_performance(sample, "name_asc")],
            ["Algebra", "Biology", "Chemistry", "Physics", "zoology"],
        )
        self.assertEqual(
            [s["subject_name"] for s in sort_subject_performance(sample, "name_desc")],
            ["zoology", "Physics", "Chemistry", "Biology", "Algebra"],
        )
        self.assertEqual(
            [s["subject_name"] for s in sort_subject_performance(sample, "avg_desc")],
            ["Biology", "Algebra", "zoology", "Physics", "Chemistry"],
        )
        self.assertEqual(
            [s["subject_name"] for s in sort_subject_performance(sample, "avg_asc")],
            ["Physics", "Algebra", "zoology", "Biology", "Chemistry"],
        )
        self.assertEqual(
            [s["subject_name"] for s in sort_subject_performance(sample, "grade_desc")],
            ["Biology", "Algebra", "zoology", "Physics", "Chemistry"],
        )

        # Integration test on /student/performance with role scoping preserved
        self._create_first_admin()
        self._login("sysadmin", "AdminPass!2026")
        csrf = self._session_csrf()

        self.client.post("/students/add", data={
            "csrf_token": csrf, "roll_number": "SP-1", "name": "Sort Student",
            "email": "sp@school.edu", "class_name": "10A",
        })
        for code, name, score in [("Z101", "Zoology", "92"), ("A101", "Algebra", "60"), ("M101", "Music", "60")]:
            self.client.post("/subjects/add", data={
                "csrf_token": csrf, "subject_code": code, "subject_name": name,
            })
        for sid, score in [(1, "92"), (2, "60"), (3, "60")]:
            self.client.post("/marks/add", data={
                "csrf_token": csrf, "student_id": "1", "subject_id": str(sid),
                "exam_name": "Midterm", "marks_obtained": score, "max_marks": "100",
            })
        self.client.post("/teachers/add", data={
            "csrf_token": csrf, "full_name": "SP Teacher",
            "email": "spt@school.edu", "username": "sp_t",
            "password": "TeacherPass!2026", "confirm_password": "TeacherPass!2026",
        })
        self.client.post("/auth/register", data={
            "csrf_token": csrf, "full_name": "Sort Student",
            "email": "sp.u@school.edu", "username": "sp_s",
            "password": "StudentPass!2026", "confirm_password": "StudentPass!2026",
            "role": "Student", "student_id": "1",
        })

        # Admin & Teacher cannot access Student-only /student/performance
        self.assertEqual(self.client.get("/student/performance").status_code, 403)
        self._logout()

        self._login("sp_t", "TeacherPass!2026")
        self.assertEqual(self.client.get("/student/performance").status_code, 403)
        self._logout()

        # Student sees all 5 sort options, selected option persists, Highest Marks & Grade Legend remain
        self._login("sp_s", "StudentPass!2026")

        def positions(html, names):
            return [html.index(n) for n in names]

        az = self.client.get("/student/performance?sort=name_asc").get_data(as_text=True)
        self.assertIn('<option value="name_asc" selected>Subject Name: A–Z</option>', az)
        pos = positions(az, ["Algebra (A101)", "Music (M101)", "Zoology (Z101)"])
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(az.count("data-highest-marks-badge"), 1)
        self.assertIn("data-grade-legend", az)

        za = self.client.get("/student/performance?sort=name_desc").get_data(as_text=True)
        self.assertIn('<option value="name_desc" selected>Subject Name: Z–A</option>', za)
        pos = positions(za, ["Zoology (Z101)", "Music (M101)", "Algebra (A101)"])
        self.assertEqual(pos, sorted(pos))

        low = self.client.get("/student/performance?sort=avg_asc").get_data(as_text=True)
        self.assertIn('<option value="avg_asc" selected>Average %: Lowest First</option>', low)
        pos = positions(low, ["Algebra (A101)", "Music (M101)", "Zoology (Z101)"])
        self.assertEqual(pos, sorted(pos))

        high = self.client.get("/student/performance?sort=avg_desc").get_data(as_text=True)
        pos = positions(high, ["Zoology (Z101)", "Algebra (A101)", "Music (M101)"])
        self.assertEqual(pos, sorted(pos))

        grade = self.client.get("/student/performance?sort=grade_desc").get_data(as_text=True)
        self.assertIn('<option value="grade_desc" selected>Grade: Highest to Lowest</option>', grade)
        pos = positions(grade, ["Zoology (Z101)", "Algebra (A101)", "Music (M101)"])
        self.assertEqual(pos, sorted(pos))

        invalid = self.client.get("/student/performance?sort=bad_value").get_data(as_text=True)
        self.assertIn('<option value="" selected>Default Order</option>', invalid)
        pos = positions(invalid, ["Zoology (Z101)", "Algebra (A101)", "Music (M101)"])
        self.assertEqual(pos, sorted(pos))


if __name__ == "__main__":
    unittest.main()
