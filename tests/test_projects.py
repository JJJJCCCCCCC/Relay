"""Project persistence, consent gates and consecutive feature deliveries."""
import json
from pathlib import Path
import tempfile
import time
from unittest import TestCase
from unittest.mock import patch

from relay.web import Workbench
from relay.projects import baseline


class ProjectTest(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.app = Workbench(self.home/"logs")

    def post(self, route, **kwargs):
        return self.app.post("/api/projects/"+route, kwargs)

    def add(self, path, action="import", name=""):
        plan = self.post("prepare", action=action, path=str(path), name=name)
        return self.post("confirm", ticket=plan["ticket"], confirm=True)

    def test_import_and_preview(self):
        path = self.home/"已有目录"
        path.mkdir()
        (path/"code.py").write_text("a = 1")
        (path/"notes.txt").write_text('password="FAKE_DATA_ONLY"')
        (path/".env").write_text("DUMMY")
        (path/"z.bin").write_bytes(b"\x00\xff")
        pre = self.post("prepare", action="import", path=str(path))
        self.assertFalse((path/".git").exists())
        self.assertEqual([r["name"] for r in pre["files"]],["code.py"])
        (path/"code.py").write_text("a = 2")
        with self.assertRaises(ValueError):
            self.post("confirm", ticket=pre["ticket"],confirm=True)
        self.assertFalse((path/".git").exists())
        item = self.add(path)
        state = self.post("files",pid=item["id"])
        self.assertEqual(self.post("read",pid=item["id"],head=state["head"],name="code.py")["text"],"a = 2")
        for bad in ["../code.py","notes.txt",".env",".git/config"]:
            with self.assertRaises(ValueError):
                self.post("read",pid=item["id"],head=state["head"],name=bad)
        self.assertEqual((path/".env").read_text(),"DUMMY")
        self.assertEqual(baseline(path),state["head"])
        self.assertEqual(self.add(path)["id"],item["id"])
        self.assertEqual(baseline(path),state["head"])

    def test_no_overwrite_and_no_implicit_create(self):
        for name in ["../abc","/wrong","a/b","NUL","logs"]:
            with self.assertRaises(ValueError):
                self.add(self.home,"new",name)
        pre=self.post("prepare",action="new",path=str(self.home),name="safe")
        with self.assertRaises(ValueError):
            self.post("confirm",ticket=pre["ticket"],confirm=False)
        self.assertFalse((self.home/"safe").exists())

    def run_change(self, pid, old, new):
        self.app.config={"RELAY_API_KEY":"dummy-project-test","RELAY_URL":"https://example.invalid/v1/chat/completions",
                         "RELAY_MODEL":"fake"}
        plan=dict(scope="small change",design="module",paths=["app.py"],tasks=["change"],criteria=["works"])
        with patch("relay.model.chat",side_effect=[{"question":"范围？"},{"question":"边界？"},{"summary":"修改变量"},plan,
                dict(changes={"app.py":new}),{"cases":[],"manual":"检查变量值"}]) as model:
            result=self.app.start(dict(kind="project",mode="online",pid=pid,need="write app"))
            task=self.app.tasks[result["id"]]
            deadline=time.monotonic()+70
            actions=[]
            while not task.done:
                if time.monotonic()>deadline:
                    self.fail("timeout")
                row=task.snapshot()
                p=row["prompt"]
                if p and p["id"] not in actions:
                    actions.append(p["id"])
                    task.respond(dict(prompt=p["id"],answer=p["action"]))
                time.sleep(.05)
            self.assertEqual(task.data["status"],"unverified",task.data.get("error"))
            self.assertEqual(len(actions),6)
            payload=json.loads(model.call_args_list[0].args[0][1]["content"])
            self.assertEqual(payload["files"].get("app.py"),old)
            self.assertEqual([r["code"] for r in task.data["results"]],[0,0])
        return task

    def test_two_tasks_persist_and_fork(self):
        item=self.add(self.home,"new","新项目")
        path=Path(item["path"])
        pid=item["id"]
        self.assertTrue((path/"README.md").exists())
        first=self.run_change(pid,None,"x = 1\n")
        self.assertFalse((path/"app.py").exists())
        save=dict(id=first.id,confirm=True,manifest=first.data["manifest"])
        with self.assertRaises(ValueError):
            self.post("save",**save)
        exclude=path/".git/info/exclude"
        original=exclude.read_bytes()
        exclude.write_bytes(original+b"\napp.py\n")
        (path/"app.py").write_text("local-only")
        with self.assertRaisesRegex(ValueError,"同名文件"):
            self.post("save",acceptDraft=True,**save)
        self.assertEqual((path/"app.py").read_text(),"local-only")
        (path/"app.py").unlink()
        exclude.write_bytes(original)
        commit=self.post("save",acceptDraft=True,**save)["commit"]
        self.assertEqual(baseline(path),commit)
        self.app=Workbench(self.home/"logs")
        self.assertEqual(self.app.tasks[first.id].saved,commit)
        second=self.run_change(pid,"x = 1\n","x = 1\ny = 2\n")
        self.assertEqual(second.data["base"],commit)
        (path/"mine.txt").write_text("local")
        save=dict(id=second.id,confirm=True,manifest=second.data["manifest"],acceptDraft=True)
        with self.assertRaises(ValueError):
            self.post("save",**save)
        self.assertEqual((path/"mine.txt").read_text(),"local")
        (path/"mine.txt").unlink()
        second_commit=self.post("save",**save)["commit"]
        self.assertNotEqual(second_commit,commit)
        self.assertEqual((path/"app.py").read_text(),"x = 1\ny = 2\n")
        pre=self.post("prepare",action="fork",path=str(self.home),name="copy",task=first.id)
        copy=self.post("confirm",ticket=pre["ticket"],manifest=first.data["manifest"],confirm=True,acceptDraft=True)
        self.assertEqual((Path(copy["path"])/"app.py").read_text(),"x = 1\n")
        self.assertEqual(baseline(path),second_commit)

    def test_invalid_manifest_cannot_create_directory(self):
        pre=self.post("prepare",action="fork",path=str(self.home),name="invalid",task="live")
        with self.assertRaises(ValueError):
            self.post("confirm",ticket=pre["ticket"],manifest="changed",confirm=True)
        self.assertFalse((self.home/"invalid").exists())

    def test_fork_sample(self):
        pre=self.post("prepare",action="fork",path=str(self.home),name="demo",task="live")
        item=self.post("confirm",ticket=pre["ticket"],manifest=self.app.tasks["live"].data["manifest"],confirm=True)
        self.assertIn("--status",(Path(item["path"])/"todo.py").read_text(encoding="utf8"))
