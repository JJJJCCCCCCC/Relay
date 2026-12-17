"""Regression tests for project-specific checks and model plan corrections."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from relay.acceptance import compile_cases
from relay.engine import negotiate
from relay.policy import assess
from relay.web import Workbench
from relay.workspace import check

PLAN = dict(scope="stock", tasks=["filter"], design="filter", paths=["app.py"],
            criteria=["low stock"], criteria_ids=["C01"])
CASE = dict(id="C01", module="app", function="stock", args=[0], expected=True)
CHECKS = [["git","diff","--cached","--check"]]


class Planning(unittest.TestCase):
    def test_alias_and_retry(self):
        ask = Mock(side_effect=[dict(PLAN, criteria_ids=["C01","C02"]), dict(PLAN,cases=[CASE])])
        confirm = Mock(return_value="go")
        plan = negotiate(ask, {"dialogue":[]}, CHECKS, confirm, repairs=1)
        self.assertEqual(plan["criterion_ids"], ["C01"])
        self.assertNotIn("criteria_ids",plan)
        self.assertIn("criterion_ids",ask.call_args.args[0]["plan_error"])
        confirm.assert_called_once()

    def test_conflict_and_budget(self):
        ask = Mock(return_value=dict(PLAN,criterion_ids=["C02"]))
        with self.assertRaisesRegex(ValueError,"冲突"):
            negotiate(ask, {"dialogue":[]},CHECKS,lambda _: "go",repairs=1)
        self.assertEqual(ask.call_count,2)

    def test_multiple_and_exception(self):
        for error in ["PermissionError","ValueError"]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as tmp:
                cases = [CASE,dict(CASE,args=[1],expected="__RAISES__:"+error),
                         dict(id="C01",module="app",function="stock",args=[2],raises=error)]
                plan = dict(PLAN,criterion_ids=["C01"],cases=cases)
                commands, rules = compile_cases(plan,CHECKS,[],10)
                self.assertEqual(len(rules),1)
                path = Path(tmp)/"app.py"
                for thrown in [error,"TypeError"]:
                    path.write_text(f"def stock(n):\n    if n: raise {thrown}()\n    return True\n")
                    result = check(path.parent,commands[-1],10)
                    status = assess(plan,rules,[{},result])[0]["status"]
                    self.assertEqual(status,"MATCHED" if thrown==error else "CHECK_FAILED")
                    self.assertEqual("RELAY_OK_C01" in result["output"], thrown==error)

    def test_registered_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            custom=dict(repo=root/"a",checks=CHECKS,red=1,evidence=[])
            other=dict(custom,repo=root/"b",evidence=[dict(id="C01",check=1,contains="test_stock",criterion="stock")])
            app=Workbench(root/"runs",custom,profiles=[other])
            for name in ["a","b","c"]:
                app.registry.items[name]=dict(id=name,name=name,path=str(root/name))
            state=app.state()
            self.assertEqual(set(state["profiles"]),{"a","b"})
            self.assertEqual(state["profiles"]["b"]["evidence"],other["evidence"])
            self.assertIsNone(app.project_profile(root/"c"))
