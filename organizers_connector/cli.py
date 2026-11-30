from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

from organizers_connector.adapters import ADAPTERS, AdapterError


def load_env_file(path: Optional[Path] = None) -> None:
    """Load KEY=value lines from a local .env file into the environment.

    The .env file holds your personal tokens. It is listed in .gitignore,
    so it never ends up in the repository. Variables already set in the
    environment take precedence.
    """
    if path is None:
        from organizers_connector import default_env_path
        path = default_env_path()
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value:
            os.environ.setdefault(key, value)


def _load(names: Optional[List[str]] = None, quiet: bool = False):
    """Instantiate the requested adapters, skipping those not configured.

    With quiet=True, apps that are simply not connected are listed in one
    short line instead of one message each.
    """
    adapters, missing = [], []
    for name in names or list(ADAPTERS):
        try:
            adapters.append(ADAPTERS[name]())
        except AdapterError as e:
            if quiet:
                missing.append(name)
            else:
                print(f"[{name}] skipped: {e}", file=sys.stderr)
    if missing:
        print(f"Not connected: {', '.join(missing)} (run with -v for details)", file=sys.stderr)
    return adapters


def install_claude_desktop(config: Optional[Path] = None) -> Path:
    """Add organizers-connector to the Claude desktop app's MCP servers.

    Keeps every other server already configured and saves a backup first.
    """
    import json
    import shutil
    config = config or Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    data = {}
    if config.exists():
        shutil.copy2(config, config.with_suffix(".json.bak"))
        data = json.loads(config.read_text(encoding="utf-8") or "{}")
    project = Path(__file__).resolve().parent.parent
    data.setdefault("mcpServers", {})["organizers-connector"] = {
        "command": sys.executable,
        "args": ["-m", "organizers_connector.mcp_server"],
        "env": {"PYTHONPATH": str(project)},
    }
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return config


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="organizers-connector", description="One inbox for all your task apps.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="Show active tasks from every configured app")
    p_list.add_argument("-v", "--verbose", action="store_true", help="Explain why apps are skipped")
    p_list.add_argument("--only", choices=sorted(ADAPTERS), action="append",
                        help="Read only this app (repeatable)")

    p_add = sub.add_parser("add", help="Add a task")
    p_add.add_argument("title")
    p_add.add_argument("--due", help='Due date: natural language for Todoist ("tomorrow"), YYYY-MM-DD for the other apps')
    p_add.add_argument("--to", default="todoist", choices=sorted(ADAPTERS), help="Target app")

    p_auth = sub.add_parser("auth", help="One-time authorization for apps that need it")
    p_auth.add_argument("app", choices=["ticktick", "anydo", "microsoft", "google"])

    sub.add_parser("install-claude", help="Add organizers-connector to the Claude desktop app (MCP)")

    p_done = sub.add_parser("done", help="Complete a task by its reference (adapter:id)")
    p_done.add_argument("ref")

    args = parser.parse_args(argv)
    load_env_file()

    try:
        if args.command == "install-claude":
            path = install_claude_desktop()
            print(f"Added to {path}. Quit and reopen the Claude desktop app to use it.")
            return 0
        if args.command == "auth":
            from organizers_connector import auth
            {"ticktick": auth.authorize_ticktick, "anydo": auth.authorize_anydo,
             "microsoft": auth.authorize_microsoft, "google": auth.authorize_google}[args.app]()
        elif args.command == "list":
            tasks = []
            for a in _load(args.only, quiet=not args.verbose):
                try:
                    tasks += a.list_tasks()
                except Exception as e:  # one app failing must not hide the others
                    print(f"[{a.name}] error: {e}", file=sys.stderr)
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
