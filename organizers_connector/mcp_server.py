"""organizers-connector as a local MCP server (stdio transport).

Lets an AI client such as the Claude desktop app see and manage the tasks
of every connected app through one connector. It runs on your computer,
started by the client; it opens no network port.

Run:  python3 -m organizers_connector.mcp_server
"""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional

from organizers_connector import __version__
from organizers_connector.adapters import ADAPTERS, AdapterError
from organizers_connector.cli import load_env_file

APPS = sorted(ADAPTERS)

TOOLS = [
    {
        "name": "list_apps",
        "description": "List the task apps organizers-connector supports and whether each is connected.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_tasks",
        "description": ("List open (not completed) tasks from the connected task apps, sorted by due date. "
                        "Each task has a 'ref' (app:id) used to complete it."),
        "inputSchema": {"type": "object", "properties": {
            "apps": {"type": "array", "items": {"type": "string", "enum": APPS},
                     "description": "Only these apps. Omit for all connected apps."},
        }},
    },
    {
        "name": "add_task",
        "description": ("Add a task to one or more apps at once, e.g. the same task to both todoist and "
                        "ticktick. Due date as YYYY-MM-DD."),
        "inputSchema": {"type": "object", "required": ["title", "apps"], "properties": {
            "title": {"type": "string"},
            "apps": {"type": "array", "items": {"type": "string", "enum": APPS}, "minItems": 1},
            "due": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        }},
    },
    {
        "name": "complete_task",
        "description": "Mark a task as completed, using its 'ref' from list_tasks (for example todoist:123).",
        "inputSchema": {"type": "object", "required": ["ref"], "properties": {
            "ref": {"type": "string"},
        }},
    },
]


def _adapter(name: str):
    if name not in ADAPTERS:
        raise AdapterError(f"Unknown app '{name}'. Supported: {', '.join(APPS)}.")
    return ADAPTERS[name]()


def _list_apps(_: Dict[str, Any]) -> Any:
    status = {}
    for name in APPS:
        try:
            _adapter(name)
            status[name] = "connected"
        except AdapterError as e:
            status[name] = f"not connected: {e}"
    return status


def _list_tasks(args: Dict[str, Any]) -> Any:
    tasks, errors = [], {}
    for name in args.get("apps") or APPS:
        try:
            tasks += _adapter(name).list_tasks()
        except AdapterError as e:
            if args.get("apps"):  # report only apps the caller asked for explicitly
                errors[name] = str(e)
        except Exception as e:  # one app failing must not hide the others
            errors[name] = str(e)
    tasks.sort(key=lambda t: (t.due is None, t.due or "", t.title.lower()))
    result: Dict[str, Any] = {"tasks": [{"ref": t.ref, "app": t.source, "title": t.title, "due": t.due}
                                        for t in tasks]}
    if errors:
        result["errors"] = errors
    return result


def _add_task(args: Dict[str, Any]) -> Any:
    added, errors = [], {}
    for name in args["apps"]:
        try:
            t = _adapter(name).add_task(args["title"], args.get("due"))
            added.append({"ref": t.ref, "app": name})
        except Exception as e:
            errors[name] = str(e)
    return {"added": added, **({"errors": errors} if errors else {})}


def _complete_task(args: Dict[str, Any]) -> Any:
    source, sep, task_id = args["ref"].partition(":")
    if not sep or not task_id:
        raise AdapterError("Use a ref of the form app:id, as returned by list_tasks.")
    _adapter(source).complete_task(task_id)
    return {"completed": args["ref"]}


HANDLERS = {"list_apps": _list_apps, "list_tasks": _list_tasks,
            "add_task": _add_task, "complete_task": _complete_task}


def handle(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Handle one JSON-RPC message; return the response, or None for notifications."""
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None  # notification (e.g. notifications/initialized)

    def ok(result: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
        return ok({"protocolVersion": version,
                   "capabilities": {"tools": {}},
                   "serverInfo": {"name": "organizers-connector", "version": __version__}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        params = msg.get("params") or {}
        handler = HANDLERS.get(params.get("name"))
        if handler is None:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"Unknown tool {params.get('name')}"}}
        try:
            data = handler(params.get("arguments") or {})
            return ok({"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                       "structuredContent": data})
        except Exception as e:
            return ok({"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    load_env_file()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line))
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
