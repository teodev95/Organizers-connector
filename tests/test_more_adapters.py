import json
import os
import unittest
from unittest import mock

from organizers_connector.adapters import (AdapterError, GoogleTasksAdapter, MicrosoftToDoAdapter,
                                           NotionAdapter, RemindersAdapter)
from organizers_connector.http import HTTPError, OAuthSession


class Recorder:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, *args):
        self.calls.append(args)
        return self.responses.pop(0)


def notion_page(pid, title, done=False, due=None):
    return {"id": pid, "properties": {
        "Name": {"title": [{"plain_text": title}]},
        "Done": {"checkbox": done},
        "Due": {"date": {"start": due} if due else None}}}


class NotionTest(unittest.TestCase):
    def setUp(self):
        os.environ["NOTION_TASKS_DATABASE"] = "db1"

    def test_list_paginates_and_filters_open(self):
        rec = Recorder([{"results": [notion_page("p1", "A", due="2026-12-01T10:00:00")],
                         "has_more": True, "next_cursor": "c"},
                        {"results": [notion_page("p2", "B")], "has_more": False}])
        tasks = NotionAdapter(call=rec).list_tasks()
        self.assertEqual([(t.ref, t.due) for t in tasks], [("notion:p1", "2026-12-01"), ("notion:p2", None)])
        self.assertEqual(rec.calls[0][2]["filter"], {"property": "Done", "checkbox": {"equals": False}})
        self.assertEqual(rec.calls[1][2]["start_cursor"], "c")

    def test_add_and_complete(self):
        rec = Recorder([notion_page("p3", "Call", due="2026-12-15"), None])
        a = NotionAdapter(call=rec)
        self.assertEqual(a.add_task("Call", due="2026-12-15").ref, "notion:p3")
        body = rec.calls[0][2]
        self.assertEqual(body["parent"], {"database_id": "db1"})
        self.assertEqual(body["properties"]["Due"], {"date": {"start": "2026-12-15"}})
        a.complete_task("p3")
        self.assertEqual(rec.calls[1], ("PATCH", "/pages/p3", {"properties": {"Done": {"checkbox": True}}}))


class RemindersTest(unittest.TestCase):
    def test_values_are_passed_as_arguments(self):
        rec = Recorder([json.dumps({"id": "x-apple://1", "title": 'He said "hi"', "due": "2026-12-15"}), "ok"])
        a = RemindersAdapter(run=rec)
        t = a.add_task('He said "hi"', due="2026-12-15")
        self.assertEqual(rec.calls[0][1:], ('He said "hi"', "2026-12-15"))
        self.assertNotIn("hi", rec.calls[0][0])  # title never pasted into the script
        self.assertEqual((t.ref, t.due), ("reminders:x-apple://1", "2026-12-15"))
        a.complete_task("x-apple://1")
        self.assertEqual(rec.calls[1][1:], ("x-apple://1",))

    def test_list(self):
        out = json.dumps([{"id": "r1", "title": "Milk", "due": "2026-12-02T08:00:00.000Z", "list": "Home"}])
        self.assertEqual([(t.ref, t.due) for t in RemindersAdapter(run=Recorder([out])).list_tasks()],
                         [("reminders:r1", "2026-12-02")])


class MicrosoftTest(unittest.TestCase):
    def test_list_add_complete(self):
        rec = Recorder([
            {"value": [{"id": "L1", "wellknownListName": "defaultList"}]},
            {"value": [{"id": "t1", "title": "A", "status": "notStarted",
                        "dueDateTime": {"dateTime": "2026-12-03T00:00:00.0000000"}}]},
            {"value": [{"id": "L1", "wellknownListName": "defaultList"}]},
            {"id": "t2", "title": "B", "status": "notStarted"},
            None,
        ])
        a = MicrosoftToDoAdapter(call=rec)
        self.assertEqual([(t.ref, t.due) for t in a.list_tasks()], [("microsoft:L1/t1", "2026-12-03")])
        self.assertIn("status%20ne%20%27completed%27", rec.calls[1][1])
        self.assertEqual(a.add_task("B", due="2026-12-15").ref, "microsoft:L1/t2")
        self.assertEqual(rec.calls[3][2]["dueDateTime"], {"dateTime": "2026-12-15T00:00:00", "timeZone": "UTC"})
        a.complete_task("L1/t2")
        self.assertEqual(rec.calls[4][0:3], ("PATCH", "https://graph.microsoft.com/v1.0/me/todo/lists/L1/tasks/t2",
                                             {"status": "completed"}))


class GoogleTest(unittest.TestCase):
    def test_list_add_complete(self):
        rec = Recorder([
            {"items": [{"id": "G1"}]},
            {"items": [{"id": "a", "title": "A", "due": "2026-12-04T00:00:00.000Z"}, {"id": "e", "title": ""}],
             "nextPageToken": "n"},
            {"items": [{"id": "b", "title": "B"}]},
            {"id": "c", "title": "C"},
            None,
        ])
        a = GoogleTasksAdapter(call=rec)
        self.assertEqual([t.ref for t in a.list_tasks()], ["google:G1/a", "google:G1/b"])
        self.assertTrue(rec.calls[2][1].endswith("&pageToken=n"))
        self.assertEqual(a.add_task("C", due="2026-12-15").ref, "google:@default/c")
        self.assertEqual(rec.calls[3][2]["due"], "2026-12-15T00:00:00.000Z")
        a.complete_task("G1/a")
        self.assertEqual(rec.calls[4][2], {"status": "completed"})


class OAuthSessionTest(unittest.TestCase):
    def test_refreshes_once_on_401(self):
        os.environ["XTEST_TOKEN"], os.environ["XTEST_REFRESH_TOKEN"] = "old", "r"
        seen = []

        def fake_request(method, url, token=None, body=None, service=""):
            seen.append(token)
            if token == "old":
                raise HTTPError(401, "expired")
            return {"ok": True}

        with mock.patch("organizers_connector.http.request_json", fake_request), \
                mock.patch("organizers_connector.auth.save_to_env") as save:
            s = OAuthSession("XTEST", "Test", lambda rt: {"access_token": "new"})
            self.assertEqual(s.call("GET", "https://x"), {"ok": True})
        self.assertEqual(seen, ["old", "new"])
        save.assert_called_with("XTEST_TOKEN", "new")


if __name__ == "__main__":
    unittest.main()
