import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from demo import init_demo
from relay.acceptance import compile_cases
from relay.agent import observe
from relay.engine import deliver
from relay.model import dump
from relay.policy import assess, validate, validate_evidence, history
from relay.web import Workbench, Task

CASE = dict(id="C1", module="double", function="double", args=[3], expected=6)
PLAN = dict(scope="倍增", tasks=["计算"], criteria=["三的两倍是六"],
            design="函数", paths=["double.py"], criterion_ids=["C1"], cases=[CASE])
BASIC = [["git","diff","--cached","--check"]]


class AcceptanceTests(unittest.TestCase):
    def test_id_survives_rewording(self):
        commands, rules = compile_cases(PLAN, BASIC, [], 10)
        plan = dict(PLAN, criteria=["3 → 6"])
        validate_evidence(rules, commands, plan)
        result = dict(output="RELAY_OK_C1", code=0, timeout=False)
        self.assertEqual(assess(plan,rules,[{},result])[0]["status"],"MATCHED")
        result["output"] += " skipped"
        self.assertEqual(assess(plan,rules,[{},result])[0]["status"],"MISSING")

    def test_invalid_cases(self):
        for change in [dict(module="os"),dict(function="__init__"),dict(id="C2"),
                       dict(command="echo"),dict(args={})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                compile_cases(dict(PLAN,cases=[dict(CASE,**change)]),BASIC,[],10)
        with self.assertRaises(ValueError):
            compile_cases(dict(PLAN,cases=[CASE,CASE]),BASIC,[],10)
        with self.assertRaises(ValueError):
            validate(dict(PLAN,criterion_ids=["X","X"],criteria=["x","y"]))

    def test_generated_repair_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            out = Path(tmp)
            repo = init_demo(out/"repo")
            replies = [PLAN, dict(changes={"double.py":"def double(x): return x\n"}),
                       dict(changes={"double.py":"def double(x): return 2*x\n"})]
            answers = iter(["send","go","test","test"])
            with patch("relay.model.chat",side_effect=replies):
                folder, report = deliver(repo,"double",BASIC,out,project=True,repairs=1,
                                         reader=lambda _:next(answers))
            self.assertEqual(report["status"],"passed",report.get("error"))
            self.assertEqual(report["before"]["code"],1)
            self.assertEqual(report["attempts"][0]["category"],"test")
            original,_ = history(folder)
            _,again = deliver(repo,"double",original["commands"],out,verify=folder,reader=lambda _:"test")
            self.assertEqual(again["status"],"passed",again.get("error"))
            self.assertEqual(again["model_turns"],0)

    def test_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = Workbench(root)
            task = Task(app,"search","online","example",None)
            folder = root/"20261217-121212-1234abcd"
            folder.mkdir()
            dump(folder/"report.json",task.data)
            task.notify("progress",(folder,dict(task.data,stage="snapshot")))
            restored = Workbench(root).tasks[task.id]
            self.assertTrue(restored.done)
            self.assertEqual(restored.data["status"],"failed")
            self.assertIsNone(restored.config)

    def test_grep_pagination(self):
        rows = observe({"app.py":"item\n"*25},dict(tool="grep",query="item",offset=20))
        self.assertEqual([r[1] for r in rows], list(range(21,26)))

    def test_container_requirement(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", RELAY_REQUIRE_CONTAINER="1"), contextlib.redirect_stdout(io.StringIO()):
            _, report = deliver(Path(tmp)/"repo","test",BASIC,Path(tmp))
            self.assertEqual(report["status"],"failed")
            self.assertIn("容器",report["error"])
            self.assertEqual(report["model_turns"],0)

    def test_registered_path_inherits_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = init_demo(root/"repo")
            custom = dict(repo=repo, checks=[["python","-m","unittest"]], evidence=[], red=1)
            app = Workbench(root/"out", custom)
            app.registry.items["pid"] = dict(path=str(repo), name="demo")
            for kind in ("project","custom"):
                task = Task(app,kind,"online","test",None)
                if kind == "project":
                    task.pid="pid"
                with patch("relay.web.deliver",side_effect=ValueError("stop")) as run:
                    task.run({})
                self.assertEqual(run.call_args.args[2],custom["checks"])
                self.assertEqual(run.call_args.kwargs["red_check"],1)
