from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from organizers_connector.adapters import ADAPTERS, AdapterError


def _load(names: Optional[List[str]] = None):
    """Instantiate the requested adapters, skipping those not configured."""
    adapters = []
    for name in names or list(ADAPTERS):
        try:
            adapters.append(ADAPTERS[name]())
        except AdapterError as e:
            print(f"[{name}] skipped: {e}", file=sys.stderr)
    return adapters


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="organizers-connector", description="One inbox for all your task apps.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Show active tasks from every configured app")

    p_add = sub.add_parser("add", help="Add a task")
    p_add.add_argument("title")
    p_add.add_argument("--due", help='Due date in natural language, e.g. "tomorrow"')
    p_add.add_argument("--to", default="todoist", choices=sorted(ADAPTERS), help="Target app")

    p_done = sub.add_parser("done", help="Complete a task by its reference (adapter:id)")
    p_done.add_argument("ref")

    args = parser.parse_args(argv)

    try:
        if args.command == "list":
            tasks = [t for a in _load() for t in a.list_tasks()]
            tasks.sort(key=lambda t: (t.due is None, t.due or "", t.title.lower()))
            for t in tasks:
                print(f"{(t.due or '-'):<10}  {t.title}  [{t.ref}]")
            if not tasks:
                print("No active tasks.")
        elif args.command == "add":
            adapters = _load([args.to])
            if not adapters:
                return 1
            task = adapters[0].add_task(args.title, args.due)
            print(f"Added: {task.title} [{task.ref}]")
        elif args.command == "done":
            source, sep, task_id = args.ref.partition(":")
            if not sep or source not in ADAPTERS or not task_id:
                print("Use the form adapter:id, e.g. todoist:1234567890", file=sys.stderr)
                return 2
            adapters = _load([source])
            if not adapters:
                return 1
            adapters[0].complete_task(task_id)
            print(f"Completed: {args.ref}")
    except AdapterError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0
