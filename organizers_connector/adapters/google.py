from __future__ import annotations

import re
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

API = "https://tasks.googleapis.com/tasks/v1"


class GoogleTasksAdapter(Adapter):
    """Adapter for Google Tasks, through the official Google Tasks API.

    Task IDs have the form 'listId/taskId'.
    """

    name = "google"

    def __init__(self, call: Optional[Callable[..., Any]] = None):
        if call is None:
            from organizers_connector.auth import google_session
            call = google_session().call
        self._call = call

    def _paged(self, url: str) -> List[Dict[str, Any]]:
        items, token = [], None
        while True:
            sep = "&" if "?" in url else "?"
            res = self._call("GET", url + (f"{sep}pageToken={urllib.parse.quote(token)}" if token else "")) or {}
            items += res.get("items", [])
            token = res.get("nextPageToken")
            if not token:
                return items

    @staticmethod
    def _to_task(list_id: str, item: Dict[str, Any]) -> Task:
        due = item.get("due")
        return Task(source="google", id=f"{list_id}/{item['id']}", title=item.get("title", ""),
                    due=due[:10] if due else None, completed=item.get("status") == "completed")

    def list_tasks(self) -> List[Task]:
        tasks = []
        for lst in self._paged(f"{API}/users/@me/lists?maxResults=100"):
            for t in self._paged(f"{API}/lists/{lst['id']}/tasks?showCompleted=false&maxResults=100"):
                if t.get("title"):
                    tasks.append(self._to_task(lst["id"], t))
        return tasks

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        body: Dict[str, Any] = {"title": title}
        if due:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                raise AdapterError("For Google Tasks, give the due date as YYYY-MM-DD.")
            body["due"] = f"{due}T00:00:00.000Z"  # Google Tasks stores dates only
        item = self._call("POST", f"{API}/lists/@default/tasks", body)
        return self._to_task("@default", item)

    def complete_task(self, task_id: str) -> None:
        list_id, sep, tid = task_id.partition("/")
        if not sep:
            raise AdapterError("Google Tasks IDs have the form listId/taskId.")
        self._call("PATCH", f"{API}/lists/{list_id}/tasks/{tid}", {"status": "completed"})
