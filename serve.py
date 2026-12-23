import json
from datetime import date
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from sqlite3 import Error as DatabaseError
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from google_sign_in import CALLBACK_PATH, begin_flow, load_client, verify_callback
from school_admin import InputError
from school_operations import calendar_events, event_date, overview_signals
from school_platform import SchoolPlatform
from school_jarvis import jarvis_report
from school_jarvis_voice import transcribe as jarvis_transcribe, ready as jarvis_voice_ready, MAX_BYTES as JARVIS_VOICE_MAX
from school_jarvis_gateway import gateway as jarvis_gateway, GatewayError
from school_routes import SchoolRoutes

SITE = Path(__file__).resolve().parent / "site"
school_store = SchoolPlatform(SITE.parent / "data" / "school-admin.sqlite3")
ADMIN_WRITES = {
    "/api/admin/students": "add_student",
    "/api/admin/attendance": "mark_attendance",
    "/api/admin/payments": "record_payment",
}
PAGES = {
    "/login", "/forgot-password", "/features", "/pricing", "/how-it-works", "/contact",
    "/privacy-policy", "/terms-of-service",
}
LOCAL_ORIGINS = {"http://127.0.0.1:4173", "http://localhost:4173"}
SESSION_COOKIE = "nexbridge_demo"
SESSION_SECONDS = 3600
REMEMBER_SECONDS = 7 * 24 * 3600
DEMO_EMAIL = "demo@nexbridge.example"
DEMO_PHONES = {"0200000000", "+233200000000", "233200000000"}
DEMO_PASSWORD = "NexBridgeDemo2026"
GOOGLE_FLOW_COOKIE = "nexbridge_google_state"
GOOGLE_FLOW_SECONDS = 600
GOOGLE_COOKIE_OPTIONS = "Path=/auth/google; HttpOnly; SameSite=Lax"
google_client = load_client(SITE.parent)
google_flows = {}
demo_sessions = {}
session_lock = Lock()
LOGIN_ERRORS = {
    "error=credentials": b'Those sign-in details did not match. <a href="/forgot-password">Check the demo credentials</a>.',
    "error=google-setup": b'Google sign-in needs an OAuth client configured for this site. You can use the demo account in the meantime.',
    "error=google-cancelled": b'Google sign-in was cancelled. You can try again.',
    "error=google": b'Google sign-in could not be completed. Please try again.',
}


class Local(SchoolRoutes):
    @property
    def portal_password(self) -> str:
        return DEMO_PASSWORD

    @property
    def school_data(self) -> SchoolPlatform:
        return school_store

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE), **kwargs)

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # Navigation can close an in-progress response.
            self.close_connection = True

    def route(self):
        path = self.translate_path(self.path)
        return "/" + Path(path).relative_to(SITE).as_posix().rstrip("/")

    def end_headers(self):
        route = self.route()
        local_form = route in {"/login.html", "/workspace.html", "/portal", "/portal-login", "/offline-tools.html", "/school-admin"} or route.startswith("/school-admin/")
        form_action = "'self'" if local_form else "'none'"
        self.send_header(
            "Content-Security-Policy",
            f"connect-src 'self'; form-action {form_action}; frame-src 'none'; "
            "frame-ancestors 'none'; script-src 'self' 'unsafe-inline'",
        )
        if local_form or route.startswith(("/demo/", "/auth/", "/api/", "/assets/school-jarvis")):
            self.send_header("Cache-Control", "no-store")
        if route.startswith("/auth/"):
            self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def cookie_value(self, name: str) -> str:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        session = cookie.get(name)
        return session.value if session else ""

    def signed_in(self) -> bool:
        with session_lock:
            return demo_sessions.get(self.cookie_value(SESSION_COOKIE), 0) > monotonic()

    def correct_local_origin(self) -> bool:
        origin = self.headers.get("Origin")
        return origin in LOCAL_ORIGINS and origin == f"http://{self.headers.get('Host')}"

    def send_json(self, status: int, payload: object) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def admin_request(self, path, query=None):
        if not self.signed_in():
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in to open the workspace."})
            return
        try:
            if path == "/api/admin/jarvis-voice" and query is not None:
                self.send_json(HTTPStatus.OK, {"configured": jarvis_voice_ready()})
                return
            if path == "/api/admin/jarvis-ai" and query is not None:
                self.send_json(HTTPStatus.OK, jarvis_gateway.status())
                return
            if path == "/api/admin/jarvis-report" and query is not None:
                day = parse_qs(query, max_num_fields=2).get("day", [None])[-1]
                self.send_json(HTTPStatus.OK, jarvis_report(school_store, day))
                return
            if path == "/api/admin/calendar" and query is not None:
                month = parse_qs(query, max_num_fields=2).get("month", [date.today().isoformat()[:7]])[-1]
                self.send_json(HTTPStatus.OK, {"events": calendar_events(school_store, event_date(month + "-01"))})
                return
            if path == "/api/admin/dashboard" and query is not None:
                day = parse_qs(query, max_num_fields=4).get("day", [None])[-1]
                data = school_store.snapshot(day)
                data["settings"] = school_store.workspace_settings()
                data["office_queue"] = school_store.office_queue()
                data["operations"] = overview_signals(school_store, date.fromisoformat(data["day"]), data["settings"]["overview_term"])
                self.send_json(HTTPStatus.OK, data)
                return
            if not self.correct_local_origin():
                self.send_json(HTTPStatus.FORBIDDEN, {"error": "Open the dashboard directly on this computer."})
                return
            if path == "/api/admin/jarvis-voice":
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get_content_type() != "audio/wav" or not 44 < length <= JARVIS_VOICE_MAX:
                    raise InputError("Send a voice recording up to twelve seconds.")
                self.send_json(HTTPStatus.OK, jarvis_transcribe(self.rfile.read(length)))
                return
            if self.headers.get_content_type() != "application/json":
                raise InputError("Send a valid dashboard form.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise InputError("Send a valid dashboard form.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise InputError("Send a valid dashboard form.")
            if path == "/api/admin/jarvis-intent":
                self.send_json(HTTPStatus.OK, jarvis_gateway.classify(payload))
                return
            result = getattr(school_store, ADMIN_WRITES[path])(payload)
            self.send_json(HTTPStatus.OK, result)
        except GatewayError as error:
            self.send_json(error.status, {"error": str(error)})
        except InputError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Check the form and try again."})
        except DatabaseError:
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "The local database is unavailable. Please try again."})

    def redirect(self, location: str, *cookies: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        for cookie in cookies:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def log_request(self, code="-", size="-"):
        if urlsplit(self.path).path == CALLBACK_PATH:
            self.log_message('"%s %s" %s %s', self.command, CALLBACK_PATH, str(code), str(size))
        else:
            super().log_request(code, size)

    def sign_in(self, remember=False, google=False):
        now = monotonic()
        token = token_urlsafe(32)
        with session_lock:
            for expired in [key for key, expiry in demo_sessions.items() if expiry <= now]:
                del demo_sessions[expired]
            demo_sessions.pop(self.cookie_value(SESSION_COOKIE), None)
            demo_sessions[token] = now + (REMEMBER_SECONDS if remember else SESSION_SECONDS)
        max_age = f"; Max-Age={REMEMBER_SECONDS}" if remember else ""
        session_cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite={'Lax' if google else 'Strict'}{max_age}"
        if google:
            self.redirect("/workspace", session_cookie, self.clear_google_cookie())
        else:
            self.redirect("/workspace", session_cookie)

    def clear_google_cookie(self):
        return f"{GOOGLE_FLOW_COOKIE}=; {GOOGLE_COOKIE_OPTIONS}; Max-Age=0"

    def start_google_sign_in(self):
        if not google_client:
            self.redirect("/login?error=google-setup")
            return
        if self.headers.get("Host") != google_client.callback_host:
            self.redirect(f"http://{google_client.callback_host}/auth/google")
            return
        now = monotonic()
        flow, authorization_url = begin_flow(google_client, now + GOOGLE_FLOW_SECONDS)
        with session_lock:
            for expired in [key for key, item in google_flows.items() if item.expires_at <= now]:
                del google_flows[expired]
            google_flows.pop(self.cookie_value(GOOGLE_FLOW_COOKIE), None)
            google_flows[flow.state] = flow
        self.redirect(authorization_url, f"{GOOGLE_FLOW_COOKIE}={flow.state}; {GOOGLE_COOKIE_OPTIONS}; Max-Age={GOOGLE_FLOW_SECONDS}")

    def finish_google_sign_in(self, query):
        if not google_client or self.headers.get("Host") != google_client.callback_host:
            self.redirect("/login?error=google-setup")
            return
        try:
            params = parse_qs(query, max_num_fields=16)
        except ValueError:
            self.redirect("/login?error=google")
            return
        state = self.cookie_value(GOOGLE_FLOW_COOKIE)
        if not state or params.get("state") != [state]:
            self.redirect("/login?error=google")
            return
        with session_lock:
            flow = google_flows.pop(state, None)
        if not flow or flow.expires_at <= monotonic():
            self.redirect("/login?error=google", self.clear_google_cookie())
            return
        if params.get("error") == ["access_denied"]:
            self.redirect("/login?error=google-cancelled", self.clear_google_cookie())
            return
        codes = params.get("code", [])
        try:
            verified = "error" not in params and len(codes) == 1 and verify_callback(google_client, flow, codes[0])
        except ImportError:
            self.redirect("/login?error=google-setup", self.clear_google_cookie())
            return
        if verified:
            self.sign_in(google=True)
        else:
            self.redirect("/login?error=google", self.clear_google_cookie())

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/auth/google":
            self.start_google_sign_in()
        elif url.path == CALLBACK_PATH:
            self.finish_google_sign_in(url.query)
        elif url.path in {"/api/admin/dashboard", "/api/admin/calendar", "/api/admin/jarvis-report", "/api/admin/jarvis-ai", "/api/admin/jarvis-voice"}:
            self.admin_request(url.path, query=url.query)
        elif url.path == "/api/v1/auth/me":
            # The public marketing pages check for a hosted session on load.
            self.send_json(HTTPStatus.UNAUTHORIZED, {"detail": "No hosted session is active."})
        else:
            try:
                if not self.read_school_route(url.path, url.query):
                    super().do_GET()
            except DatabaseError:
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "The local school database is temporarily unavailable.")

    def send_head(self):
        route = self.route()
        if route in {"/login", "/login.html"}:
            query = urlsplit(self.path).query
            self.path = "/login.html"
            if query in LOGIN_ERRORS:
                content = (SITE / "login.html").read_bytes().replace(
                    b"<!-- sign-in-error -->",
                    b'<p class="sign-in-error" role="alert">' + LOGIN_ERRORS[query] + b'</p>',
                )
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                return BytesIO(content)
        elif route in {"/workspace", "/workspace.html"}:
            if not self.signed_in():
                self.redirect("/login")
                return None
            self.path = "/workspace.html"
            workspace = SITE.with_name("workspace.html")
            file = workspace.open("rb")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(workspace.stat().st_size))
            self.end_headers()
            return file
        elif route in PAGES:
            self.path = route + ".html"
        return super().send_head()

    def do_POST(self):
        path = urlsplit(self.path).path
        if path in ADMIN_WRITES or path in {"/api/admin/jarvis-intent", "/api/admin/jarvis-voice"}:
            self.admin_request(path)
            return
        try:
            if self.write_school_route(path):
                return
        except DatabaseError:
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "The local school database is temporarily unavailable.")
            return
        if path not in {"/demo/sign-in", "/demo/end"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not self.correct_local_origin():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if path == "/demo/end":
            with session_lock:
                demo_sessions.pop(self.cookie_value(SESSION_COOKIE), None)
            self.redirect("/login", f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")
        else:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    raise ValueError
                fields = parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=3)
            except ValueError:
                self.redirect("/login?error=credentials")
                return
            identifiers = fields.get("identifier", [""])
            identifier = identifiers[0].strip().casefold()
            phone = identifier.translate(str.maketrans("", "", " -()."))
            identifier_matches = identifier == DEMO_EMAIL or phone in DEMO_PHONES
            if len(identifiers) != 1 or not identifier_matches or fields.get("password") != [DEMO_PASSWORD]:
                self.redirect("/login?error=credentials")
                return
            self.sign_in(remember=fields.get("remember") == ["yes"])


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser(description="Run the local NexBridge EduOS demo.")
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    LOCAL_ORIGINS = {f"http://{host}:{args.port}" for host in ("127.0.0.1", "localhost")}
    if google_client and google_client.callback_host.rsplit(":", 1)[-1] != str(args.port):
        google_client = None
    ThreadingHTTPServer(("127.0.0.1", args.port), Local).serve_forever()
