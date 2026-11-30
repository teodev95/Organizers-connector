from __future__ import annotations

import re
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

GRAPH = "https://graph.microsoft.com/v1.0/me/todo"


class MicrosoftToDoAdapter(Adapter):
    """Adapter for Microsoft To Do, through the official Microsoft Graph API.

    Task IDs have the form 'listId/taskId'.
    """

    name = "microsoft"

    def __init__(self, call: Optional[Callable[..., Any]] = None):
        if call is None:
            from organizers_connector.auth import microsoft_session
            call = microsoft_session().call
        self._call = call

    def _lists(self) -> List[Dict[str, Any]]:
        lists, url = [], f"{GRAPH}/lists"
        while url:
            res = self._call("GET", url) or {}
            lists += res.get("value", [])
            url = res.get("@odata.nextLink")
        return lists

    @staticmethod
    def _to_task(list_id: str, item: Dict[str, Any]) -> Task:
        due = (item.get("dueDateTime") or {}).get("dateTime")
        return Task(source="microsoft", id=f"{list_id}/{item['id']}", title=item.get("title", ""),
                    due=due[:10] if due else None, completed=item.get("status") == "completed")

    def list_tasks(self) -> List[Task]:
        tasks = []
        flt = urllib.parse.quote("status ne 'completed'")
        for lst in self._lists():
            url = f"{GRAPH}/lists/{lst['id']}/tasks?$filter={flt}"
            while url:
                res = self._call("GET", url) or {}
                tasks += [self._to_task(lst["id"], t) for t in res.get("value", [])]
                url = res.get("@odata.nextLink")
        return tasks

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        lists = self._lists()
        default = next((l for l in lists if l.get("wellknownListName") == "defaultList"),
                       lists[0] if lists else None)
        if not default:
            raise AdapterError("No Microsoft To Do lists found.")
        body: Dict[str, Any] = {"title": title}
        if due:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                raise AdapterError("For Microsoft To Do, give the due date as YYYY-MM-DD.")
            body["dueDateTime"] = {"dateTime": f"{due}T00:00:00", "timeZone": "UTC"}
        return self._to_task(default["id"], self._call("POST", f"{GRAPH}/lists/{default['id']}/tasks", body))

    def complete_task(self, task_id: str) -> None:
        list_id, sep, tid = task_id.partition("/")
        if not sep:
            raise AdapterError("Microsoft To Do task IDs have the form listId/taskId.")
        self._call("PATCH", f"{GRAPH}/lists/{list_id}/tasks/{tid}", {"status": "completed"})
