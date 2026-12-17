import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from relay.model import Model, chat
from relay.policy import validate_evidence, decode, assess
from relay.workspace import command_for
from relay.agent import merge


class Protocol(unittest.TestCase):
    def test_rate_limit_backoff(self):
        error = HTTPError("https://example.invalid", 429, "slow down", {}, None)
        self.addCleanup(error.close)
        with patch("relay.model.request_once", side_effect=[error, error, {"question": "ok"}]), \
             patch("relay.model.time.sleep") as wait:
            self.assertEqual(chat([])["question"], "ok")
            self.assertEqual([x.args for x in wait.call_args_list], [(1,), (2,)])

    def test_retry_limit(self):
        with patch("relay.model.request_once", side_effect=TimeoutError()) as call, \
             patch("relay.model.time.sleep"):
            with self.assertRaisesRegex(ValueError, "重试已用尽"):
                chat([])
            self.assertEqual(call.call_count, 3)

    def test_json_second_attempt_and_usage(self):
        with tempfile.TemporaryDirectory() as root, patch("relay.model.chat", side_effect=[
                ValueError("JSON"), {"question":"ask", "_relay_usage":{"total_tokens":9}}]) as client:
            transport = Model(Path(root))
            self.assertEqual(transport({"phase":"plan"}), {"question":"ask"})
            self.assertEqual(client.call_count, 2)
            self.assertEqual(transport.usage[0]["total_tokens"], 9)
            self.assertEqual(json.loads((Path(root)/"01.reply.json").read_bytes()), {"question":"ask"})

    def test_invalid_data(self):
        for raw in [b'{"a":1,"a":2}', b'NaN', b'1e999', b'"\xff"', b'{"a": [1,]}']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode(raw)

    def test_rule_type(self):
        with self.assertRaises(ValueError):
            validate_evidence([dict(check=True,criterion="c",contains="yes")], [["python"]])

    def test_unmapped(self):
        self.assertEqual(assess(dict(criteria=["c"]), [], [])[0]["status"],"UNVERIFIED")

    def test_unique_edit(self):
        with self.assertRaises(ValueError):
            merge({"a.py":"aaa"}, {}, {"edits":[{"path":"a.py","old":"a","new":"b"}]}, ["a.py"])

    def test_container_arguments_only(self):
        args = command_for(Path("source"), ["python","test.py"], "python:3.12", "test")
        for required in ("--network=none","--pull=never","--read-only","--cap-drop=ALL",
                         "--user=65534:65534","--memory=512m"):
            self.assertIn(required, args)
        self.assertIn("readonly", args[args.index("--mount")+1])
        self.assertEqual(args[-3:], ["python","python:3.12","test.py"])
