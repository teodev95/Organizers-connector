import unittest

from organizers_connector.adapters import AdapterError, TodoistAdapter


class FakeTransport:
    """Records requests and returns canned responses, without network."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, body, headers):
        self.calls.append((method, url, body, headers))
        return self.responses.pop(0)


class TodoistAdapterTest(unittest.TestCase):
    def test_missing_token_raises(self):
        import os
        saved = os.environ.pop("TODOIST_TOKEN", None)
        try:
            with self.assertRaises(AdapterError):
                TodoistAdapter()
        finally:
            if saved is not None:
                os.environ["TODOIST_TOKEN"] = saved

    def test_list_tasks_follows_pagination(self):
        transport = FakeTransport([
            {"results": [{"id": "1", "content": "A", "due": {"date": "2026-12-01"}}],
             "next_cursor": "abc"},
            {"results": [{"id": "2", "content": "B", "due": {"date": "2026-12-02T10:00:00"}}],
             "next_cursor": None},
        ])
        adapter = TodoistAdapter(token="t", transport=transport)
        tasks = adapter.list_tasks()

        self.assertEqual([t.ref for t in tasks], ["todoist:1", "todoist:2"])
        self.assertEqual(tasks[1].due, "2026-12-02")
        self.assertIn("cursor=abc", transport.calls[1][1])
        self.assertEqual(transport.calls[0][3]["Authorization"], "Bearer t")

    def test_add_task_sends_due_string(self):
        transport = FakeTransport([{"id": "9", "content": "Buy milk", "due": None}])
        adapter = TodoistAdapter(token="t", transport=transport)
        task = adapter.add_task("Buy milk", due="tomorrow")

        method, url, body, _ = transport.calls[0]
        self.assertEqual((method, url), ("POST", "https://api.todoist.com/api/v1/tasks"))
        self.assertEqual(body, {"content": "Buy milk", "due_string": "tomorrow"})
        self.assertEqual(task.ref, "todoist:9")

    def test_complete_task(self):
        transport = FakeTransport([None])
        TodoistAdapter(token="t", transport=transport).complete_task("42")
        self.assertEqual(transport.calls[0][:2],
                         ("POST", "https://api.todoist.com/api/v1/tasks/42/close"))


if __name__ == "__main__":
    unittest.main()
