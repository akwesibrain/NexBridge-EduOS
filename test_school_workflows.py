import contextlib
import datetime
import json
import pathlib
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import school_routes
import serve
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
        self.request("/login")
        self.request("/workspace", status=303)
        self.request("/api/admin/dashboard", status=401)
        admin = self.admin()
        _, dashboard = self.request("/workspace", cookie=admin)
        self.assertNotIn("All tools directory", dashboard)
        sidebar = dashboard.split('<nav id="school-nav"', 1)[1].split("</nav>", 1)[0]
        self.assertNotIn("<details", sidebar)
        self.assertEqual(sidebar.count("<a href="), 12)
        for path in ('#learners', '/school-admin/admissions', '#attendance', '#fees',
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
                self.assertIn('class="eduos-v18 school-feature"', page)
                self.assertNotIn('target="_blank"', page)
        for route in ("/portal-login", "/offline-tools.html"):
            _, page = self.request(route, cookie=admin)
            self.assertIn('id="school-nav"', page)
            _, public_page = self.request(route)
            self.assertNotIn('id="school-nav"', public_page)
        self.request("/demo/end", cookie=admin, form={}, status=303)
        self.request("/api/admin/dashboard", cookie=admin, status=401)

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
