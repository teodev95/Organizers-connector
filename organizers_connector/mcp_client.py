"""Minimal client for remote MCP servers (Streamable HTTP transport).

Some apps, such as Any.do, expose their data only through an MCP server.
This module speaks just enough of the protocol to call a server's tools:
initialize the session, then send `tools/call` requests.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

from organizers_connector import USER_AGENT
from organizers_connector.adapters.base import AdapterError

PROTOCOL_VERSION = "2025-06-18"


class Unauthorized(AdapterError):
    """The server rejected the access token (HTTP 401)."""


def _parse_body(raw: bytes, content_type: str) -> Dict[str, Any]:
    text = raw.decode("utf-8", errors="replace")
    if "text/event-stream" in content_type:
        # Server-sent events: the JSON-RPC response is in a "data:" line.
        for line in text.splitlines():
            if line.startswith("data:"):
                payload = json.loads(line[5:].strip())
                if "result" in payload or "error" in payload:
                    return payload
        raise AdapterError("Empty response from MCP server.")
    return json.loads(text) if text.strip() else {}


class MCPClient:
    def __init__(self, url: str, token_provider: Callable[[], str]):
        self.url = url
        self._token = token_provider
        self._session_id: Optional[str] = None
        self._next_id = 1

    def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._token()}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "User-Agent": USER_AGENT,
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(),
                                     method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                self._session_id = resp.headers.get("Mcp-Session-Id") or self._session_id
                return _parse_body(resp.read(), resp.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise Unauthorized("Access token rejected.") from e
            raise AdapterError(f"MCP server error {e.code}: {e.read().decode(errors='replace')[:300]}") from e
        except urllib.error.URLError as e:
            raise AdapterError(f"Cannot reach {self.url}: {e.reason}") from e

    def _rpc(self, method: str, params: Dict[str, Any]) -> Any:
        msg = {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params}
        self._next_id += 1
        reply = self._post(msg)
        if "error" in reply:
            raise AdapterError(f"MCP error: {reply['error'].get('message', reply['error'])}")
        return reply.get("result")

    def connect(self) -> None:
        self._session_id = None
        self._rpc("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "organizers-connector", "version": "0.1.0"},
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Call a tool and return its result decoded from JSON when possible."""
        if self._session_id is None:
            self.connect()
        result = self._rpc("tools/call", {"name": name, "arguments": arguments}) or {}
        if result.get("isError"):
            texts = [c.get("text", "") for c in result.get("content", [])]
            raise AdapterError(f"{name} failed: {' '.join(texts)[:300]}")
        if "structuredContent" in result:
            sc = result["structuredContent"]
            # Some servers wrap list results as {"result": [...]}.
            return sc["result"] if isinstance(sc, dict) and set(sc) == {"result"} else sc
        text = "".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        try:
            return json.loads(text)
        except ValueError:
            return text
