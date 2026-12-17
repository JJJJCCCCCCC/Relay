"""Exercise the default guided delivery contract without external API calls."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from relay.guided import clarify, sources
from relay.policy import history, read_json
from relay.workspace import check, git, edit, context
from relay.agent import restored_changes

ROOT = Path(__file__).resolve().parents[1]


class GuidedTests(unittest.TestCase):
    def test_minimum_rounds_and_summary_revision(self):
        agent = Mock(side_effect=[{"summary":"too early"},{"question":"scope?"},
                                 {"question":"boundary?"},{"summary":"A"},{"summary":"B"}])
        answers=iter(["filter","strict","change A","confirm"])
        payload={"dialogue":[]}
        report={}
        clarify(agent,payload,report,lambda _:next(answers),None,lambda *_:None,lambda _:None)
        self.assertEqual(report["requirements"],"B")
        self.assertEqual([a.args[0]["phase"] for a in agent.call_args_list],
                         ["clarify","clarify","clarify","requirements","requirements"])

    def test_no_early_plan(self):
        agent=Mock(return_value={"scope":"invalid"})
        with self.assertRaises(ValueError):
            clarify(agent,{"dialogue":[]},{},lambda _:"confirm",None,lambda *_:None,lambda _:None)
        self.assertEqual(agent.call_count,2)

    def test_only_source(self):
        names=["app.py","acceptance.py","src/test_feature.py","tests/x.py","README.md",
               "rules.json","a.spec.ts","spec_items.py","foo_tests.py","main.go"]
        self.assertEqual(set(sources(dict.fromkeys(names,"text"))),{"app.py","main.go"})

    def test_real_case_archive_and_baseline(self):
        folder=ROOT/"evidence/strict"
        from relay.acceptance import compile_cases
        report=read_json(folder/"summary.json")
        patch=(folder/"changes.patch").read_bytes()
        self.assertEqual(len(report["dialogue"]),2)
        self.assertEqual(len(report["plan"]["cases"]),13)
        self.assertEqual(len(report["coverage"]),6)
        report["commands"],_=compile_cases(report["plan"],[],[],10)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"copy"
            git(ROOT,"clone","-q","-b","main",str(ROOT/"evidence/stock-strict.bundle"),str(root))
            files,_=context(root)
            before=check(root,report["commands"][-1],10)
            self.assertEqual(before["code"],1)
            self.assertIn("RELAY_FAIL_",before["output"])
            changes=restored_changes(root,files,patch,report["plan"],git)
            self.assertEqual(edit(root,files,["app.py"],changes),patch)
            cmd=report["commands"][-1]
            self.assertEqual(check(root,cmd,10)["code"],0)
