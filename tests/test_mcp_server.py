import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from organizers_connector import mcp_server
from organizers_connector.models import Task

ROOT = Path(__file__).resolve().parent.parent


class FakeAdapter:
    added = []
    completed = []

    def __init__(self):
        pass

    def list_tasks(self):
        return [Task("fake", "2", "Later", "2026-12-10"), Task("fake", "1", "Soon", "2026-12-01")]

    def add_task(self, title, due=None):
        FakeAdapter.added.append((title, due))
        return Task("fake", "9", title, due)

    def complete_task(self, task_id):
        FakeAdapter.completed.append(task_id)


def call(name, arguments=None, mid=1):
    return mcp_server.handle({"jsonrpc": "2.0", "id": mid, "method": "tools/call",
                              "params": {"name": name, "arguments": arguments or {}}})


class HandleTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(mcp_server.ADAPTERS, {"fake": FakeAdapter}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        mock.patch.object(mcp_server, "APPS", ["fake"]).start()
        self.addCleanup(mock.patch.stopall)

    def test_list_tasks_sorted(self):
        data = call("list_tasks")["result"]["structuredContent"]
        self.assertEqual([t["ref"] for t in data["tasks"]], ["fake:1", "fake:2"])

    def test_add_to_several_apps_reports_each(self):
        data = call("add_task", {"title": "Call", "apps": ["fake", "nope"], "due": "2026-12-15"})
        data = data["result"]["structuredContent"]
        self.assertEqual(data["added"], [{"ref": "fake:9", "app": "fake"}])
        self.assertIn("nope", data["errors"])

    def test_complete(self):
        self.assertEqual(call("complete_task", {"ref": "fake:7"})["result"]["structuredContent"],
                         {"completed": "fake:7"})
        self.assertEqual(FakeAdapter.completed[-1], "7")

    def test_bad_ref_is_tool_error(self):
        self.assertTrue(call("complete_task", {"ref": "oops"})["result"]["isError"])

    def test_notifications_get_no_reply(self):
        self.assertIsNone(mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))


class StdioTest(unittest.TestCase):
    def test_real_process_from_another_folder(self):
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "t", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_apps", "arguments": {}}},
        ]
        with tempfile.TemporaryDirectory() as d:
            out = subprocess.run([sys.executable, "-m", "organizers_connector.mcp_server"],
                                 input="\n".join(json.dumps(m) for m in msgs) + "\n",
                                 capture_output=True, text=True, cwd=d, timeout=60,
                                 env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
        replies = [json.loads(l) for l in out.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])  # stdout holds only JSON-RPC
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "organizers-connector")
        self.assertEqual({t["name"] for t in replies[1]["result"]["tools"]},
                         {"list_apps", "list_tasks", "add_task", "complete_task"})
        self.assertIn("todoist", replies[2]["result"]["structuredContent"])



class InstallTest(unittest.TestCase):
    def test_merges_and_backs_up(self):
        from organizers_connector.cli import install_claude_desktop
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "claude_desktop_config.json"
            cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}))
            install_claude_desktop(cfg)
            data = json.loads(cfg.read_text())
            self.assertEqual(data["mcpServers"]["other"], {"command": "x"})
            self.assertEqual(data["theme"], "dark")
            entry = data["mcpServers"]["organizers-connector"]
            self.assertEqual(entry["args"], ["-m", "organizers_connector.mcp_server"])
            self.assertEqual(entry["env"]["PYTHONPATH"], str(ROOT))
            self.assertTrue(cfg.with_suffix(".json.bak").exists())


if __name__ == "__main__":
    unittest.main()
