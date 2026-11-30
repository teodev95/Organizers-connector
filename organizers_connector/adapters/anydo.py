from __future__ import annotations

import os
import re
import secrets
from typing import Any, Callable, Dict, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

MCP_URL = "https://mcp.any.do/mcp"


def _unwrap(result: Any) -> Any:
    """Any.do may wrap tool results as {"message": ..., "data": ...}."""
    while isinstance(result, dict) and "data" in result and "items" not in result:
        result = result["data"]
    return result


class AnyDoAdapter(Adapter):
    """Adapter for Any.do, through Any.do's official MCP server.

    Any.do has no public REST API; its MCP server is the supported way for
    code to reach a user's tasks. Limitation: the server does not let code
    complete a task directly (changes go through a preview the user confirms
    in an AI client), so `complete_task` is not available for Any.do.
    """

    name = "anydo"

    def __init__(self, client: Optional[Any] = None,
                 default_list: Optional[str] = None):
        if client is None:
            if not os.environ.get("ANYDO_TOKEN"):
                raise AdapterError("Missing Any.do token: run "
                                   "'python3 -m organizers_connector auth anydo'.")
            from organizers_connector.auth import anydo_client
            client = anydo_client()
        self._client = client
        self.default_list = default_list or os.environ.get("ANYDO_DEFAULT_LIST")

    @staticmethod
    def _to_task(item: Dict[str, Any]) -> Task:
        when = item.get("datetime") or item.get("date")
        return Task(
            source="anydo",
            id=str(item["task_id"]),
            title=item.get("title", ""),
            due=when[:10] if when else None,
            completed=item.get("status", "unchecked") != "unchecked",
        )

    def list_tasks(self) -> List[Task]:
        tasks: List[Task] = []
        cursor = None
        while True:
            args: Dict[str, Any] = {"limit": 100}
            if cursor:
                args["cursor"] = cursor
            page = _unwrap(self._client.call_tool("get_tasks", args)) or {}
            if isinstance(page, list):  # unpaged list of tasks
                page = {"items": page}
            for item in page.get("items", []):
                task = self._to_task(item)
                if not task.completed:
                    tasks.append(task)
            cursor = page.get("next_cursor")
            if not cursor:
                return tasks

    def _list_id(self) -> str:
        lists = _unwrap(self._client.call_tool("get_lists", {})) or []
        if not lists:
            raise AdapterError("No Any.do lists found.")
        if self.default_list:
            for lst in lists:
                if self.default_list in (lst.get("list_id"), lst.get("title")):
                    return lst["list_id"]
            raise AdapterError(f"Any.do list '{self.default_list}' not found.")
        return lists[0]["list_id"]

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        task: Dict[str, Any] = {
            "task_id": secrets.token_urlsafe(18),
            "list_id": self._list_id(),
            "title": title,
            "status": "unchecked",
        }
        if due:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                raise AdapterError("For Any.do, give the due date as YYYY-MM-DD, e.g. 2026-12-15.")
            task["datetime"] = f"{due}T09:00:00"  # 9:00 in your Any.do time zone
        created = _unwrap(self._client.call_tool("create_personal_tasks", {"tasks": [task]}))
        item = created[0] if isinstance(created, list) and created else task
        return self._to_task(item)

    def complete_task(self, task_id: str) -> None:
        raise AdapterError("Any.do does not allow completing tasks from code yet: "
                           "complete it in the Any.do app.")
