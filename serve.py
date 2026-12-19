from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit

SITE = Path(__file__).resolve().parent / "site"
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
DEMO_SCHOOL_CODE = "cedar-demo"
DEMO_USERNAME = "demo"
DEMO_PASSWORD = "NexBridgeDemo2026"
demo_sessions = {}
session_lock = Lock()


class Local(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE), **kwargs)

    def route(self):
        path = self.translate_path(self.path)
        return "/" + Path(path).relative_to(SITE).as_posix().rstrip("/")

    def end_headers(self):
        route = self.route()
        local_form = route in {"/login.html", "/workspace.html"}
        form_action = "'self'" if local_form else "'none'"
        self.send_header(
            "Content-Security-Policy",
            f"connect-src 'self'; form-action {form_action}; frame-src 'none'; "
            "frame-ancestors 'none'; script-src 'self' 'unsafe-inline'",
        )
        if local_form or route.startswith("/demo/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        session = cookie.get(SESSION_COOKIE)
        return session.value if session else ""

    def redirect(self, location, cookie=None):
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def send_head(self):
        route = self.route()
        if route in {"/login", "/login.html"}:
            query = urlsplit(self.path).query
            self.path = "/login.html"
            if query in {"error=credentials", "error=credentials&method=school"}:
                content = (SITE / "login.html").read_bytes().replace(
                    b"<!-- sign-in-error -->",
                    b'<p class="sign-in-error" role="alert">Those sign-in details did not match. <a href="/forgot-password">Check the demo credentials</a>.</p>',
                )
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                return BytesIO(content)
        elif route in {"/workspace", "/workspace.html"}:
            with session_lock:
                active = demo_sessions.get(self.session_token(), 0) > monotonic()
            if not active:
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
        if path not in {"/demo/sign-in", "/demo/end"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        origin = self.headers.get("Origin")
        if origin not in LOCAL_ORIGINS or origin != f"http://{self.headers.get('Host')}":
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if path == "/demo/sign-in":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    raise ValueError
                fields = parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=5)
            except ValueError:
                self.redirect("/login?error=credentials")
                return
            identifiers = fields.get("identifier", [""])
            identifier = identifiers[0].strip().casefold()
            school_sign_in = fields.get("method") == ["school"]
            if school_sign_in:
                usernames = fields.get("username", [""])
                identifier_matches = (
                    identifier == DEMO_SCHOOL_CODE
                    and len(usernames) == 1
                    and usernames[0].strip().casefold() == DEMO_USERNAME
                )
            else:
                phone = identifier.translate(str.maketrans("", "", " -()."))
                identifier_matches = fields.get("method") == ["account"] and (
                    identifier == DEMO_EMAIL or phone in DEMO_PHONES
                )
            if len(identifiers) != 1 or not identifier_matches or fields.get("password") != [DEMO_PASSWORD]:
                error_url = "/login?error=credentials"
                if school_sign_in:
                    error_url += "&method=school"
                self.redirect(error_url)
                return

        with session_lock:
            now = monotonic()
            for expired in [key for key, expiry in demo_sessions.items() if expiry <= now]:
                del demo_sessions[expired]
            demo_sessions.pop(self.session_token(), None)
            if path == "/demo/sign-in":
                token = token_urlsafe(32)
                remember = fields.get("remember") == ["yes"]
                demo_sessions[token] = now + (REMEMBER_SECONDS if remember else SESSION_SECONDS)
                destination, max_age = "/workspace", f"; Max-Age={REMEMBER_SECONDS}" if remember else ""
            else:
                token, destination, max_age = "", "/login", "; Max-Age=0"
        self.redirect(destination, f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict{max_age}")


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 4173), Local).serve_forever()
