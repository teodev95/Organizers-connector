import os
import tempfile
import unittest
from pathlib import Path

from organizers_connector.adapters import AdapterError, TickTickAdapter
from organizers_connector.auth import save_to_env


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, body, headers):
        self.calls.append((method, url, body, headers))
        return self.responses.pop(0)


BASE = "https://api.ticktick.com/open/v1"


class TickTickAdapterTest(unittest.TestCase):
    def test_list_reads_inbox_and_open_projects_skipping_completed(self):
        transport = FakeTransport([
            [{"id": "p1", "name": "Work"}, {"id": "p2", "name": "Old", "closed": True}],
            {"tasks": [{"id": "a", "title": "Inbox task", "status": 0}]},
            {"tasks": [
                {"id": "b", "projectId": "p1", "title": "Report", "status": 0,
                 "dueDate": "2026-12-03T23:00:00.000+0000"},
                {"id": "c", "projectId": "p1", "title": "Done", "status": 2},
            ]},
        ])
        tasks = TickTickAdapter(token="t", transport=transport).list_tasks()

        self.assertEqual([t.ref for t in tasks], ["ticktick:inbox/a", "ticktick:p1/b"])
        self.assertEqual(tasks[1].due, "2026-12-03")
        self.assertEqual([c[1] for c in transport.calls],
                         [f"{BASE}/project", f"{BASE}/project/inbox/data", f"{BASE}/project/p1/data"])

    def test_add_task_with_date(self):
        transport = FakeTransport([{"id": "x", "projectId": "inbox1", "title": "Call"}])
        task = TickTickAdapter(token="t", transport=transport).add_task("Call", due="2026-12-15")
        self.assertEqual(transport.calls[0][2],
                         {"title": "Call", "dueDate": "2026-12-15T00:00:00+0000", "isAllDay": True})
        self.assertEqual(task.ref, "ticktick:inbox1/x")

    def test_add_task_rejects_natural_language_date(self):
        with self.assertRaises(AdapterError):
            TickTickAdapter(token="t", transport=FakeTransport([])).add_task("Call", due="tomorrow")

    def test_complete_task(self):
        transport = FakeTransport([None])
        TickTickAdapter(token="t", transport=transport).complete_task("p1/b")
        self.assertEqual(transport.calls[0][:2], ("POST", f"{BASE}/project/p1/task/b/complete"))


class SaveToEnvTest(unittest.TestCase):
    def test_replaces_key_keeps_others_and_restricts_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text("TODOIST_TOKEN=abc\nTICKTICK_TOKEN=old\n", encoding="utf-8")
            save_to_env("TICKTICK_TOKEN", "new", p)
            self.assertEqual(p.read_text(), "TODOIST_TOKEN=abc\nTICKTICK_TOKEN=new\n")
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
