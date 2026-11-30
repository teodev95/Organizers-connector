from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

API_BASE = "https://api.todoist.com/api/v1"

# A function that performs an HTTP request and returns the decoded JSON.
# Replaceable in tests so no real network call is made.
Transport = Callable[[str, str, Optional[Dict[str, Any]], Dict[str, str]], Any]


def _urllib_transport(method: str, url: str, body: Optional[Dict[str, Any]],
                      headers: Dict[str, str]) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise AdapterError(f"Todoist API error {e.code}: {e.read().decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise AdapterError(f"Cannot reach Todoist: {e.reason}") from e
    return json.loads(raw) if raw else None


class TodoistAdapter(Adapter):
    name = "todoist"

    def __init__(self, token: Optional[str] = None, transport: Transport = _urllib_transport):
        self.token = token or os.environ.get("TODOIST_TOKEN")
        if not self.token:
            raise AdapterError("Missing Todoist token: set the TODOIST_TOKEN environment variable.")
        self._transport = transport

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        return self._transport(method, API_BASE + path, body, headers)

    @staticmethod
    def _to_task(item: Dict[str, Any]) -> Task:
        due = item.get("due") or {}
        due_date = due.get("date")
        if due_date:
            due_date = due_date[:10]  # keep YYYY-MM-DD even when a time is set
        return Task(
            source="todoist",
            id=str(item["id"]),
            title=item.get("content", ""),
            due=due_date,
            completed=bool(item.get("checked", False)),
        )

    def list_tasks(self) -> List[Task]:
        tasks: List[Task] = []
        cursor: Optional[str] = None
        while True:  # the API is paginated with a cursor
            query = {"limit": 200}
            if cursor:
                query["cursor"] = cursor
            page = self._request("GET", "/tasks?" + urllib.parse.urlencode(query))
            for item in page.get("results", []):
                tasks.append(self._to_task(item))
            cursor = page.get("next_cursor")
            if not cursor:
                return tasks

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        body: Dict[str, Any] = {"content": title}
        if due:
            body["due_string"] = due  # natural language, e.g. "tomorrow"
        return self._to_task(self._request("POST", "/tasks", body))

    def complete_task(self, task_id: str) -> None:
        self._request("POST", f"/tasks/{urllib.parse.quote(task_id)}/close")
