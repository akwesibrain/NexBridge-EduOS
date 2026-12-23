"""Central, demo-only Gemini gateway. The desktop never receives the key."""
from collections import deque
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener

MODEL = "gemini-3.5-flash-lite"
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
TASKS = frozenset(("attendance", "fees", "weekly", "queue", "greeting", "unsupported"))
SAFE = frozenset("hello hi hey good morning afternoon evening please jarvis show tell give get me the our school daily today attendance attend registers register incomplete missing submitted present absent absence late lateness punctuality class classes pupils learners students how many count summary weekly week briefing days seven fees fee outstanding unpaid overdue collected collections receipts receipt revenue balances balance payment payments owing owes debt finance admissions admission applications application pending results result queue tasks action office checkouts checkout attention report reports performance what which are is have has need needs not status total overview compare trend this last".split())
KEY_PATTERN = re.compile(r"(?:AIza[A-Za-z0-9_-]{20,100}|AQ\.[A-Za-z0-9_.-]{20,200})\Z")
class GatewayError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

def secret_path():
    root = os.environ.get("LOCALAPPDATA")
    return Path(root) / "NexBridge" / "EduOS" / "gemini-key.dpapi" if root and sys.platform == "win32" else None

class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

def dpapi(data, protect):
    if sys.platform != "win32":
        raise RuntimeError("Use the server secret manager on this platform.")
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise RuntimeError("Could not protect or unlock the server secret.")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree.restype = ctypes.c_void_p
        ctypes.windll.kernel32.LocalFree(ctypes.cast(output.pbData, ctypes.c_void_p))

def store_secret(key):
    if not KEY_PATTERN.fullmatch(key):
        raise ValueError("Invalid Gemini key format.")
    path = secret_path()
    if path is None:
        raise RuntimeError("Use a server secret manager with GEMINI_API_KEY.")
    path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = dpapi(key.encode("utf-8"), True)
    # Replace atomically. Only DPAPI ciphertext is written outside the repo.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encrypted)
        temporary = Path(f.name)
    try:
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()

def load_secret():
    # In production use the hosting platform's injected secret, not a local file.
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key if KEY_PATTERN.fullmatch(key) and os.environ.get("GEMINI_FREE_PROJECT") == "1" else ""
    path = secret_path()
    try:
        if path and path.is_file() and path.stat().st_size < 8192:
            value = dpapi(path.read_bytes(), False).decode("utf-8")
            if KEY_PATTERN.fullmatch(value):
                return value
    except (OSError, RuntimeError, UnicodeError):
        pass
    return ""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def gemini_request(key, keywords, system):
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": keywords}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 256}}
    req = Request(ENDPOINT, data=json.dumps(body).encode("utf-8"), headers={"x-goog-api-key":key,
                  "Content-Type":"application/json"}, method="POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            result = json.loads(response.read(65536))
    except HTTPError as error:
        if error.code == 429:
            raise GatewayError(429, "Gemini quota is reached. Use local reports or try later.") from None
        if error.code in (400, 401, 403):
            raise GatewayError(503, "NexBridge's Gemini connection is unavailable. Contact the platform administrator.") from None
        raise GatewayError(503, "Gemini is temporarily unavailable. No paid fallback was used.") from None
    except (URLError, OSError, ValueError, TimeoutError):
        raise GatewayError(503, "Gemini is temporarily unavailable.") from None
    try:
        parts = result["candidates"][0]["content"]["parts"]
        text = " ".join(p["text"] for p in parts if not p.get("thought") and isinstance(p.get("text"),str)).strip()
    except (KeyError, IndexError, TypeError):
        text = ""
    if not text:
        raise GatewayError(503, "Gemini returned no usable response.")
    return text

class JarvisGateway:
    def __init__(self, key_loader=load_secret, requester=gemini_request):
        self.key_loader, self.requester = key_loader, requester
        self.lock = Lock()
        self.requests = deque()
        self.active = 0

    def status(self):
        return {"configured": bool(self.key_loader()), "model": MODEL, "mode": "local-demo"}

    def classify(self, payload):
        if not isinstance(payload, dict) or set(payload) != {"keywords"}:
            raise GatewayError(400, "Only generic report keywords are accepted.")
        value = payload["keywords"]
        if not isinstance(value, str) or not 0 < len(value) <= 240:
            raise GatewayError(400, "Only generic report keywords are accepted.")
        tokens = value.split(" ")
        if not 0 < len(tokens) <= 32 or any(t not in SAFE for t in tokens):
            raise GatewayError(400, "Only generic report keywords are accepted.")
        key = self.key_loader()
        if not key:
            raise GatewayError(503, "NexBridge has not configured Gemini on this server.")
        now = monotonic()
        with self.lock:
            while self.requests and now-self.requests[0] >= 3600:
                self.requests.popleft()
            # Strict demo-wide throttle, independent of the number of admin sessions.
            if self.active >= 2 or len(self.requests) >= 30 or sum(now-t < 60 for t in self.requests) >= 5:
                raise GatewayError(429, "The demo AI request limit is reached. Use local reports or try later.")
            self.requests.append(now)
            self.active += 1
        try:
            answer = self.requester(key, value, "Classify only generic fictional school report keywords. Return exactly one of attendance, fees, weekly, queue, greeting, unsupported. Attendance covers registers and absences. Fees covers balances and receipts. Weekly covers briefings. Queue covers admissions, results and office tasks. Do not perform actions.")
            intent = answer.lower().strip(" .\"\x60\n\t")
            return {"intent": intent if intent in TASKS else "unsupported", "model": MODEL}
        finally:
            with self.lock:
                self.active -= 1

gateway = JarvisGateway()
