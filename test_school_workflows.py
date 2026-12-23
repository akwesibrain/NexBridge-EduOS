import contextlib
import datetime
import json
import pathlib
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from sqlite3 import OperationalError
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import school_routes
import serve
from school_admin import FIRST_RECORD_DAY, SchoolStore
from school_pages import MODULES
from school_platform import SchoolPlatform


class QuietHandler(serve.Local):
    def log_message(self, *args):
        pass


class LocalWorkflows(unittest.TestCase):
    def setUp(self):
        resources = contextlib.ExitStack()
        self.addCleanup(resources.close)
        temp = resources.enter_context(tempfile.TemporaryDirectory())
        self.store = SchoolPlatform(pathlib.Path(temp) / "demo.sqlite3")
        resources.enter_context(patch.object(serve, "school_store", self.store))
        resources.enter_context(patch.object(serve, "google_client", None))
        resources.enter_context(patch.object(serve, "demo_sessions", {}))
        resources.enter_context(patch.object(school_routes, "portal_sessions", {}))
        for name in ("school_routes.available", "school_pages.available"):
            resources.enter_context(patch(name, return_value={"paystack": False, "email": False, "sms": False}))
        self.server = resources.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler))
        self.host = "127.0.0.1:" + str(self.server.server_port)
        self.origin = "http://" + self.host
        resources.enter_context(patch.object(serve, "LOCAL_ORIGINS", {self.origin}))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        resources.callback(self.server.shutdown)
        self.day = datetime.date.today().isoformat()

    def request(self, path, *, cookie="", form=None, data=None, status=200):
        headers = {"Origin": self.origin}
        if cookie:
            headers["Cookie"] = cookie
        body, method = None, "GET"
        if form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body, method = urlencode(form), "POST"
        if data is not None:
            headers["Content-Type"] = "application/json"
            body, method = json.dumps(data), "POST"
        with contextlib.closing(HTTPConnection(self.host, timeout=10)) as connection:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            response_body = response.read().decode()
            self.assertEqual(response.status, status, f"{method} {path}: {response_body[:500]}")
            return response, response_body

    def admin(self):
        response, _ = self.request("/demo/sign-in", form={"identifier": serve.DEMO_EMAIL, "password": serve.DEMO_PASSWORD}, status=303)
        self.assertEqual(response.getheader("Location"), "/workspace")
        return response.getheader("Set-Cookie").split(";")[0]

    def portal(self, email):
        response, _ = self.request("/portal-login", form={"email": email, "password": serve.DEMO_PASSWORD}, status=303)
        self.assertEqual(response.getheader("Location"), "/portal")
        return response.getheader("Set-Cookie").split(";")[0]

    def save(self, module, cookie, **values):
        return self.request("/school-admin/" + module, form=values, cookie=cookie, status=303)

    def test_dashboard_and_module_pages(self):
        self.request("/")
        self.request("/api/v1/auth/me", status=401)
        self.request("/login")
        self.request("/workspace", status=303)
        self.request("/api/admin/dashboard", status=401)
        admin = self.admin()
        _, dashboard = self.request("/workspace", cookie=admin)
        self.assertNotIn("All tools directory", dashboard)
        sidebar = dashboard.split('<nav id="school-nav"', 1)[1].split("</nav>", 1)[0]
        self.assertIn("<details><summary>", sidebar)
        for path in ('#learners', '/school-admin/admissions', '#attendance', '/workspace#fees',
                     '/school-admin/settings', '/school-admin/audit'):
            self.assertIn(f'href="{path}"', sidebar)
        self.assertNotIn("/school-admin/website", dashboard)
        self.assertIn('aria-label="Finance views"', dashboard)
        self.assertIn('href="/school-admin/billing">Class billing', dashboard)
        response, _ = self.request("/school-admin", cookie=admin, status=303)
        self.assertEqual(response.getheader("Location"), "/workspace")
        _, billing = self.request("/school-admin/billing", cookie=admin)
        self.assertIn('href="/workspace#fees">Fees &amp; receipts', billing)
        self.assertIn('aria-current="page">Class billing', billing)
        self.assertIn('Raise a class bill', billing)
        self.assertNotIn("/school-admin/website", billing)
        for module in MODULES:
            with self.subTest(module=module):
                _, page = self.request("/school-admin/" + module, cookie=admin)
                self.assertIn('id="school-nav"', page)
                self.assertIn('class="eduos-v18 school-feature ibas-admin"', page)
                self.assertNotIn('target="_blank"', page)
        for route in ("/portal-login", "/offline-tools.html"):
            _, page = self.request(route, cookie=admin)
            self.assertIn('id="school-nav"', page)
            _, public_page = self.request(route)
            self.assertNotIn('id="school-nav"', public_page)
        self.request("/demo/end", cookie=admin, form={}, status=303)
        self.request("/api/admin/dashboard", cookie=admin, status=401)

    def test_attendance_trend_includes_supported_selected_dates(self):
        admin = self.admin()
        today = datetime.date.today()
        saturday = today - datetime.timedelta(days=(today.weekday() - 5) % 7)
        day = saturday.isoformat()
        self.request("/api/admin/attendance", cookie=admin, data={"student_id": 33, "day": day, "status": "present"})
        _, payload = self.request("/api/admin/dashboard?day=" + day, cookie=admin)
        snapshot = json.loads(payload)
        self.assertEqual(snapshot["trend"][-1]["day"], day)
        self.assertGreaterEqual(snapshot["trend"][-1]["count"], 1)
        _, payload = self.request("/api/admin/dashboard?day=" + FIRST_RECORD_DAY.isoformat(), cookie=admin)
        self.assertEqual([entry["day"] for entry in json.loads(payload)["trend"]], [FIRST_RECORD_DAY.isoformat()])

    def test_school_admin_rejects_malformed_fee_and_undated_writes(self):
        admin = self.admin()
        for invalid in (False, [], {}):
            with self.subTest(fee=invalid):
                self.request("/api/admin/students", cookie=admin, status=400, data={
                    "name": "Malformed Fee", "guardian": "QA Guardian", "class_name": "Basic 5 Blue", "term_fee": invalid,
                })
        self.assertFalse(self.store.rows("SELECT id FROM students WHERE name='Malformed Fee'"))
        self.request("/api/admin/attendance", cookie=admin, status=400, data={"student_id": 33, "status": "present"})
        payment = {"student_id": 33, "method": "Cash", "amount": "0.01", "reference": str(uuid4())}
        self.request("/api/admin/payments", cookie=admin, status=400, data=payment)
        _, error = self.request("/api/admin/payments", cookie=admin, status=400, data={
            **payment, "day": self.day, "student_id": 999999999,
        })
        self.assertIn("learner could not be found", error)

    def test_empty_roster_stays_empty_across_restarts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "base.sqlite3"
            first = SchoolStore(path)
            self.assertTrue(first.snapshot()["students"])
            with contextlib.closing(first.connection()) as db, db:
                db.execute("DELETE FROM attendance")
                db.execute("DELETE FROM payments")
                db.execute("DELETE FROM students")
            self.assertEqual(SchoolStore(path).snapshot()["students"], [])

    def test_school_calendar_staff_register_and_finance_summary(self):
        self.request("/school-admin/events", status=303)
        admin = self.admin()
        family = self.portal("family@nexbridge.example")
        common = {"action": "create", "day": self.day, "category": "Family", "begins": "09:30"}
        response, _ = self.save("events", admin, **common, title="Family reading day", publish="yes")
        self.save("events", admin, **common, title="Internal planning")
        _, calendar = self.request(response.getheader("Location"), cookie=admin)
        self.assertIn("Family reading day", calendar)
        self.assertIn("Internal planning", calendar)
        self.request("/api/admin/calendar", status=401)
        _, data = self.request("/api/admin/calendar?month=" + self.day[:7], cookie=admin)
        self.assertIn("Family reading day", data)
        _, portal = self.request("/portal", cookie=family)
        self.assertIn("Family reading day", portal)
        self.assertNotIn("Internal planning", portal)
        identifier = self.store.rows("SELECT id FROM school_events WHERE published=1")[0]["id"]
        self.save("events", admin, action="cancel", id=identifier)
        _, portal = self.request("/portal", cookie=family)
        self.assertNotIn("Family reading day", portal)

        settings = self.store.workspace_settings()
        self.save("events", admin, action="term", school_year=self.day[:4], term=settings["overview_term"],
                  opens=f"{self.day[:4]}-01-10", closes=f"{self.day[:4]}-04-04")
        staff_id = self.store.rows("SELECT id FROM staff ORDER BY id LIMIT 1")[0]["id"]
        self.save("staff-register", admin, action="mark", day=self.day, staff_id=staff_id, status="late")
        payroll = {"action": "payroll", "staff_id": staff_id, "paid_on": self.day, "amount": "100.00",
                   "reference": "QA-PAYROLL-01"}
        self.save("finance-summary", admin, **payroll)
        self.request("/school-admin/finance-summary", cookie=admin, form=payroll, status=400)
        _, finance = self.request("/school-admin/finance-summary", cookie=admin)
        self.assertIn("QA-PAYROLL-01", finance)
        _, body = self.request("/api/admin/dashboard?day=" + self.day, cookie=admin)
        operations = json.loads(body)["operations"]
        self.assertEqual(operations["staff"]["present"], 1)
        self.assertEqual(operations["finance"][-1]["payroll"], 10000)
        self.assertEqual(operations["term"]["opens"], f"{self.day[:4]}-01-10")
        self.assertIn("attendance", operations)

    def test_promotion_requires_current_class_and_a_higher_level(self):
        admin = self.admin()
        learner = self.store.rows("SELECT id FROM students WHERE class_name='Basic 4 Blue' LIMIT 1")[0]["id"]
        form = {"action": "promote", "student_id": learner, "current_class": "Basic 4 Blue", "class_name": "Basic 5 Gold"}
        self.save("promotion", admin, **form)
        self.request("/school-admin/promotion", form=form, cookie=admin, status=400)
        self.assertEqual(self.store.rows("SELECT class_name FROM students WHERE id=?", (learner,))[0]["class_name"], "Basic 5 Gold")

    def test_ibas_secondary_routes_and_atomic_csv_import(self):
        admin = self.admin()
        for route in ("students/upload", "staff/roles", "staff/audit", "teachers/new",
                      "teacher-attendance/records", "verify-receipt?number=SR-P0001"):
            with self.subTest(route=route):
                self.request("/school-admin/" + route, status=303)
                self.request("/school-admin/" + route, cookie=admin)
        header = "name,class_name,guardian,term_fee\n"
        good = header + '"Learner, QA",Basic 5 Blue,QA Guardian,10.25\n'
        invalid = good + "Another QA,Missing class,QA Guardian,20\n"
        _, error_page = self.request("/school-admin/students/upload", cookie=admin,
                                     form={"action": "import", "roster": invalid}, status=400)
        self.assertIn("Another QA,Missing class,QA Guardian,20", error_page)
        self.assertFalse(self.store.rows("SELECT id FROM students WHERE name=?", ("Learner, QA",)))
        response, _ = self.save("students/upload", admin, action="import", roster=good)
        self.assertIn("added=1", response.getheader("Location"))
        response, _ = self.save("students/upload", admin, action="import", roster=good)
        self.assertIn("skipped=1", response.getheader("Location"))
        self.assertEqual(self.store.rows("SELECT term_fee FROM students WHERE name=?", ("Learner, QA",))[0]["term_fee"], 1025)

    def test_routes_keep_report_and_admissions_context(self):
        admin = self.admin()
        self.request("/school-admin/unlisted/teachers", cookie=admin, status=404)
        self.request("/school-admin/unlisted/staff", cookie=admin, form={"action": "staff"}, status=404)
        fields = {"action": "report", "student_id": 33, "term": "Term 2",
                  "teacher_note": "Draft to keep", "head_note": "", "publish": "no"}
        _, rejected = self.request("/school-admin/reports?layout=modern", cookie=admin, form=fields, status=400)
        self.assertIn("Draft to keep", rejected)
        self.assertIn("report-modern", rejected)
        response, _ = self.save("reports?layout=modern", admin, **dict(fields, head_note="QA head comment"))
        self.assertIn("layout=modern", response.getheader("Location"))
        response, _ = self.save("admissions?view=pending", admin, action="create", name="QA applicant",
                                guardian="QA guardian", class_name="Basic 5 Blue", email="qa@example.test")
        self.assertIn("view=pending", response.getheader("Location"))
        _, calendar = self.request("/school-admin/events?day=2099-03-12", cookie=admin)
        self.assertIn("March 2099", calendar)

    def test_teacher_creation_cannot_overwrite_staff_or_mask_database_errors(self):
        admin = self.admin()
        email = self.store.rows("SELECT email FROM staff WHERE role='Accounts'")[0]["email"]
        _, page = self.request("/school-admin/teachers/new", cookie=admin, status=400, form={
            "action": "teacher", "email": email, "name": "New teacher", "class_name": "Basic 5 Blue", "subject": "Science",
        })
        self.assertIn("already uses this email", page)
        self.assertEqual(self.store.staff_member(email)["role"], "Accounts")
        with patch.object(self.store, "save_staff", side_effect=OperationalError("database busy")):
            self.request("/school-admin/teachers/new", cookie=admin, status=503, form={
                "action": "teacher", "email": "new@example.test", "name": "New teacher",
                "class_name": "Basic 5 Blue", "subject": "Science",
            })
        with patch.object(self.store, "rows", side_effect=OperationalError("database busy")):
            self.request("/school-admin/teachers", cookie=admin, status=503)

    def test_portal_handles_an_unavailable_learner_record(self):
        family = self.portal("family@nexbridge.example")
        original_rows = self.store.rows

        def no_linked_learner(query, params=()):
            if query == "SELECT 1 FROM students WHERE id=?" and params == (33,):
                return []
            return original_rows(query, params)

        with patch.object(self.store, "rows", side_effect=no_linked_learner):
            response, _ = self.request("/portal", cookie=family, status=303)
            self.assertEqual(response.getheader("Location"), "/portal-login")
            response, _ = self.request("/portal-login", status=303,
                                       form={"email": "family@nexbridge.example", "password": serve.DEMO_PASSWORD})
            self.assertEqual(response.getheader("Location"), "/portal-login?error=credentials")

    def test_admissions_attendance_billing_and_receipt(self):
        admin = self.admin()
        self.save("admissions", admin, action="create", name="QA Learner", guardian="QA Guardian", class_name="Basic 5 Blue", email="qa@example.test")
        identifier = self.store.rows("SELECT id FROM applications WHERE name=?", ("QA Learner",))[0]["id"]
        self.save("admissions", admin, action="review", id=identifier)
        self.save("admissions", admin, action="enrol", id=identifier, term_fee=200)
        learner = self.store.rows("SELECT student_id FROM applications WHERE id=?", (identifier,))[0]["student_id"]
        self.save("id-cards", admin, action="scan", code=f"SR-{learner:04}", day=self.day)
        self.assertEqual(self.store.rows("SELECT status FROM attendance WHERE student_id=?", (learner,)), [{"status": "present"}])
        self.save("billing", admin, action="bill", class_name="Basic 5 Blue", label="QA Class Fee", amount=50)
        payment = {"student_id": learner, "day": self.day, "method": "Cash", "amount": "25.75", "reference": str(uuid4())}
        _, first = self.request("/api/admin/payments", cookie=admin, data=payment)
        _, second = self.request("/api/admin/payments", cookie=admin, data=payment)
        self.assertEqual(first, second)
        receipt = json.loads(first)["id"]
        _, body = self.request(f"/school-admin/receipt?id={receipt}", cookie=admin)
        self.assertIn("QA Learner", body)
        self.assertIn("25.75", body)
        self.assertIn('data-receipt-printer', body)
        self.assertIn('data-receipt-replay', body)
        self.assertIn(f'data-receipt-copy="SR-P{receipt:04d}"', body)
        self.assertIn('Payment recorded', body)
        self.assertIn('/assets/school-receipt.css', body)
        self.assertIn('/assets/school-receipt.js', body)
        self.request(f"/school-admin/receipt?id={receipt}", status=303)
        self.request("/school-admin/receipt?id=99999999", cookie=admin, status=404)
        self.assertEqual(len(self.store.rows("SELECT id FROM payments WHERE id=?", (receipt,))), 1)

    def test_settings_and_audit_log(self):
        self.request("/school-admin/settings", status=303)
        self.request("/school-admin/audit", status=303)
        family = self.portal("family@nexbridge.example")
        self.request("/school-admin/audit", cookie=family, status=303)
        admin = self.admin()
        _, history = self.request("/school-admin/audit", cookie=admin)
        self.assertIn("No activity matches", history)
        change = dict(action="settings", display_name="QA Academy", overview_term="Term 1")
        self.save("settings", admin, **change)
        self.save("settings", admin, **change)
        _, dashboard = self.request("/api/admin/dashboard", cookie=admin)
        self.assertEqual(json.loads(dashboard)["settings"], {"display_name":"QA Academy", "overview_term":"Term 1"})
        self.request("/school-admin/settings", cookie=admin, form=dict(change, overview_term="Invalid"), status=400)
        self.request("/api/admin/attendance", cookie=admin,
                     data={"day":self.day,"student_id":32,"status":"late"})
        owing = next(s["id"] for s in self.store.snapshot(None)["students"] if s["term_fee"] - s["paid"] >= 1000)
        receipt = {"student_id":owing,"day":self.day,"method":"Cash","amount":"10.00","reference":str(uuid4())}
        self.request("/api/admin/payments", cookie=admin, data=receipt)
        self.request("/api/admin/payments", cookie=admin, data=receipt)
        _, audit = self.request("/school-admin/audit", cookie=admin)
        self.assertIn("Register entry", audit)
        self.assertEqual(audit.count("Workspace settings updated"), 1)
        self.assertEqual(audit.count("Payment created"), 1)
        self.assertNotIn("QA Academy", audit)
        _, filtered = self.request("/school-admin/audit?category=Finance", cookie=admin)
        self.assertIn("Payment created", filtered)
        self.assertNotIn("Workspace settings updated", filtered)
        self.request("/school-admin/audit", cookie=admin, form={"action":"delete"}, status=400)
        self.assertEqual(len(self.store.audit_page("", 1)[0]), 3)

    def test_scores_reports_and_family_scope(self):
        admin, family = self.admin(), self.portal("family@nexbridge.example")
        self.save("reports", admin, action="score", student_id=33, term="Term 2", subject="Mathematics", class_score=49, exam_score=47)
        _, before = self.request("/portal", cookie=family)
        self.assertNotIn("QA head comment", before)
        self.save("reports", admin, action="report", student_id=33, term="Term 2", teacher_note="QA teacher comment", head_note="QA head comment", publish="yes")
        for layout in ("classic", "compact", "modern"):
            _, report = self.request(f"/school-admin/reports?student=33&layout={layout}", cookie=admin)
            self.assertIn("report-" + layout, report)
        _, portal = self.request("/portal", cookie=family)
        self.assertIn("QA head comment", portal)
        self.assertNotIn("Eyram Sika Nartey", portal)
        _, learner = self.request("/portal", cookie=self.portal("learner@nexbridge.example"))
        self.assertNotIn("QA head comment", learner)

    def test_staff_timetable_and_offline_role(self):
        admin, teacher = self.admin(), self.portal("teacher@nexbridge.example")
        self.save("staff", admin, action="staff", name="QA Teacher", email="teacher2@example.test", role="Teacher", class_name="Basic 4 Blue", subject="Science")
        self.assertEqual(self.store.staff_member("teacher2@example.test")["class_name"], "Basic 4 Blue")
        self.save("timetable", admin, action="schedule", class_name="Basic 5 Blue", weekday="Friday", begins="11:00", ends="11:45", subject="Science")
        login = self.portal("patrick@example.test")
        self.request("/portal", cookie=login)
        _, prep = self.request("/api/school/offline", cookie=teacher)
        self.assertEqual({row["class_name"] for row in json.loads(prep)["learners"]}, {"Basic 5 Blue"})
        _, prep = self.request("/api/school/offline?from=portal", cookie=f"{admin}; {teacher}")
        self.assertEqual({row["class_name"] for row in json.loads(prep)["learners"]}, {"Basic 5 Blue"})
        self.request("/api/school/offline?from=portal", cookie=admin, status=401)
        _, offline_page = self.request("/offline-tools.html?standalone=1", cookie=admin)
        self.assertNotIn("school-nav", offline_page)
        self.request("/api/school/offline", cookie=self.portal("family@nexbridge.example"), status=401)
        self.request("/api/school/offline", cookie=teacher, data={"kind":"attendance","student_id":33,"day":self.day,"status":"late"})
        self.assertEqual(self.store.rows("SELECT status FROM attendance WHERE student_id=33 AND day=?", (self.day,)), [{"status":"late"}])
        draft = {"kind":"lesson","draft_key":str(uuid4()),"class_name":"Basic 5 Blue","subject":"Science","week":2,"topic":"QA offline","body":"Classroom exercise."}
        self.request("/api/school/offline", cookie=teacher, data=draft)
        self.request("/api/school/offline", cookie=teacher, data=draft)
        self.assertEqual(len(self.store.rows("SELECT id FROM lessons WHERE topic='QA offline'")), 1)

    def test_lessons_notices_and_website(self):
        admin = self.admin()
        self.save("lessons", admin, action="lesson", class_name="Basic 5 Blue", subject="Science", week=2, topic="QA lesson", body="Classroom exercise.", submit="yes")
        row = self.store.rows("SELECT id,status FROM lessons WHERE topic='QA lesson'")[0]
        self.assertEqual(row["status"], "Submitted")
        self.save("lessons", admin, action="approve", id=row["id"])
        self.assertEqual(self.store.rows("SELECT status FROM lessons WHERE id=?", (row["id"],)), [{"status":"Approved"}])
        self.save("messages", admin, action="notice", title="QA family notice", body="For everyone.", class_name="")
        _, portal = self.request("/portal", cookie=self.portal("family@nexbridge.example"))
        self.assertIn("QA family notice", portal)
        self.request("/school-admin/jarvis", cookie=admin, status=404)
        website = dict(action="site", headline="QA school site", intro="QA welcome", announcement="QA event", email="school@example.test", phone="0200000000")
        self.save("website", admin, **website, publish="no")
        self.request("/school", status=404)
        self.save("website", admin, **website, publish="yes")
        _, site = self.request("/school")
        self.assertIn("QA school site", site)

    def test_school_office_queue_and_learner_profile(self):
        admin, family = self.admin(), self.portal("family@nexbridge.example")

        def counts():
            _, body = self.request("/api/admin/dashboard", cookie=admin)
            return json.loads(body)["office_queue"]

        before = counts()
        self.request("/school-admin/learner?id=33", cookie=family, status=303)
        self.request("/school-admin/reconciliation", cookie=family, status=303)
        self.request("/school-admin/result-review", cookie=family, status=303)
        self.request("/school-admin/learner?id=999999", cookie=admin, status=404)
        self.request("/school-admin/learner?id=invalid", cookie=admin, status=404)
        self.save("admissions", admin, action="create", name="Queue Learner", guardian="Queue Guardian", class_name="Basic 5 Blue", email="queue@example.test")
        self.assertEqual(counts()["admissions"],before["admissions"]+1)
        _, intake = self.request("/school-admin/admissions?view=pending",cookie=admin)
        self.assertIn("Queue Learner",intake)
        self.save("reports", admin, action="score", student_id=33, term="Term 1", subject="Mathematics", class_score=42, exam_score=44)
        self.assertEqual(counts()["results"],before["results"]+1)
        _, review = self.request("/school-admin/result-review",cookie=admin)
        self.assertIn("student=33&amp;term=Term+1",review)
        self.save("reports", admin, action="report", student_id=33, term="Term 1", teacher_note="QA", head_note="QA", publish="yes")
        self.assertEqual(counts()["results"],before["results"])
        _, profile = self.request("/school-admin/learner?id=33",cookie=admin)
        for heading in ("Learner record","Recent attendance","Recent payments","Results"):
            self.assertIn(heading,profile)
        owing = next(r["id"] for r in self.store.snapshot(None)["students"] if r["term_fee"]-r["paid"] >= 1000)
        ref, amount = self.store.reserve_checkout(owing,"test-checkout@example.test","10.00")
        self.assertEqual(counts()["checkouts"],before["checkouts"]+1)
        _, pending = self.request("/school-admin/reconciliation",cookie=admin)
        self.assertIn(ref,pending)
        self.assertIn("Awaiting verification",pending)
        self.assertNotIn("test-checkout@example.test",pending)
        self.store.confirm_checkout(ref,amount)
        self.store.confirm_checkout(ref,amount)
        self.assertEqual(counts()["checkouts"],before["checkouts"])
        _, verified = self.request("/school-admin/reconciliation",cookie=admin)
        self.assertIn("Confirmed",verified)
        self.assertIn("View receipt",verified)
        self.assertEqual(len(self.store.rows("SELECT id FROM payments WHERE reference=?",(ref,))),1)

    def test_all_settings_panels_and_saved_preferences(self):
        from school_settings import TABS, RECEIPT, values
        admin=self.admin()
        for key, label in TABS:
            _, page=self.request("/school-admin/settings?tab="+key,cookie=admin)
            self.assertIn('aria-current="page">'+label.replace("&","&amp;"),page)
        self.save("settings",admin,action="panel",panel="profile",name="Demo Administrator",email="demo@example.test",phone="0200000000")
        self.assertEqual(values(self.store,"profile")["name"],"Demo Administrator")
        draft=dict(RECEIPT,title="DEMO FEE RECEIPT",copies="no",accent="#2244aa")
        self.save("settings",admin,action="panel",panel="receipt",**draft)
        _, page=self.request("/school-admin/settings?tab=receipt",cookie=admin)
        self.assertIn("DEMO FEE RECEIPT",page)
        self.assertEqual(values(self.store,"receipt")["copies"],"no")
        _, page=self.request("/school-admin/settings?tab=receipt",cookie=admin,form=dict(draft,action="panel",panel="receipt",accent="invalid"),status=400)
        self.assertIn("Choose a valid colour",page)
        self.assertEqual(values(self.store,"receipt")["accent"],"#2244aa")
        self.save("settings",admin,action="panel",panel="term",year="2026/2027",overview_term="Term 3")
        self.assertEqual(self.store.workspace_settings()["overview_term"],"Term 3")
        self.save("settings",admin,action="panel",panel="help",urgency="Soon",description="Sample support question")
        self.assertEqual(len(self.store.rows("SELECT * FROM support_requests")),1)
        self.request("/school-admin/settings",cookie=admin,form=dict(action="panel",panel="security"),status=400)

    def test_extended_school_admin_workflows(self):
        admin=self.admin()
        student=str(self.store.learners()[0]["id"])
        staff=str(self.store.rows("SELECT id FROM staff LIMIT 1")[0]["id"])
        def save(module,**data): return self.save(module,admin,**data)
        save("accounts",action="expense",title="Sample stationery",category="Supplies",day=self.day,amount="25")
        save("books",action="item",name="Sample workbook",price="10",quantity="3")
        book=str(self.store.rows("SELECT id FROM extension_items WHERE kind='Book'")[0]["id"])
        sale={"action":"sale","item":book,"student_id":student,"day":self.day,"quantity":"2"}
        save("books",**sale)
        self.request("/school-admin/books",cookie=admin,form=sale,status=400)
        self.assertEqual(self.store.rows("SELECT quantity FROM extension_items WHERE id=?",(book,))[0]["quantity"],1)
        save("canteen",action="item",name="Sample lunch",price="5",quantity="4")
        lunch=str(self.store.rows("SELECT id FROM extension_items WHERE kind='Canteen'")[0]["id"])
        charge={"action":"sale","item":lunch,"student_id":student,"day":self.day,"quantity":"1"}
        self.request("/school-admin/canteen",cookie=admin,form=charge,status=400)
        save("canteen",action="top-up",student_id=student,day=self.day,amount="15")
        save("canteen",**charge)
        self.assertEqual(self.store.rows("SELECT SUM(delta) AS total FROM extension_wallets")[0]["total"],1000)
        save("petty-cash",action="fund",description="Sample allocation",day=self.day,amount="30")
        self.request("/school-admin/petty-cash",cookie=admin,form=dict(action="expense",description="Too much",day=self.day,amount="50"),status=400)
        save("petty-cash",action="expense",description="Sample purchase",day=self.day,amount="10")
        save("payroll",action="run",period=self.day[:7])
        run=str(self.store.rows("SELECT id FROM extension_payruns")[0]["id"])
        save("payroll",action="line",run=run,staff=staff,amount="500")
        save("payroll",action="approve",id=run)
        save("payroll",action="paid",id=run)
        self.request("/school-admin/payroll",cookie=admin,form=dict(action="paid",id=run),status=400)
        self.assertEqual(len(self.store.rows("SELECT * FROM payroll_records WHERE reference LIKE 'DEMO-RUN-%'")),1)
        save("leaves",action="request",staff=staff,start=self.day,end=self.day,reason="Sample request")
        leave=str(self.store.rows("SELECT id FROM extension_leaves")[0]["id"])
        save("leaves",action="approve",id=leave)
        save("bus",action="route",name="Sample route",stops="Stop A")
        route=str(self.store.rows("SELECT id FROM extension_bus_routes")[0]["id"])
        save("bus",action="rider",student_id=student,route=route,stop="Stop A")
        mark=dict(action="mark",student_id=student,day=self.day,run="Morning")
        self.request("/school-admin/bus",cookie=admin,form=dict(mark,state="Alighted"),status=400)
        save("bus",**mark,state="Boarded");save("bus",**mark,state="Alighted")
        save("pickup",action="arrive",student_id=student,day=self.day)
        self.request("/school-admin/pickup",cookie=admin,form=dict(action="collect",student_id=student,day=self.day),status=400)
        save("pickup",action="collect",student_id=student,day=self.day,verified="yes")
        save("completed",action="record",student_id=student,year=self.day[:4])
        save("secretaries",action="draft",name="Demo Secretary",phone="0200000000",email="secretary@example.test")
        save("finance-admins",action="draft",name="Demo Accounts",phone="0200000001",email="accounts@example.test")
        save("student-logins",action="plan",class_name=self.store.learners()[0]["class_name"])
        save("notifications",action="alert",title="Test alert",body="Sample staff alert")
        save("announcements",action="notice",title="Test notice",body="Sample announcement",class_name="")
        from school_more import MODULES as MORE
        for module in MORE:
            self.request("/school-admin/"+module,cookie=admin)
        self.assertIn("Sample stationery",self.request("/school-admin/accounts",cookie=admin)[1])

    def test_provider_unavailable_no_side_effects(self):
        admin, family = self.admin(), self.portal("family@nexbridge.example")
        self.request("/portal", cookie=family, form={"action":"checkout","amount":"20"}, status=400)
        self.assertEqual(self.store.rows("SELECT * FROM checkouts"), [])
        self.request("/school-admin/messages", cookie=admin, form={"action":"deliver","channel":"email"}, status=400)
        self.assertEqual(self.store.rows("SELECT * FROM deliveries"), [])
        response, _ = self.request("/auth/google", status=303)
        self.assertEqual(response.getheader("Location"), "/login?error=google-setup")


if __name__ == "__main__":
    unittest.main(verbosity=2)
