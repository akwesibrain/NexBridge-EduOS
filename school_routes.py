import json
import re
from http import HTTPStatus
from secrets import token_urlsafe
from sqlite3 import Error as DatabaseError
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

from school_admin import InputError, required_text
from school_pages import MODULES, admin_offline_page, base, link, portal_home, portal_login, public_school, receipt_page, render_module, timetable_rows, learner_profile, reconciliation, result_review
from school_platform import integer
from school_providers import available, deliver_message, open_checkout, validate_recipient, verified_checkout


PORTAL_COOKIE = "nexbridge_portal"
PORTAL_ACCOUNTS = {
    "family@nexbridge.example": ("family", 33),
    "learner@nexbridge.example": ("learner", 32),
}
portal_sessions = {}
portal_lock = Lock()


def form_values(query, maximum=24):
    return {key: values[-1] for key, values in parse_qs(query, keep_blank_values=True, max_num_fields=maximum).items()}


class SchoolRoutes:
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
            return self.rfile.read(length).decode("utf-8")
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
        return role, identifier

    def portal_sign_in(self, payload):
        email = payload.get("email", "").strip().casefold()
        if payload.get("password") != self.portal_password:
            self.redirect("/portal-login?error=credentials")
            return
        account = PORTAL_ACCOUNTS.get(email)
        if not account:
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
        elif path == "/offline-tools.html" and self.signed_in():
            self.send_markup(admin_offline_page())
        elif path in {"/portal", "/portal/payment-return", "/portal/receipt"}:
            self.read_portal(path, query)
        elif path == "/api/school/offline":
            self.offline_request()
        elif path == "/school-admin" or path.startswith("/school-admin/"):
            if not self.signed_in():
                self.redirect("/login")
                return True
            key = path.rsplit("/", 1)[-1]
            if key == "school-admin":
                self.redirect("/workspace")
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
                self.send_markup(render_module(self.school_data, key, params, "Saved." if params.get("saved") == "yes" else ""))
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
        module = path.rsplit("/", 1)[-1] if path.startswith("/school-admin/") else None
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
        try:
            payload = form_values(self.read_payload("application/x-www-form-urlencoded"))
            if path == "/portal-login":
                self.portal_sign_in(payload)
            elif path == "/portal":
                self.write_portal(payload)
            else:
                self.write_module(module, payload)
        except (InputError, DatabaseError, ValueError) as error:
            message = str(error) if isinstance(error, InputError) else "This request could not be saved."
            if module in MODULES:
                self.send_markup(render_module(self.school_data, module, {}, message, True), HTTPStatus.BAD_REQUEST)
            elif path == "/portal" and self.portal_session():
                self.send_markup(portal_home(self.school_data, *self.portal_session(), message, True), HTTPStatus.BAD_REQUEST)
            else:
                self.send_markup(portal_login(True, self.signed_in()), HTTPStatus.BAD_REQUEST)
        return True

    def write_module(self, module, payload):
        store = self.school_data
        action = payload.get("action")
        handlers = {
            ("admissions", "create"): store.save_application,
            ("reports", "score"): store.save_score,
            ("reports", "report"): store.save_report,
            ("billing", "bill"): store.bill_class,
            ("messages", "notice"): store.add_notice,
            ("lessons", "lesson"): store.save_lesson,
            ("staff", "staff"): store.save_staff,
            ("settings", "settings"): store.save_workspace_settings,
            ("timetable", "schedule"): store.save_timetable,
            ("website", "site"): store.save_site,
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
        params = {"saved": "yes"}
        if module == "reports":
            params.update(student=payload.get("student_id"), term=payload.get("term"))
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
        portal = self.portal_session()
        teacher = self.school_data.staff_member(portal[1], "Teacher") if portal and portal[0] == "teacher" else None
        admin = self.signed_in()
        if not admin and not teacher:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in as a school administrator or teacher."})
            return
        group = None if admin else teacher["class_name"]
        try:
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
                self.school_data.assert_student(payload.get("student_id"), group)
                self.school_data.mark_attendance(payload)
            elif kind == "score":
                self.school_data.save_score(payload, group)
            elif kind == "lesson":
                self.school_data.save_lesson(payload, group)
            else:
                raise InputError("Choose a valid offline tool.")
            self.send_json(HTTPStatus.OK, {"saved": True})
        except (InputError, ValueError, DatabaseError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error) if isinstance(error, InputError) else "Could not save this entry."})
