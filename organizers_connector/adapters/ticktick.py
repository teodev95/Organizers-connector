from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

API_BASE = "https://api.ticktick.com/open/v1"
INBOX = "inbox"

Transport = Callable[[str, str, Optional[Dict[str, Any]], Dict[str, str]], Any]


def _urllib_transport(method: str, url: str, body: Optional[Dict[str, Any]],
                      headers: Dict[str, str]) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AdapterError("TickTick token expired or invalid: run "
                               "'python3 -m organizers_connector auth ticktick' again.") from e
        raise AdapterError(f"TickTick API error {e.code}: {e.read().decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise AdapterError(f"Cannot reach TickTick: {e.reason}") from e
    return json.loads(raw) if raw else None


class TickTickAdapter(Adapter):
    """Adapter for the official TickTick Open API.

    TickTick needs both the list (project) ID and the task ID to act on a
    task, so task IDs here have the form 'projectId/taskId'.
    """

    name = "ticktick"

    def __init__(self, token: Optional[str] = None, transport: Transport = _urllib_transport):
        self.token = token or os.environ.get("TICKTICK_TOKEN")
        if not self.token:
            raise AdapterError("Missing TickTick token: run "
                               "'python3 -m organizers_connector auth ticktick'.")
        self._transport = transport

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        return self._transport(method, API_BASE + path, body, headers)

    @staticmethod
    def _to_task(item: Dict[str, Any]) -> Task:
        due = item.get("dueDate")
        return Task(
            source="ticktick",
            id=f"{item.get('projectId', INBOX)}/{item['id']}",
            title=item.get("title", ""),
            due=due[:10] if due else None,
            completed=item.get("status", 0) != 0,
        )

    def list_tasks(self) -> List[Task]:
        project_ids = [INBOX] + [p["id"] for p in (self._request("GET", "/project") or [])
                                 if not p.get("closed")]
        tasks: List[Task] = []
        for pid in project_ids:
            data = self._request("GET", f"/project/{urllib.parse.quote(pid)}/data") or {}
            for item in data.get("tasks", []):
                item.setdefault("projectId", pid)
                task = self._to_task(item)
                if not task.completed:
                    tasks.append(task)
        return tasks

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        body: Dict[str, Any] = {"title": title}
        if due:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                raise AdapterError("For TickTick, give the due date as YYYY-MM-DD, e.g. 2026-12-15.")
            body["dueDate"] = f"{due}T00:00:00+0000"
            body["isAllDay"] = True
        return self._to_task(self._request("POST", "/task", body))

    def complete_task(self, task_id: str) -> None:
        project_id, sep, tid = task_id.partition("/")
        if not sep or not tid:
            raise AdapterError("TickTick task IDs have the form projectId/taskId.")
        self._request("POST", f"/project/{urllib.parse.quote(project_id)}"
                              f"/task/{urllib.parse.quote(tid)}/complete")
