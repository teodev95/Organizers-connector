"""One-time authorization for apps that use OAuth (currently TickTick).

The flow runs entirely on your computer: your browser opens TickTick's own
login page, TickTick sends a one-time code back to a tiny local web server
on 127.0.0.1, and the resulting token is saved in your local .env file.
"""
from __future__ import annotations

import base64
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

from organizers_connector.adapters.base import AdapterError

TICKTICK_AUTHORIZE = "https://ticktick.com/oauth/authorize"
TICKTICK_TOKEN = "https://ticktick.com/oauth/token"
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"
SCOPE = "tasks:read tasks:write"


def save_to_env(key: str, value: str, path: Path = Path(".env")) -> None:
    """Set KEY=value in the local .env file, keeping the other lines."""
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
