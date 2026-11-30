"""One-time authorization for apps that use OAuth (currently TickTick).

The flow runs entirely on your computer: your browser opens TickTick's own
login page, TickTick sends a one-time code back to a tiny local web server
on 127.0.0.1, and the resulting token is saved in your local .env file.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional

from organizers_connector import USER_AGENT
from organizers_connector.adapters.base import AdapterError

TICKTICK_AUTHORIZE = "https://ticktick.com/oauth/authorize"
TICKTICK_TOKEN = "https://ticktick.com/oauth/token"
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"
SCOPE = "tasks:read tasks:write"


def save_to_env(key: str, value: str, path: Optional[Path] = None) -> None:
    """Set KEY=value in the local .env file, keeping the other lines."""
    if path is None:
        from organizers_connector import default_env_path
        path = default_env_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [l for l in lines if not l.strip().startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)  # readable only by you


def _wait_for_code(expected_state: str) -> str:
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["code"] = (query.get("code") or [None])[0]
            result["state"] = (query.get("state") or [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<p>Done. You can close this tab and go back to the Terminal.</p>")

        def log_message(self, *args):  # keep the Terminal quiet
            pass

    with http.server.HTTPServer(("127.0.0.1", REDIRECT_PORT), Handler) as server:
        server.timeout = 300
        server.handle_request()

    if result.get("state") != expected_state:
        raise AdapterError("Authorization failed: unexpected response (state mismatch).")
    if not result.get("code"):
        raise AdapterError("Authorization was cancelled or denied.")
    return result["code"]


def authorize_ticktick(client_id: Optional[str] = None, client_secret: Optional[str] = None) -> None:
    client_id = client_id or os.environ.get("TICKTICK_CLIENT_ID")
    client_secret = client_secret or os.environ.get("TICKTICK_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise AdapterError("Add TICKTICK_CLIENT_ID and TICKTICK_CLIENT_SECRET to your .env first "
                           "(see the README).")

    state = secrets.token_urlsafe(16)
    url = TICKTICK_AUTHORIZE + "?" + urllib.parse.urlencode({
        "client_id": client_id, "scope": SCOPE, "state": state,
        "redirect_uri": REDIRECT_URI, "response_type": "code",
    })
    print("Opening TickTick in your browser. Log in and click Allow.")
    print(f"If the browser does not open, visit:\n{url}\n")
    webbrowser.open(url)
    print("Waiting for TickTick (up to 5 minutes). Press Ctrl+C to cancel.")
    try:
        code = _wait_for_code(state)
    except KeyboardInterrupt:
        raise AdapterError("Authorization cancelled.") from None

    data = urllib.parse.urlencode({
        "code": code, "grant_type": "authorization_code",
        "scope": SCOPE, "redirect_uri": REDIRECT_URI,
    }).encode()
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(TICKTICK_TOKEN, data=data, method="POST", headers={
        "Authorization": f"Basic {basic}",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            token = json.loads(resp.read()).get("access_token")
    except urllib.error.HTTPError as e:
        raise AdapterError(f"TickTick refused the authorization ({e.code}). "
                           "Check client ID, secret and redirect URI.") from e
    if not token:
        raise AdapterError("TickTick did not return a token.")
    save_to_env("TICKTICK_TOKEN", token)
    print("TickTick connected. The token is saved in your local .env file.")


# --- Any.do (official MCP server, OAuth 2.1 with PKCE) -----------------------

ANYDO_MCP_URL = "https://mcp.any.do/mcp"
ANYDO_METADATA = "https://mcp.any.do/.well-known/oauth-authorization-server"
ANYDO_SCOPE = "access_anydo_data update_anydo_data"


def _http_json(url: str, data: Optional[dict] = None, form: bool = False) -> dict:
    if data is None:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        req.add_header("User-Agent", USER_AGENT)
    elif form:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded",
                                              "Accept": "application/json"})
        req.add_header("User-Agent", USER_AGENT)
    else:
        req = urllib.request.Request(url, data=json.dumps(data).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Accept": "application/json"})
        req.add_header("User-Agent", USER_AGENT)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise AdapterError(f"Any.do authorization error {e.code}: "
                           f"{e.read().decode(errors='replace')[:300]}") from e
    except urllib.error.URLError as e:
        raise AdapterError(f"Cannot reach Any.do: {e.reason}") from e


def _save_anydo_tokens(tokens: dict) -> None:
    if not tokens.get("access_token"):
        raise AdapterError("Any.do did not return a token.")
    save_to_env("ANYDO_TOKEN", tokens["access_token"])
    os.environ["ANYDO_TOKEN"] = tokens["access_token"]
    if tokens.get("refresh_token"):
        save_to_env("ANYDO_REFRESH_TOKEN", tokens["refresh_token"])
        os.environ["ANYDO_REFRESH_TOKEN"] = tokens["refresh_token"]


def authorize_anydo() -> None:
    meta = _http_json(ANYDO_METADATA)

    # Register this copy of organizers-connector as a public client (no secret).
    client_id = os.environ.get("ANYDO_CLIENT_ID")
    if not client_id:
        reg = _http_json(meta["registration_endpoint"], {
            "client_name": "organizers-connector",
            "redirect_uris": [REDIRECT_URI],
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "scope": ANYDO_SCOPE,
        })
        client_id = reg["client_id"]
        save_to_env("ANYDO_CLIENT_ID", client_id)
        os.environ["ANYDO_CLIENT_ID"] = client_id

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    url = meta["authorization_endpoint"] + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT_URI,
        "scope": ANYDO_SCOPE, "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "resource": ANYDO_MCP_URL,
    })
    print("Opening Any.do in your browser. Log in and approve access.")
    print(f"If the browser does not open, visit:\n{url}\n")
    webbrowser.open(url)
    print("Waiting for Any.do (up to 5 minutes). Press Ctrl+C to cancel.")
    try:
        code = _wait_for_code(state)
    except KeyboardInterrupt:
        raise AdapterError("Authorization cancelled.") from None

    tokens = _http_json(meta["token_endpoint"], {
        "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI,
        "client_id": client_id, "code_verifier": verifier, "resource": ANYDO_MCP_URL,
    }, form=True)
    _save_anydo_tokens(tokens)
    print("Any.do connected. The token is saved in your local .env file.")


def _refresh_anydo() -> None:
    refresh, client_id = os.environ.get("ANYDO_REFRESH_TOKEN"), os.environ.get("ANYDO_CLIENT_ID")
    if not refresh or not client_id:
        raise AdapterError("Any.do session expired: run 'python3 -m organizers_connector auth anydo'.")
    meta = _http_json(ANYDO_METADATA)
    _save_anydo_tokens(_http_json(meta["token_endpoint"], {
        "grant_type": "refresh_token", "refresh_token": refresh,
        "client_id": client_id, "resource": ANYDO_MCP_URL,
    }, form=True))


class _RefreshingClient:
    """MCP client that renews the Any.do token once if it has expired."""

    def __init__(self):
        from organizers_connector.mcp_client import MCPClient
        self._client = MCPClient(ANYDO_MCP_URL, lambda: os.environ["ANYDO_TOKEN"])

    def call_tool(self, name, arguments):
        from organizers_connector.mcp_client import Unauthorized
        try:
            return self._client.call_tool(name, arguments)
        except Unauthorized:
            _refresh_anydo()
            self._client.connect()
            return self._client.call_tool(name, arguments)


def anydo_client() -> _RefreshingClient:
    return _RefreshingClient()


# --- Microsoft To Do (device code flow: no local web server needed) ----------

MS_AUTHORITY = "https://login.microsoftonline.com/common/oauth2/v2.0"
MS_SCOPE = "Tasks.ReadWrite offline_access"


def authorize_microsoft() -> None:
    import time
    from organizers_connector.http import HTTPError, request_json
    client_id = os.environ.get("MSTODO_CLIENT_ID")
    if not client_id:
        raise AdapterError("Add MSTODO_CLIENT_ID to your .env first (see the README).")
    dc = request_json("POST", f"{MS_AUTHORITY}/devicecode",
                      form={"client_id": client_id, "scope": MS_SCOPE}, service="Microsoft")
    print(dc.get("message") or f"Open {dc['verification_uri']} and enter the code {dc['user_code']}")
    webbrowser.open(dc["verification_uri"])
    deadline = time.time() + int(dc.get("expires_in", 900))
    interval = int(dc.get("interval", 5))
    while time.time() < deadline:
        time.sleep(interval)
        try:
            tokens = request_json("POST", f"{MS_AUTHORITY}/token", form={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id, "device_code": dc["device_code"]}, service="Microsoft")
        except HTTPError as e:
            if "authorization_pending" in str(e):
                continue
            if "slow_down" in str(e):
                interval += 5
                continue
            raise
        save_to_env("MSTODO_TOKEN", tokens["access_token"])
        if tokens.get("refresh_token"):
            save_to_env("MSTODO_REFRESH_TOKEN", tokens["refresh_token"])
        print("Microsoft To Do connected. The token is saved in your local .env file.")
        return
    raise AdapterError("The code expired before sign-in was completed. Run the command again.")


def microsoft_session():
    from organizers_connector.http import OAuthSession, request_json

    def refresh(rt: str) -> dict:
        return request_json("POST", f"{MS_AUTHORITY}/token", service="Microsoft", form={
            "grant_type": "refresh_token", "refresh_token": rt, "scope": MS_SCOPE,
            "client_id": os.environ.get("MSTODO_CLIENT_ID", "")})
    return OAuthSession("MSTODO", "Microsoft To Do", refresh)


# --- Google Tasks (desktop-app OAuth with PKCE) ------------------------------

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPE = "https://www.googleapis.com/auth/tasks"
GOOGLE_REDIRECT = f"http://127.0.0.1:{REDIRECT_PORT}"


def authorize_google() -> None:
    from organizers_connector.http import request_json
    cid, secret = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not cid or not secret:
        raise AdapterError("Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to your .env first "
                           "(see the README).")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    url = GOOGLE_AUTH + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": GOOGLE_REDIRECT, "response_type": "code",
        "scope": GOOGLE_SCOPE, "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    print("Opening Google in your browser. Choose your account and allow access.")
    print(f"If the browser does not open, visit:\n{url}\n")
    webbrowser.open(url)
    print("Waiting for Google (up to 5 minutes). Press Ctrl+C to cancel.")
    try:
        code = _wait_for_code(state)
    except KeyboardInterrupt:
        raise AdapterError("Authorization cancelled.") from None
    tokens = request_json("POST", GOOGLE_TOKEN, service="Google", form={
        "code": code, "client_id": cid, "client_secret": secret, "redirect_uri": GOOGLE_REDIRECT,
        "grant_type": "authorization_code", "code_verifier": verifier})
    save_to_env("GOOGLE_TOKEN", tokens["access_token"])
    if tokens.get("refresh_token"):
        save_to_env("GOOGLE_REFRESH_TOKEN", tokens["refresh_token"])
    print("Google Tasks connected. The token is saved in your local .env file.")


def google_session():
    from organizers_connector.http import OAuthSession, request_json

    def refresh(rt: str) -> dict:
        return request_json("POST", GOOGLE_TOKEN, service="Google", form={
            "grant_type": "refresh_token", "refresh_token": rt,
            "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
            "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", "")})
    return OAuthSession("GOOGLE", "Google Tasks", refresh)
