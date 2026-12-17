"""Run the real local HTTP service against disposable Git repositories."""
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from relay import model
from relay.web import BASE, serve, parse_config
from demo import init_demo


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name).resolve()
        repo = init_demo(cls.root/"private")
        custom = dict(repo=repo, checks=[["python", "-m", "unittest", "-v"],
                                        ["python", "acceptance.py"]], red=2,
                      evidence=json.loads((BASE/"evidence.json").read_bytes()))
        with patch.dict(os.environ, RELAY_API_KEY="", RELAY_MODEL=""):
            cls.server = serve(0, custom, cls.root/"runs")
        cls.port = cls.server.server_port
        cls.origin = "http://127.0.0.1:"+str(cls.port)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.key = "demo-credential-for-unit-tests"
        cls.credentials = {"key":cls.key, "model":"light","url":"https://example.invalid/v1"}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    def request(self, path, body=None, headers=None, expected=200, raw=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Content-Type":"application/json","Origin":self.origin,"X-Relay":getattr(self,"token","")}
        h.update(headers or {})
        try:
            conn.request("POST" if body is not None else "GET",path,
                         None if body is None else json.dumps(body),h)
            response = conn.getresponse()
            data = response.read()
            self.assertNotIn(self.key.encode(), data)
            self.assertEqual(response.status,expected, data[:300])
            return data if raw else json.loads(data)
        finally:
            conn.close()

    def setUp(self):
        self.token = re.search(br'name="relay" content="([^"]+)"', self.request("/",raw=True))[1].decode()

    def wait(self, task_id):
        end = time.monotonic()+90
        while time.monotonic() < end:
            row = self.request("/api/task/"+task_id)
            if row["done"] or row["prompt"]:
                return row
            time.sleep(.15)
        self.fail("Job did not progress")

    def run_task(self, start, sequence, status, cancel=False):
        row = self.request("/api/start",start)
        key = row["id"]
        for n,action in enumerate(sequence):
            row = self.wait(key)
            self.assertIsNotNone(row["prompt"],row["report"].get("error"))
            p = row["prompt"]
            self.assertEqual(action,p["action"])
            value = p["example"] or ("只按状态筛选" if action=="clarify" else action)
            if action=="test":
                self.assertIn("diff --git", row["patch"])
            message = dict(id=key, prompt=p["id"], answer=value)
            if cancel:
                self.request("/api/start",start,expected=400)
                message["cancel"]=True
            self.request("/api/respond",message)
            if not cancel and n==0:
                self.request("/api/respond",message,expected=400)
        for _ in range(100):
            row = self.wait(key)
            if row["done"] or not cancel:
                break
            time.sleep(.1)
        self.assertEqual(row["status"],status,str(row["report"].get("error")))
        return row

    def test_protection(self):
        self.request("/api/state",headers={"X-Relay":"wrong"},expected=403)
        self.request("/api/state",headers={"Host":"bad.invalid"},expected=403)
        self.request("/api/start",{},headers={"Origin":"https://bad.invalid"},expected=403)
        self.request("/api/task/live/01.request.json",expected=404)
        self.request("/api/start",dict(kind="custom",mode="offline"),expected=400)
        self.request("/api/connect",dict(self.credentials,url="http://example.invalid"),expected=400)

    def test_secrets(self):
        with patch("relay.web.model.request_once",return_value={"ok":True}):
            cfg = self.request("/api/connect",self.credentials)
            self.assertEqual(cfg["url"],"https://example.invalid/v1/chat/completions")
            self.assertEqual(self.request("/api/state")["config"],cfg)
            self.request("/api/disconnect",{})
            self.assertIsNone(self.request("/api/state")["config"])
            self.request("/api/start",dict(kind="search",mode="online",need="search"),expected=400)
        with patch("relay.web.model.request_once",side_effect=TimeoutError):
            self.request("/api/connect",self.credentials,expected=400)

    def test_readonly_api_reports(self):
        for name in ("success","failure"):
            page=self.request("/reports/"+name+".html", raw=True).decode()
            self.assertIn("DeepSeek Flash", page)
            self.assertIn("stock-online" if name=="success" else "stock-failed", page)
        self.request("/reports/case.css",raw=True)
        self.request("/reports/../evidence/stock-failed/01.request.json",expected=404)

    def test_legacy_verify(self):
        for name, status in [("live","passed"),("fault","failed"),("repaired","passed")]:
            row=self.run_task(dict(mode="verify",id=name), ["test"],status)
            self.assertEqual(len(row["report"]["results"]),2)

    def test_repair_demo(self):
        row=self.run_task(dict(kind="repair_demo",mode="offline"),
                          ["clarify","go","test","test"],"passed")
        self.assertEqual([a["results"][-1]["code"] for a in row["report"]["attempts"]],[1,0])

    def test_cancellation(self):
        self.run_task(dict(kind="filter",mode="offline"),["clarify"],"cancelled",True)

    def test_offline_scenarios(self):
        for kind,status in [("filter","passed"),("fault","failed"),("search","passed")]:
            with self.subTest(kind=kind):
                row=self.run_task(dict(kind=kind,mode="offline"),["clarify","go","test"], status)
                self.assertEqual(row["report"]["before"]["code"],1)
                for file in ["review.md","changes.patch","report.json"]:
                    self.assertTrue(self.request("/api/task/"+row["id"]+"/"+file,raw=True))
                if kind=="search":
                    checked=self.run_task(dict(mode="verify",id=row["id"]),["test"],"passed")
                    self.assertEqual(checked["report"]["sha256"],row["report"]["sha256"])

    def test_online_http_protocol(self):
        # Synthetic responses with real controller, Git, bearer header, tests and UI endpoints.
        responses=[{"ok":True},{"question":"筛选字段？"},{"question":"保留顺序？"},
                   {"summary":"按状态筛选，保持原顺序"},
                   dict(scope="筛选",design="按状态过滤",tasks=["筛选"],criteria=["无效状态应拒绝"],paths=["todo.py"]),
                   json.loads((BASE/"records/live/03.reply.json").read_bytes()),
                   {"cases":[dict(id="C01",module="todo",function="list_items",args=["bad"],raises="ValueError")]}]
        with patch("urllib.request.build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value.read.side_effect = [
                json.dumps({"choices":[{"message":{"content":json.dumps(o)}}]}).encode() for o in responses]
            self.request("/api/connect",self.credentials)
            task = self.run_task(dict(kind="custom",mode="online",need="给列表加个筛选"),
                                 ["send","clarify","clarify","confirm","go","test"],"passed")
            self.assertEqual(op.return_value.open.call_count,7)
            inputs=[json.loads(json.loads(c.args[0].data)["messages"][1]["content"]) for c in op.return_value.open.call_args_list[1:]]
            self.assertEqual(list(inputs[0]["files"]),["todo.py"])
            self.assertNotIn("evidence",inputs[0])
            self.assertNotIn("checks",inputs[0])
            self.assertEqual(inputs[-1]["phase"],"test_design")
            self.assertIn("todo.py",inputs[-1]["current"])
            self.assertEqual(len(task["report"]["results"]),3)
            self.assertEqual(len(task["report"]["coverage"]),6)
            first = op.return_value.open.call_args_list[0].args[0]
            self.assertNotIn(b"todo.py",first.data)
            self.assertEqual(first.get_header("Authorization"),"Bearer "+self.key)
            self.request("/api/disconnect",{})
        for path in (self.root/"runs"/task["folder"]).glob("*"):
            self.assertNotIn(self.key.encode(),path.read_bytes())
        self.assertIsNone(model.session.get())
