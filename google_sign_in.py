import base64
import hashlib
import json
import os
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlencode, urlsplit

CALLBACK_PATH = "/auth/google/callback"
LOCAL_CALLBACKS = tuple(
    f"http://{host}:4173{CALLBACK_PATH}" for host in ("127.0.0.1", "localhost")
)
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


@dataclass(frozen=True)
class GoogleClient:
    client_id: str
    client_secret: str
    redirect_uri: str

    @property
    def callback_host(self):
        return urlsplit(self.redirect_uri).netloc


@dataclass(frozen=True)
class GoogleFlow:
    state: str
    nonce: str
    verifier: str
    expires_at: float


def load_client(directory: Path):
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    override = os.environ.get("GOOGLE_REDIRECT_URI")
    redirect_uri = override or LOCAL_CALLBACKS[0]
    if not client_id and not client_secret:
        try:
            web = json.loads((directory / "google-oauth-client.json").read_text("utf-8"))["web"]
            client_id, client_secret = web["client_id"], web["client_secret"]
            if not override:
                redirect_uri = next(
                    (uri for uri in web.get("redirect_uris", []) if uri in LOCAL_CALLBACKS),
                    None,
                )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
    if not all(isinstance(value, str) and value.strip() for value in (client_id, client_secret)):
        return None
    if redirect_uri not in LOCAL_CALLBACKS:
        return None
    return GoogleClient(client_id.strip(), client_secret.strip(), redirect_uri)


def begin_flow(client, expires_at):
    flow = GoogleFlow(token_urlsafe(32), token_urlsafe(32), token_urlsafe(48), expires_at)
    digest = hashlib.sha256(flow.verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    query = urlencode({
        "client_id": client.client_id,
        "redirect_uri": client.redirect_uri,
        "response_type": "code",
        "scope": "openid",
        "state": flow.state,
        "nonce": flow.nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    return flow, f"{AUTHORIZE_URL}?{query}"


def verify_callback(client, flow, code):
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token
    import requests

    try:
        with requests.Session() as session:
            response = session.post(TOKEN_URL, data={
                "grant_type": "authorization_code",
                "client_id": client.client_id,
                "client_secret": client.client_secret,
                "redirect_uri": client.redirect_uri,
                "code_verifier": flow.verifier,
                "code": code,
            }, timeout=10, allow_redirects=False)
            if response.status_code != 200:
                return False
            id_token = response.json()["id_token"]
            claims = verify_oauth2_token(
                id_token, partial(Request(session=session), timeout=10), audience=client.client_id,
            )
    except (GoogleAuthError, requests.RequestException, ValueError, KeyError, TypeError):
        return False
    return claims.get("nonce") == flow.nonce and bool(claims.get("sub"))
