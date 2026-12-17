"""Exercise candidate line endings, independent revalidation and genuine whitespace errors."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from demo import init_demo
from relay.engine import deliver
from relay.workspace import git, checkout, context, edit, check
from relay.projects import identity

CHECKS = [["git","diff","--cached","--check"]]
PLAN = dict(scope="add", design="return number", tasks=["implement"], paths=["new.py"],
            criteria=["returns 42"], criterion_ids=["C01"])
BODY = "# example\r\n"*126+"def answer():\r\n    return 42\r\n"


class Endings(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.repo=init_demo(self.root/"project")

    def test_reproduce_old_git_failure(self):
        path=self.repo/"new.py"
        path.write_bytes(BODY.encode())
        git(self.repo,"add","new.py")
        with self.assertRaises(ValueError) as old:
            git(self.repo,"diff","--cached","--check")
        self.assertEqual(str(old.exception).count("trailing whitespace"),128)
        # Same payload, new pipeline, no re-generation.
        notes=[]
        edit(self.repo,{"new.py":""},["new.py"],{"new.py":BODY},endings=notes)
        self.assertEqual(notes,[dict(path="new.py",lines=128,target="LF")])
        self.assertEqual(path.read_bytes(),BODY.replace("\r\n","\n").encode())
        self.assertEqual(git(self.repo,"diff","--cached","--check"),b"")

    def test_new_file_and_verify(self):
        with contextlib.redirect_stdout(io.StringIO()), patch("relay.model.chat",side_effect=[PLAN,{"changes":{"new.py":BODY}}]):
            folder,r=self.first()
            self.assertEqual(r["status"],"unverified",r.get("error","")[:80])
            self.assertEqual(r["line_endings"][0]["lines"],128)
            self.assertNotIn(b"\r", (folder/"changes.patch").read_bytes())
            _,v=deliver(self.repo,"new",CHECKS,self.root,verify=folder,reader=lambda _:"test")
            self.assertEqual(v.get("sha256"),r["sha256"])
            self.assertEqual(v["status"],r["status"])
        self.assertFalse((self.repo/"new.py").exists())

    def first(self):
        answers=iter(["send","go","test"])
        return deliver(self.repo,"new",CHECKS,self.root,reader=lambda _:next(answers))

    def test_existing_and_attributes(self):
        (self.repo/"old.py").write_bytes(b"x=1\r\n")
        (self.repo/".gitattributes").write_bytes(b"dos.py text eol=crlf\nunix.py text eol=lf\n")
        git(self.repo,"add","old.py",".gitattributes")
        identity(self.repo,"commit","-qm","files")
        root=self.root/"copy"
        checkout(self.repo,git(self.repo,"rev-parse","HEAD").decode().strip(),root)
        changes={"old.py":"x=2\n","dos.py":"x=2\n","unix.py":"x=2\r\n","mixed.py":"x=1\r\ny=2\n"}
        edit(root,context(root)[0],list(changes),changes)
        for name in ("old.py","dos.py"):
            self.assertEqual((root/name).read_bytes(),b"x=2\r\n")
        self.assertEqual((root/"unix.py").read_bytes(),b"x=2\n")
        self.assertEqual((root/"mixed.py").read_bytes(),b"x=1\ny=2\n")
        self.assertEqual(check(root,CHECKS[0],10)["code"],0)

    def test_spaces_still_fail(self):
        with self.assertRaises(ValueError) as error:
            edit(self.repo,{},["new.py"],{"new.py":"x=1  \r\n"*128})
        self.assertIn("128",str(error.exception))
        self.assertLess(len(str(error.exception)),400)


    def test_recover_from_implementation_without_replanning(self):
        from relay.web import Task, Workbench
        from relay.model import dump
        from relay.policy import history
        from relay.workspace import baseline
        import json
        app=Workbench(self.root/"runs")
        app.registry.items["p"]=dict(id="p",name="demo",path=str(self.repo))
        original=Task(app,"project","online","new",None)
        original.pid="p"
        original.done=True
        original.folder=app.output/"20260101-010101-1234abcd"
        original.folder.mkdir(parents=True)
        old=dict(status="failed",stage="apply",base=baseline(self.repo),need="new",approved=True,
                 model_turns=6,requirements="42",dialogue=[],plan=PLAN,commands=CHECKS,timeout=30,
                 image=None,evidence=[],events=[],attempts=[],error="new.py:1: trailing whitespace.")
        original.data=old
        dump(original.folder/"report.json",old)
        dump(original.folder/"06.request.json",{"input":dict(phase="implement",guided=True,
             approved=PLAN,requirements="42",dialogue=[],need="new")})
        dump(original.folder/"06.reply.json",{"changes":{"new.py":BODY}})
        app.tasks[original.id]=original
        app.registry.remember(original)
        app=Workbench(app.output)
        app.config=dict(RELAY_API_KEY="dummy",RELAY_MODEL="mock",RELAY_URL="https://example.invalid/v1")
        sample=dict(id="C01",module="new",function="answer",args=[],expected=42)
        for mode in ["format","recover"]:
            with self.subTest(mode=mode),patch("relay.model.chat",return_value={"cases":[sample]}) as model:
                current=Task(app,"project",mode,"new",app.config if mode=="recover" else None,
                             app.tasks[original.id])
                current.pid="p"
                answers=iter(["send","test"] if mode=="recover" else ["test"])
                current.ask=lambda _:next(answers)
                current.run({})
                self.assertEqual(current.data["status"],"passed" if mode=="recover" else "unverified",
                                 current.data.get("error"))
                self.assertEqual(current.data["recovered_from"],original.folder.name)
                self.assertEqual(history(current.folder)[0]["line_endings"][0]["lines"],128)
                if mode=="recover":
                    model.assert_called_once()
                    request=json.loads(model.call_args.args[0][-1]["content"])
                    self.assertEqual(request["phase"],"test_design")
                    self.assertNotIn("\r",request["current"]["new.py"])
                else:
                    model.assert_not_called()
                    self.assertTrue(current.data["format_only"])
                self.assertEqual(app.tasks[original.id].data,old)
        self.assertFalse((self.repo/"new.py").exists())
