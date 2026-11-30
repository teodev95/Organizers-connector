"""Small JSON-over-HTTP helper shared by the adapters, with token refresh."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional

from organizers_connector import USER_AGENT
from organizers_connector.adapters.base import AdapterError


class HTTPError(AdapterError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def request_json(method: str, url: str, *, token: Optional[str] = None,
                 body: Optional[Dict[str, Any]] = None, form: Optional[Dict[str, str]] = None,
                 headers: Optional[Dict[str, str]] = None, service: str = "service") -> Any:
    h = {"Accept": "application/json", "User-Agent": USER_AGENT}
    data = None
    if token:
        h["Authorization"] = f"Bearer {token}"
    if body is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    elif form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
        data = urllib.parse.urlencode(form).encode()
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise HTTPError(e.code, f"{service} error {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise AdapterError(f"Cannot reach {service}: {e.reason}") from e
    return json.loads(raw) if raw else None


class OAuthSession:
    """Calls an API with a stored access token, renewing it once on HTTP 401.

    Tokens live in environment variables loaded from your local .env:
    <PREFIX>_TOKEN and <PREFIX>_REFRESH_TOKEN.
    """

    def __init__(self, prefix: str, service: str,
                 refresh: Callable[[str], Dict[str, Any]]):
        self.prefix, self.service, self._refresh = prefix, service, refresh
        if not os.environ.get(f"{prefix}_TOKEN"):
            raise AdapterError(f"{service} is not connected yet: run "
                               f"'python3 -m organizers_connector auth {service.lower().split()[0]}'.")

    def _renew(self) -> None:
        from organizers_connector.auth import save_to_env
        refresh_token = os.environ.get(f"{self.prefix}_REFRESH_TOKEN")
        if not refresh_token:
            raise AdapterError(f"{self.service} session expired: run the auth command again.")
        tokens = self._refresh(refresh_token)
        for key, field in (("TOKEN", "access_token"), ("REFRESH_TOKEN", "refresh_token")):
            if tokens.get(field):
                save_to_env(f"{self.prefix}_{key}", tokens[field])
                os.environ[f"{self.prefix}_{key}"] = tokens[field]

    def call(self, method: str, url: str, body: Optional[Dict[str, Any]] = None) -> Any:
        try:
            return request_json(method, url, token=os.environ[f"{self.prefix}_TOKEN"],
                                body=body, service=self.service)
        except HTTPError as e:
            if e.status != 401:
                raise
            self._renew()
            return request_json(method, url, token=os.environ[f"{self.prefix}_TOKEN"],
                                body=body, service=self.service)
