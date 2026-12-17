import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from demo import init_demo
from relay.model import chat, endpoint
from relay.engine import deliver, negotiate
from relay.workspace import baseline, check, edit, environment, valid_path


PLAN = dict(scope="新增工具函数", tasks=["倍增"], criteria=["3 变为 6"],
            design="纯函数", paths=["double.py"])
CODE = {"changes": {"double.py": "def double(x):\n    return x * 2\n"}}
CHECK = [["python", "-c", "from double import double; assert double(3) == 6; print('double-ok')"]]


class TransportTests(unittest.TestCase):
    def test_https_required(self):
        with patch.dict(os.environ, RELAY_URL="http://example.invalid/v1"):
            with self.assertRaises(ValueError):
                endpoint()

    def test_api_contract(self):
        reply = {"choices": [{"message": {"content": json.dumps(PLAN)}}]}
        config = {"RELAY_MODEL": "example", "RELAY_API_KEY": "dummy",
                  "RELAY_URL": "https://example.invalid/chat/completions"}
        with patch.dict(os.environ, config), patch("urllib.request.build_opener") as factory:
            call = factory.return_value.open
            call.return_value.__enter__.return_value.read.return_value = json.dumps(reply).encode()
            self.assertEqual(chat([{"role": "user", "content": "hello"}]), PLAN)
            request = call.call_args.args[0]
            self.assertEqual(request.full_url, config["RELAY_URL"])
            self.assertEqual(request.get_header("Authorization"), "Bearer dummy")
            self.assertNotIn(b"dummy", request.data)

    def test_invalid_model_response(self):
        config = {"RELAY_MODEL": "example", "RELAY_API_KEY": "dummy",
                  "RELAY_URL": "https://example.invalid/chat/completions"}
        with patch.dict(os.environ, config), patch("urllib.request.build_opener") as factory:
            factory.return_value.open.return_value.__enter__.return_value.read.return_value = b"{}"
            with self.assertRaisesRegex(ValueError, "JSON"):
                chat([])


class GuardTests(unittest.TestCase):
    def test_paths(self):
        for bad in ("../a.py", "/a.py", ".git/config", "X:" + "/a.py", "con.py",
                    r"a\..\b.py", "a/.env.py", "secret.json", "a//b.js"):
            self.assertFalse(valid_path(bad), bad)
        self.assertTrue(valid_path("src/main.py"))

    def test_no_key_in_child(self):
        with patch.dict(os.environ, RELAY_API_KEY="dummy"):
            self.assertNotIn("RELAY_API_KEY", environment())

    def test_reject_entire_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            with self.assertRaises(ValueError):
                edit(root, {}, ["ok.py"], {"ok.py": "pass", "extra.py": "pass"})
            self.assertFalse((root / "ok.py").exists())

    def test_revision(self):
        with contextlib.redirect_stdout(io.StringIO()):
            history = {"dialogue": []}
            answers = iter(["缩小范围", "go"])
            revised = dict(PLAN, scope="新范围")
            plans = iter([PLAN, revised])
            actual = negotiate(lambda _: next(plans), history, CHECK, lambda _: next(answers))
            self.assertEqual(actual, revised)
            self.assertEqual(history["dialogue"][0]["user"], "缩小范围")

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            outcome = check(Path(tmp), ["python", "-c", "import time; time.sleep(8)"], 1)
            self.assertTrue(outcome["timeout"])


class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = init_demo(self.base / "repo")
        self.head = baseline(self.repo)
        self.out = self.base / "runs"

    def execute(self, answers, checks=CHECK, verify=None):
        with contextlib.redirect_stdout(io.StringIO()), patch("relay.model.chat", side_effect=[PLAN, CODE]) as api:
            folder, report = deliver(self.repo, "倍增", checks, self.out, verify=verify,
                                     reader=lambda _: next(answers), evidence=[{"criterion":"3 变为 6", "check":1, "contains":"double-ok"}])
        return folder, report, api.call_count

    def test_no_implicit_approval(self):
        folder, report, calls = self.execute(iter(["send", "/cancel"]))
        self.assertEqual((report["status"], calls), ("cancelled", 1))
        self.assertFalse((folder / "changes.patch").exists())

    def test_no_implicit_execution(self):
        _, report, _ = self.execute(iter(["send", "go", "/cancel"]))
        self.assertEqual(report["status"], "cancelled")
        self.assertFalse(report["results"])

    def test_dirty_repo(self):
        (self.repo / "user.txt").write_text("mine")
        _, report, calls = self.execute(iter([]))
        self.assertEqual((report["status"], report["stage"], calls), ("failed", "snapshot", 0))

    def test_review_and_reverify(self):
        folder, report, _ = self.execute(iter(["send", "go", "test"]))
        self.assertEqual(report["status"], "passed", report.get("error"))
        self.assertEqual(self.head, baseline(self.repo))
        self.assertFalse((self.repo / "double.py").exists())
        _, checked, calls = self.execute(iter(["test"]), verify=folder)
        self.assertEqual((checked["status"], calls), ("passed", 0))
        with (folder / "changes.patch").open("ab") as stream:
            stream.write(b"extra")
        _, failed, _ = self.execute(iter([]), verify=folder)
        self.assertEqual((failed["status"], failed["stage"]), ("failed", "verify"))

    def test_mutated_during_checks(self):
        folder, report, _ = self.execute(iter(["send", "go", "test"]),
                                         [["python", "-c", "open('double.py', 'w').close()"]])
        self.assertEqual((report["status"], report["stage"]), ("failed", "check"))
        self.assertIn("改变了受跟踪代码", (folder / "review.md").read_text(encoding="utf8"))
        self.assertEqual(self.head, baseline(self.repo))

    def test_failing_acceptance(self):
        folder, report, _ = self.execute(iter(["send", "go", "test"]),
                                         [["python", "-c", "raise SystemExit(7)"]])
        self.assertEqual((report["status"], report["stage"]), ("failed", "check"))
        self.assertEqual(report["results"][0]["code"], 7)
        self.assertTrue((folder / "changes.patch").exists())


if __name__ == "__main__":
    unittest.main()
