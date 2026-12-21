import json
import re
from abc import ABC, abstractmethod
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler
from secrets import token_urlsafe
from sqlite3 import Error as DatabaseError
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

from school_admin import InputError, required_text
from school_operations import cancel_event, import_learners, promote_learner, record_event, record_payroll, record_staff_attendance, record_term
from school_pages import (
    MODULES, REPORT_LAYOUTS, admin_offline_page, base, learner_profile, link, portal_home, portal_login,
    public_school, receipt_page, reconciliation, render_module, result_review, timetable_rows,
)
from school_platform import SchoolPlatform, integer
from school_more import MODULES as MORE_MODULES, write as write_more
from school_providers import available, deliver_message, open_checkout, validate_recipient, verified_checkout


PORTAL_COOKIE = "nexbridge_portal"
PORTAL_ACCOUNTS = {
    "family@nexbridge.example": ("family", 33),
    "learner@nexbridge.example": ("learner", 32),
}
ADMIN_FEATURE_PATHS = {
    "/school-admin/students/upload": "bulk-upload",
    "/school-admin/staff/roles": "staff-roles",
    "/school-admin/staff/audit": "staff-audit",
    "/school-admin/teacher-attendance/records": "staff-records",
    "/school-admin/teachers/new": "teacher-create",
    "/school-admin/finance-admins/new": "finance-admins",
    "/school-admin/payroll/leaves": "leaves",
    "/school-admin/payroll/summary": "payroll-summary",
    "/school-admin/messaging": "messages",
    "/school-admin/grading": "reports",
    "/school-admin/teacher-attendance": "staff-register",
    "/school-admin/finance": "finance-summary",
    "/school-admin/fees": "billing",
}
portal_sessions = {}
portal_lock = Lock()


def form_values(query, maximum=24):
    return {key: values[-1] for key, values in parse_qs(query, keep_blank_values=True, max_num_fields=maximum).items()}


def admin_feature(path):
    if path in ADMIN_FEATURE_PATHS:
        return ADMIN_FEATURE_PATHS[path]
    key = path.removeprefix("/school-admin/")
    return key if path != key and "/" not in key else None


class SchoolRoutes(SimpleHTTPRequestHandler, ABC):
    @property
    @abstractmethod
    def school_data(self) -> SchoolPlatform:
        pass

    @property
    @abstractmethod
    def portal_password(self) -> str:
        pass

    @abstractmethod
    def cookie_value(self, name: str) -> str:
        pass

    @abstractmethod
    def signed_in(self) -> bool:
        pass

    @abstractmethod
    def correct_local_origin(self) -> bool:
        pass

    @abstractmethod
    def send_json(self, status: int, payload: object) -> None:
        pass

    @abstractmethod
    def redirect(self, location: str, *cookies: str) -> None:
        pass

    def send_markup(self, content, status=HTTPStatus.OK):
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_payload(self, content_type, limit=8192):
        if self.headers.get_content_type() != content_type:
            raise InputError("Submit the form again from the school workspace.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= limit:
                raise ValueError
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError
            return body.decode("utf-8")
        except ValueError:
            raise InputError("The form could not be read.") from None

    def portal_session(self):
        token = self.cookie_value(PORTAL_COOKIE)
        with portal_lock:
            session = portal_sessions.get(token)
        if not session or session[0] <= monotonic():
            return None
        _, role, identifier = session
        if role in ("teacher", "accounts") and not self.school_data.staff_member(identifier, role.title()):
            return None
        if role in ("family", "learner") and not self.school_data.rows("SELECT 1 FROM students WHERE id=?", (identifier,)):
            return None
        return role, identifier

    def portal_sign_in(self, payload):
        email = payload.get("email", "").strip().casefold()
        if payload.get("password") != self.portal_password:
            self.redirect("/portal-login?error=credentials")
            return
        account = PORTAL_ACCOUNTS.get(email)
        if account:
            if not self.school_data.rows("SELECT 1 FROM students WHERE id=?", (account[1],)):
                self.redirect("/portal-login?error=credentials")
                return
        else:
            staff = self.school_data.staff_member(email)
            if staff and staff["role"] in ("Teacher", "Accounts"):
                account = (staff["role"].lower(), email)
        if not account:
            self.redirect("/portal-login?error=credentials")
            return
        now, token = monotonic(), token_urlsafe(32)
        with portal_lock:
            for expired in [key for key, session in portal_sessions.items() if session[0] <= now]:
                del portal_sessions[expired]
            portal_sessions.pop(self.cookie_value(PORTAL_COOKIE), None)
            portal_sessions[token] = (now + 3600, *account)
        self.redirect("/portal", f"{PORTAL_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax")

    def read_school_route(self, path, query):
        if path == "/school":
            page = public_school(self.school_data)
            if page:
                self.send_markup(page)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        elif path == "/portal-login":
            self.send_markup(portal_login(query == "error=credentials", self.signed_in()))
        elif path == "/offline-tools.html" and query not in {"standalone=1", "from=portal"} and self.signed_in():
            self.send_markup(admin_offline_page())
        elif path in {"/portal", "/portal/payment-return", "/portal/receipt"}:
            self.read_portal(path, query)
        elif path == "/api/school/offline":
            self.offline_request()
        elif path.rstrip("/") == "/school-admin" or path.startswith("/school-admin/"):
            if not self.signed_in():
                self.redirect("/login")
                return True
            key = admin_feature(path)
            if path.rstrip("/") == "/school-admin":
                self.redirect("/workspace")
            elif key in {"students","attendance","fees-checker","receipts"}:
                self.redirect({"students":"/workspace#learners","attendance":"/workspace#attendance","fees-checker":"/workspace#fees","receipts":"/workspace?ledger=receipts#fees"}[key])
            elif key == "receipt":
                self.send_receipt(query, back="/workspace#fees")
            elif key == "learner":
                try:
                    params = form_values(query)
                except ValueError:
                    params = {}
                page = learner_profile(self.school_data, params.get("id"))
                if page is None:
                    self.send_error(HTTPStatus.NOT_FOUND, "Learner not found.")
                else:
                    self.send_markup(page)
            elif key == "reconciliation":
                self.send_markup(reconciliation(self.school_data))
            elif key == "result-review":
                self.send_markup(result_review(self.school_data))
            elif key in MODULES:
                try:
                    params = form_values(query)
                except ValueError:
                    params = {}
                message = "Saved." if params.get("saved") == "yes" else ""
                if key == "bulk-upload" and params.get("added", "").isdigit() and params.get("skipped", "").isdigit():
                    message = f'{params["added"]} students added. {params["skipped"]} duplicate entries skipped.'
                self.send_markup(render_module(self.school_data, key, params, message))
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        else:
            return False
        return True

    def read_portal(self, path, query):
        session = self.portal_session()
        if not session:
            self.redirect("/portal-login")
            return
        role, learner = session
        if path == "/portal/receipt":
            if role not in {"family", "learner", "accounts"}:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            self.send_receipt(query, learner if role != "accounts" else None)
            return
        message, failed = "", False
        try:
            params = form_values(query)
            if path == "/portal/payment-return":
                reference = params.get("reference", "")
                if role != "family" or not re.fullmatch(r"NX-[a-zA-Z0-9-]{28}", reference):
                    raise InputError("This checkout does not belong to your family account.")
                entries = self.school_data.rows("SELECT student_id,state FROM checkouts WHERE reference=?", (reference,))
                if not entries or entries[0]["student_id"] != learner:
                    raise InputError("This checkout does not belong to your family account.")
                if entries[0]["state"] != "paid":
                    amount = verified_checkout(reference)
                    self.school_data.confirm_checkout(reference, amount)
                self.redirect("/portal?payment=confirmed")
                return
            if params.get("payment") == "confirmed":
                message = "Payment verified and recorded."
            elif params.get("saved") == "yes":
                message = "Saved."
        except (InputError, ValueError) as error:
            message, failed = (str(error) if isinstance(error, InputError) else "The portal could not read this request."), True
        self.send_markup(portal_home(self.school_data, role, learner, message, failed, params if not failed else {}))

    def send_receipt(self, query, learner=None, back="/portal"):
        try:
            number = integer(form_values(query).get("id"), "receipt number")
        except ValueError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        page = receipt_page(self.school_data, number, learner, back)
        if page:
            self.send_markup(page)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def write_school_route(self, path):
        module = admin_feature(path)
        if path == "/api/school/offline":
            self.offline_request(write=True)
            return True
        if module not in MODULES and path not in {"/portal-login", "/portal/logout", "/portal"}:
            return False
        if not self.correct_local_origin():
            self.send_error(HTTPStatus.FORBIDDEN)
            return True
        if module in MODULES and not self.signed_in():
            self.redirect("/login")
            return True
        if path == "/portal/logout":
            with portal_lock:
                portal_sessions.pop(self.cookie_value(PORTAL_COOKIE), None)
            self.redirect("/portal-login", f"{PORTAL_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")
            return True
        payload = {}
        query = urlsplit(self.path).query
        try:
            limit = 600000 if module == "bulk-upload" else 8192
            payload = form_values(self.read_payload("application/x-www-form-urlencoded", limit), maximum=64 if module=="settings" else 24)
            if path == "/portal-login":
                self.portal_sign_in(payload)
            elif path == "/portal":
                self.write_portal(payload)
            else:
                self.write_module(module, payload, query)
        except (InputError, ValueError) as error:
            message = str(error) if isinstance(error, InputError) else "This request could not be saved."
            if module in MODULES:
                params = self.module_context(module, payload, query)
                params["submitted"] = payload
                self.send_markup(render_module(self.school_data, module, params, message, True), HTTPStatus.BAD_REQUEST)
            elif path == "/portal" and self.portal_session():
                self.send_markup(portal_home(self.school_data, *self.portal_session(), message, True), HTTPStatus.BAD_REQUEST)
            else:
                self.send_markup(portal_login(True, self.signed_in()), HTTPStatus.BAD_REQUEST)
        return True

    @staticmethod
    def module_context(module, payload, query):
        if module == "settings" and payload.get("panel"):
            return {"tab":payload["panel"]}
        if module == "staff-register" and payload.get("day"):
            return {"day": payload["day"]}
        if module not in {"events", "reports", "admissions"}:
            return {}
        try:
            params = form_values(query)
        except ValueError:
            params = {}
        if module == "reports":
            context = {}
            if payload.get("student_id"):
                context["student"] = payload["student_id"]
            if payload.get("term"):
                context["term"] = payload["term"]
            if params.get("layout") in REPORT_LAYOUTS:
                context["layout"] = params["layout"]
            return context
        if module == "admissions":
            return {"view": "pending"} if params.get("view") == "pending" else {}
        if payload.get("action") == "create" and payload.get("day"):
            return {"day": payload["day"], "month": payload["day"][:7]}
        if payload.get("action") == "cancel":
            return {key: params[key] for key in ("day", "month") if key in params}
        return {}

    def write_module(self, module, payload, query=""):
        store = self.school_data
        action = payload.get("action")
        if module in MORE_MODULES:
            write_more(store,module,payload)
            self.redirect("/school-admin/"+module+"?saved=yes")
            return
        if module == "settings" and action == "panel":
            from school_settings import save_panel
            panel = save_panel(store, payload)
            self.redirect("/school-admin/settings?" + urlencode({"tab":panel,"saved":"yes"}))
            return
        if module == "bulk-upload" and action == "import":
            added, skipped = import_learners(store, payload)
            self.redirect("/school-admin/students/upload?" + urlencode({"added": added, "skipped": skipped}))
            return
        handlers = {
            ("admissions", "create"): store.save_application,
            ("reports", "score"): store.save_score,
            ("reports", "report"): store.save_report,
            ("billing", "bill"): store.bill_class,
            ("messages", "notice"): store.add_notice,
            ("lessons", "lesson"): store.save_lesson,
            ("staff", "staff"): store.save_staff,
            ("teacher-create", "teacher"): lambda values: store.save_staff(dict(values, role="Teacher"), create_only=True),
            ("settings", "settings"): store.save_workspace_settings,
            ("timetable", "schedule"): store.save_timetable,
            ("website", "site"): store.save_site,
            ("events", "create"): lambda values: record_event(store, values),
            ("events", "cancel"): lambda values: cancel_event(store, values),
            ("events", "term"): lambda values: record_term(store, values),
            ("staff-register", "mark"): lambda values: record_staff_attendance(store, values),
            ("finance-summary", "payroll"): lambda values: record_payroll(store, values),
            ("promotion", "promote"): lambda values: promote_learner(store, values),
        }
        if (module, action) in handlers:
            handlers[module, action](payload)
        elif module == "admissions" and action in {"review", "enrol", "archive"}:
            store.move_application(dict(payload, status={"review": "Review", "enrol": "Enrolled", "archive": "Archived"}[action]))
        elif module == "lessons" and action in {"submit", "approve", "return"}:
            store.move_lesson(dict(payload, status={"submit": "Submitted", "approve": "Approved", "return": "Needs changes"}[action]))
        elif module == "id-cards" and action == "scan":
            code = payload.get("code", "").strip().upper()
            if not re.fullmatch(r"SR-[0-9]{4,9}", code):
                raise InputError("Scan a printed learner card or enter an ID such as SR-0032.")
            store.mark_attendance({"student_id": int(code[3:]), "day": payload.get("day"), "status": "present"})
        elif module == "messages" and action == "deliver":
            self.send_school_message(payload)
        else:
            raise InputError("Choose an available action.")
        params = {"saved": "yes", **self.module_context(module, payload, query)}
        if module == "events" and action == "term" and payload.get("return_to") == "dashboard":
            self.redirect("/workspace?term_saved=1#overview")
            return
        if module == "teacher-create":
            self.redirect("/school-admin/teachers?saved=yes")
            return
        self.redirect(f"/school-admin/{module}?{urlencode(params)}")

    def send_school_message(self, payload):
        channel = payload.get("channel", "")
        if channel not in {"email", "sms"} or not available()[channel]:
            raise InputError("Connect the chosen delivery provider before sending a message.")
        recipient = required_text(payload.get("recipient"), "a recipient", 160)
        subject = required_text(payload.get("subject"), "a subject", 100)
        body = required_text(payload.get("body"), "a message", 1600)
        validate_recipient(channel, recipient)
        try:
            ref = UUID(payload.get("reference", "")).hex
        except ValueError:
            raise InputError("Open the message form again and retry.") from None
        if not self.school_data.dispatch_status(ref, channel, recipient, subject, "Pending"):
            raise InputError("This message has already been submitted.")
        try:
            deliver_message(channel, recipient, subject, body)
        except InputError:
            self.school_data.dispatch_status(ref, channel, recipient, subject, "Failed")
            raise
        self.school_data.dispatch_status(ref, channel, recipient, subject, "Accepted")

    def write_portal(self, payload):
        session = self.portal_session()
        if not session:
            self.redirect("/portal-login")
            return
        role, learner = session
        action = payload.get("action")
        if role == "teacher" and action in {"score", "lesson"}:
            teacher = self.school_data.staff_member(learner, "Teacher")
            if not teacher:
                raise InputError("This teacher account is inactive.")
            handler = self.school_data.save_score if action == "score" else self.school_data.save_lesson
            handler(payload, teacher["class_name"])
            self.redirect("/portal?saved=yes")
        elif role == "accounts" and action == "record":
            self.school_data.record_payment(dict(payload, student_id=integer(payload.get("student_id"), "learner")))
            self.redirect("/portal?saved=yes")
        elif role == "family" and action == "checkout":
            if not available()["paystack"]:
                raise InputError("This school has not configured Paystack.")
            host = self.headers["Origin"]
            email = "family@nexbridge.example"
            reference, amount = self.school_data.reserve_checkout(learner, email, payload.get("amount"))
            target = open_checkout(reference, amount, email, f"{host}/portal/payment-return")
            self.send_markup(base("Hosted checkout", '<main class="portal-shell"><h1>Continue to Paystack</h1>'
                                  '<p>Paystack will collect the payment and return you to the family portal.</p>' +
                                  link("Open secure checkout", target, True) + '</main>'))
        else:
            raise InputError("This action is unavailable for your portal role.")

    def offline_request(self, write=False):
        teacher_view = urlsplit(self.path).query == "from=portal"
        admin = self.signed_in() and not teacher_view
        try:
            group = None
            if not admin:
                portal = self.portal_session()
                teacher = self.school_data.staff_member(portal[1], "Teacher") if portal and portal[0] == "teacher" else None
                if not teacher:
                    self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in as a school administrator or teacher."})
                    return
                group = teacher["class_name"]
            if not write:
                self.send_json(HTTPStatus.OK, {"learners": self.school_data.learners(group), "timetable": timetable_rows(self.school_data, group)})
                return
            if not self.correct_local_origin():
                self.send_json(HTTPStatus.FORBIDDEN, {"error": "Open offline tools from this workspace."})
                return
            payload = json.loads(self.read_payload("application/json"))
            if not isinstance(payload, dict):
                raise InputError("Choose a valid offline entry.")
            kind = payload.get("kind")
            if kind == "attendance":
                self.school_data.mark_attendance(payload, group)
            elif kind == "score":
                self.school_data.save_score(payload, group)
            elif kind == "lesson":
                self.school_data.save_lesson(payload, group)
            else:
                raise InputError("Choose a valid offline tool.")
            self.send_json(HTTPStatus.OK, {"saved": True})
        except (InputError, ValueError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error) if isinstance(error, InputError) else "Could not save this entry."})
        except DatabaseError:
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "The local database is temporarily unavailable."})
