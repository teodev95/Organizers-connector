from __future__ import annotations

import json
import platform
import re
import subprocess
from typing import Any, Callable, List, Optional

from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.models import Task

# JavaScript for Automation scripts run by macOS's osascript. Values are
# passed as arguments (argv), never pasted into the script text.
_LIST = """
function run(argv) {
  // Bulk-read whole columns per list and filter here: much faster than
  // asking Reminders to filter with whose(), which can take minutes.
  const app = Application('Reminders');
  const out = [];
  app.lists().forEach(l => {
    const rs = l.reminders;
    const done = rs.completed();
    if (!done.length || done.every(Boolean)) return;
    const ids = rs.id(), names = rs.name(), dues = rs.dueDate(), list = l.name();
    for (let i = 0; i < ids.length; i++) {
      if (!done[i]) out.push({id: ids[i], title: names[i], due: dues[i] ? dues[i].toISOString() : null, list: list});
    }
  });
  return JSON.stringify(out);
}
"""

_ADD = """
function run(argv) {
  const app = Application('Reminders');
  const props = {name: argv[0]};
  if (argv[1]) { const p = argv[1].split('-'); props.dueDate = new Date(+p[0], +p[1] - 1, +p[2], 9, 0, 0); }
  const r = app.Reminder(props);
  app.defaultList.reminders.push(r);
  return JSON.stringify({id: r.id(), title: r.name(), due: argv[1] || null});
}
"""

_COMPLETE = """
function run(argv) {
  Application('Reminders').reminders.byId(argv[0]).completed = true;
  return "ok";
}
"""


def _osascript(script: str, *args: str) -> str:
    try:
        res = subprocess.run(["osascript", "-l", "JavaScript", "-e", script, *args],
                             capture_output=True, text=True, timeout=120)
    except FileNotFoundError as e:
        raise AdapterError("Apple Reminders works only on a Mac.") from e
    except subprocess.TimeoutExpired as e:
        raise AdapterError("Apple Reminders did not answer within 2 minutes. Check that Terminal "
                           "is allowed in System Settings > Privacy & Security > Automation.") from e
    if res.returncode != 0:
        raise AdapterError(f"Apple Reminders error: {res.stderr.strip()[:300]}")
    return res.stdout.strip()


class RemindersAdapter(Adapter):
    """Adapter for Apple Reminders, through macOS automation (Mac only).

    Reminders sync to your iPhone through iCloud. The first time, macOS
    asks whether Terminal may control Reminders: click OK.
    """

    name = "reminders"

    def __init__(self, run: Optional[Callable[..., str]] = None):
        if run is None and platform.system() != "Darwin":
            raise AdapterError("Apple Reminders works only on a Mac.")
        self._run = run or _osascript

    @staticmethod
    def _to_task(item: Any) -> Task:
        due = item.get("due")
        return Task(source="reminders", id=item["id"], title=item.get("title", ""),
                    due=due[:10] if due else None)

    def list_tasks(self) -> List[Task]:
        return [self._to_task(i) for i in json.loads(self._run(_LIST) or "[]")]

    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
            raise AdapterError("For Reminders, give the due date as YYYY-MM-DD.")
        return self._to_task(json.loads(self._run(_ADD, title, due or "")))

    def complete_task(self, task_id: str) -> None:
        self._run(_COMPLETE, task_id)
