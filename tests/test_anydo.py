import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from organizers_connector.adapters import AdapterError, AnyDoAdapter
from organizers_connector.mcp_client import MCPClient, Unauthorized


class FakeClient:
    def __init__(self, responses):
        self.responses = dict(responses)
        self.calls = []

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        r = self.responses[name]
        return r.pop(0) if isinstance(r, list) and r and isinstance(r[0], dict) and "_page" in r[0] else r


class AnyDoAdapterTest(unittest.TestCase):
    def test_list_follows_cursor_and_skips_completed(self):
        pages = [
            {"items": [{"task_id": "a", "title": "A", "status": "unchecked", "datetime": "2026-12-01T09:00:00"},
                       {"task_id": "b", "title": "B", "status": "checked"}], "next_cursor": "c1"},
            {"items": [{"task_id": "c", "title": "C", "status": "unchecked", "date": "2026-12-05"}],
             "next_cursor": None},
        ]

        class Client:
            calls = []

            def call_tool(self, name, args):
                self.calls.append(args)
                return pages.pop(0)

        client = Client()
        tasks = AnyDoAdapter(client=client).list_tasks()
        self.assertEqual([(t.ref, t.due) for t in tasks],
                         [("anydo:a", "2026-12-01"), ("anydo:c", "2026-12-05")])
        self.assertEqual(client.calls[1], {"limit": 100, "cursor": "c1"})

    def test_add_task_uses_named_list_and_date(self):
        client = FakeClient({
            "get_lists": [{"list_id": "L1", "title": "Inbox"}, {"list_id": "L2", "title": "Work"}],
            "create_personal_tasks": [{"task_id": "new", "title": "Call", "status": "unchecked",
                                       "datetime": "2026-12-15T09:00:00"}],
        })
        task = AnyDoAdapter(client=client, default_list="Work").add_task("Call", due="2026-12-15")
        sent = client.calls[1][1]["tasks"][0]
        self.assertEqual((sent["list_id"], sent["title"], sent["status"], sent["datetime"]),
                         ("L2", "Call", "unchecked", "2026-12-15T09:00:00"))
        self.assertEqual(task.ref, "anydo:new")

    def test_wrapped_message_data_response(self):
        class Client:
            def call_tool(self, name, args):
                return {"message": "ok", "data": {"items": [
                    {"task_id": "w", "title": "W", "status": "unchecked"}], "next_cursor": None}}

        self.assertEqual([t.ref for t in AnyDoAdapter(client=Client()).list_tasks()], ["anydo:w"])

    def test_wrapped_list_response(self):
        class Client:
            def call_tool(self, name, args):
                return {"message": "ok", "data": [{"task_id": "z", "title": "Z", "status": "unchecked"}]}

        self.assertEqual([t.ref for t in AnyDoAdapter(client=Client()).list_tasks()], ["anydo:z"])

    def test_complete_is_not_supported(self):
        with self.assertRaises(AdapterError):
            AnyDoAdapter(client=FakeClient({})).complete_task("x")


class FakeMCPHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers.get("Authorization") != "Bearer good":
            self.send_response(401); self.end_headers(); return
        if body.get("method") == "notifications/initialized":
            self.send_response(202); self.end_headers(); return
        if body["method"] == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {}}
        else:
            assert self.headers.get("Mcp-Session-Id") == "s1"
            result = {"content": [{"type": "text", "text": json.dumps([{"list_id": "L1"}])}]}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", "s1")
        self.end_headers()
        msg = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        self.wfile.write(f"event: message\ndata: {msg}\n\n".encode())

    def log_message(self, *args):
        pass


class MCPClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeMCPHandler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_session_and_tool_call_over_sse(self):
        client = MCPClient(self.url, lambda: "good")
        self.assertEqual(client.call_tool("get_lists", {}), [{"list_id": "L1"}])

    def test_bad_token_raises_unauthorized(self):
        with self.assertRaises(Unauthorized):
            MCPClient(self.url, lambda: "bad").call_tool("get_lists", {})


if __name__ == "__main__":
    unittest.main()
