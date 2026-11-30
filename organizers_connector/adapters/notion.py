from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.http import request_json
from organizers_connector.models import Task

API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


class NotionAdapter(Adapter):
    """Adapter for a Notion database used as a task list.

    The database needs three properties (names configurable in .env):
    a title (default "Name"), a checkbox (default "Done") and a date
    (default "Due").
    """

    name = "notion"

    def __init__(self, call: Optional[Callable[..., Any]] = None):
        self.token = os.environ.get("NOTION_TOKEN")
        self.database = os.environ.get("NOTION_TASKS_DATABASE")
        if call is None and (not self.token or not self.database):
            raise AdapterError("Set NOTION_TOKEN and NOTION_TASKS_DATABASE in your .env (see the README).")
        self.p_title = os.environ.get("NOTION_TITLE_PROPERTY", "Name")
        self.p_done = os.environ.get("NOTION_DONE_PROPERTY", "Done")
        self.p_due = os.environ.get("NOTION_DUE_PROPERTY", "Due")
        self._call = call or self._http

    def _http(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Any:
        return request_json(method, API + path, token=self.token, body=body,
                            headers={"Notion-Version": NOTION_VERSION}, service="Notion")

    def _to_task(self, page: Dict[str, Any]) -> Task:
        props = page.get("properties", {})
        title = "".join(t.get("plain_text", "") for t in props.get(self.p_title, {}).get("title", []))
        due = (props.get(self.p_due, {}).get("date") or {}).get("start")
        return Task(source="notion", id=page["id"], title=title,
                    due=due[:10] if due else None,
                    completed=bool(props.get(self.p_done, {}).get("checkbox")))

    def list_tasks(self) -> List[Task]:
        tasks, cursor = [], None
        while True:
            body: Dict[str, Any] = {"page_size": 100,
                                    "filter": {"property": self.p_done, "checkbox": {"equals": False}}}
            if cursor:
                body["start_cursor"] = cursor
            res = self._call("POST", f"/databases/{self.database}/query", body) or {}
            tasks += [self._to_task(p) for p in res.get("results", [])]
            if not res.get("has_more"):
                return tasks
            cursor = res.get("next_cursor")

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        props: Dict[str, Any] = {self.p_title: {"title": [{"text": {"content": title}}]}}
        if due:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                raise AdapterError("For Notion, give the due date as YYYY-MM-DD.")
            props[self.p_due] = {"date": {"start": due}}
        page = self._call("POST", "/pages", {"parent": {"database_id": self.database},
                                             "properties": props})
        return self._to_task(page)

    def complete_task(self, task_id: str) -> None:
        self._call("PATCH", f"/pages/{task_id}", {"properties": {self.p_done: {"checkbox": True}}})
