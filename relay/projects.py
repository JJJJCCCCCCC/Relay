"""Project registry, explicit Git onboarding and revision management for the local UI."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time

from .model import dump
from .policy import assess, clean, history, read_json
from .workspace import baseline, checkout, git, KEY, PRIVATE, protected, valid_path

LIMIT = 32_000_000
IGNORE = (".env*", "*.key", "*.pem", "*.p12", "*.pfx", "node_modules/", "__pycache__/",
          "*.pyc", ".venv/", "venv/", ".idea/", ".vscode/", ".runs/", ".sandbox/",
          "dist/", "build/", "target/", "coverage/", ".pytest_cache/", ".DS_Store")
EXTRAS = {"mdx", "xml", "yaml", "yml", "ini", "cfg", "sh", "gradle", "kt", "tsx",
          "swift", "csv", "svg", "scss", "jsx", "cjs", "mjs", "h", "hpp", "lock"}
BASIC = [["git", "diff", "--cached", "--check"]]
SYNTAX = ["python", "-I", "-B", "-c",
          "import ast,json,pathlib,subprocess; "
          "paths=subprocess.check_output(['git','diff','--cached','--name-only','-z']).decode().split(chr(0)); "
          "items=[pathlib.Path(n) for n in paths if n.endswith(('.py','.json'))]; "
          "[ast.parse(f.read_bytes(),filename=str(f)) if f.suffix=='.py' else json.loads(f.read_bytes()) for f in items]; "
          "print('Syntax checked:',len(items))"]


def pick_directory():
    # Tk owns the event loop of a short-lived separate process, not a server thread.
    code = ("import tkinter as tk, json; from tkinter import filedialog; "
            "w=tk.Tk(); w.withdraw(); w.attributes('-topmost',True); "
            "print(json.dumps(filedialog.askdirectory(parent=w,mustexist=True))); w.destroy()")
    try:
        return json.loads(subprocess.check_output([sys.executable, "-I", "-c", code],
                                                  stderr=subprocess.DEVNULL, timeout=180))
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ValueError("系统目录选择器不可用，请粘贴绝对路径。") from None


def directory(value):
    path = Path(clean(value.strip().strip('"')))
    if not path.is_absolute() or (os.name == "nt" and str(path).startswith("\\\\")):
        raise ValueError("请使用本机文件夹的绝对路径")
    path = path.resolve(strict=True)
    if not path.is_dir() or path.parent == path:
        raise ValueError("请指定项目文件夹，不能选择整个磁盘")
    return path


def child(parent, name):
    name = clean(name.strip(), 90)
    if (not re.fullmatch(r"[\w][\w .-]*", name) or name.endswith(".")
            or not valid_path(name + "/README.md")):
        raise ValueError("项目名称可用中文、字母、数字、空格、下划线或短横线")
    dest = parent / name
    if os.path.lexists(dest):
        raise ValueError("同名文件或目录已存在，请换一个名称")
    return dest


def identity(repo, *args):
    return git(repo, "-c", "user.name=Relay", "-c", "user.email=relay@localhost",
               "-c", "commit.gpgSign=false", *args)


def tree(repo, commit="HEAD"):
    rows = []
    total = 0
    for line in git(repo, "ls-tree", "-rlz", commit).split(b"\0")[:-1]:
        meta, raw = line.split(b"\t", 1)
        mode, kind, oid, length = meta.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError("暂不支持符号链接或 Git 子模块")
        total += int(length)
        name = raw.decode()
        rows.append(dict(name=name, size=int(length), oid=oid.decode(),
                         restricted=not valid_path(name) or int(length)>24000,
                         locked=protected(name)))
    if total > LIMIT or len(rows) > 5000:
        raise ValueError("超出项目上限（32 MB / 5000 个文件）")
    return rows


def snapshot(repo):
    head = git(repo, "rev-parse", "--verify", "HEAD").decode().strip()
    branch = git(repo, "branch", "--show-current").decode().strip()
    return dict(head=head, branch=branch, dirty=bool(git(repo, "status", "--porcelain", "-uall")),
                files=tree(repo, head))


def preview(repo, path, head):
    state = snapshot(repo)
    if state["head"] != head:
        raise ValueError("版本已变化，请刷新文件列表")
    row = next((v for v in state["files"] if v["name"] == path), None)
    if not row or row["restricted"]:
        raise ValueError("仅允许预览已提交的小型非敏感文本文件")
    text = git(repo,"cat-file","blob",row["oid"]).decode("utf8")
    if KEY.search(text) or "\0" in text:
        raise ValueError("敏感内容或二进制文件无法预览")
    return dict(text=text)


def scan(repo):
    """Preview ignores in a throwaway Git dir. Never write the selected folder here."""
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp).resolve()
        git(temp,"init","-q")
        (temp/".git/info/exclude").write_text("\n".join(IGNORE)+"\n",encoding="utf8")
        names = git(repo,"--git-dir="+str(temp/".git"),"--work-tree="+str(repo),
                    "ls-files","--others","--exclude-standard","-z").split(b"\0")[:-1]
    selected, skipped = [], []
    if len(names) > 10000:
        raise ValueError("目录文件过多，请选择更具体的源码目录")
    total = 0
    for raw in names:
        name = raw.decode()
        path = repo / name
        if any(ord(c)<32 for c in name):
            raise ValueError("目录包含不能安全登记的文件名")
        if (path.is_symlink() or getattr(path, "is_junction", lambda: False)()
                or not path.resolve().is_relative_to(repo) or not path.is_file()):
            raise ValueError("存在嵌套仓库、链接或特殊文件，请先整理项目")
        safe = (valid_path(name) or path.suffix.lower()[1:] in EXTRAS
                or path.name in (".gitignore", "Dockerfile", "Makefile", "LICENSE"))
        hidden = any(p.startswith(".") and p != ".gitignore" for p in name.split("/"))
        if (not safe or hidden or PRIVATE.search(name) or path.stat().st_size > 1_000_000):
            skipped.append(name)
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf8")
        except UnicodeDecodeError:
            text = "\0"
        if KEY.search(text) or "\0" in text:
            skipped.append(name)
            continue
        total += len(data)
        if total > LIMIT or len(selected) >= 5000:
            raise ValueError("超出项目上限（32 MB / 5000 个文件）")
        selected.append(dict(name=name,size=len(data),hash=sha256(data).hexdigest()))
    if names and not selected:
        raise ValueError("没有可安全加入 Git 的源码文本，请先手动检查并提交")
    return dict(files=selected, skipped=skipped)


def initialize(repo, files, skipped, new):
    if os.path.lexists(repo/".git"):
        raise ValueError("仓库状态已变化，请重新检查")
    if new:
        (repo/"README.md").write_bytes(("# "+repo.name+"\n").encode())
        (repo/".gitignore").write_bytes(("\n".join(IGNORE)+"\n").encode())
        names = [".gitignore","README.md"]
    else:
        names = [row["name"] for row in files]
    git(repo,"init","-q","-b","main")
    excludes = repo/".git/info/exclude"
    with excludes.open("a", encoding="utf8", newline="\n") as f:
        f.write("\n"+"\n".join(IGNORE)+"\n")
        for path in skipped:
            f.write("/"+re.sub(r"([\\*?\[\] ])",r"\\\1",path)+"\n")
    if names:
        git(repo,"--literal-pathspecs","add","--pathspec-from-file=-","--pathspec-file-nul",
            data=b"\0".join(n.encode() for n in names)+b"\0")
    identity(repo,"commit","-q","--allow-empty","-m","Initialize local project")
    baseline(repo)


def reviewed_patch(task, data):
    r, patch = history(task.folder)
    if (task.data.get("format_only") or not task.done or r["status"] not in ("passed","unverified") or
            r["manifest"] != task.data["manifest"] or r["status"] != task.data["status"]
            or r["base"] != task.data["base"]
            or data.get("manifest") != r["manifest"] or not r.get("results")
            or len(r["results"]) != len(r["commands"])
            or any(item["argv"] != cmd for item,cmd in zip(r["results"],r["commands"]))
            or r["results"] != task.data["results"]
            or any(item["code"] or item["timeout"] for item in r["results"])):
        raise ValueError("只能保存已审阅、命令通过且清单未变的结果")
    rows = assess(r["plan"], r["evidence"], r["results"])
    if r.get("coverage") != rows or (r["status"]=="passed") != all(row["status"]=="MATCHED" for row in rows):
        raise ValueError("证据与交付状态不一致")
    if r["status"]=="unverified" and data.get("acceptDraft") is not True:
        raise ValueError("验收标准未完全覆盖，请先确认仅保存开发版本")
    return r, patch


def save_patch(repo, task, data, fork=False):
    r, patch = reviewed_patch(task, data)
    if baseline(repo) != r["base"]:
        raise ValueError("项目版本已变化，请从当前版本新建任务，或另存为新项目")
    if not fork and not git(repo,"branch","--show-current").strip():
        raise ValueError("当前为分离 HEAD，请先在 Git 中切换到本地分支")
    tracked = {row["name"] for row in tree(repo)}
    for name in r["plan"]["paths"]:
        path = repo/name
        if name not in tracked and os.path.lexists(path):
            raise ValueError(f"本地已有未纳入版本的同名文件，停止写入 {name}")
        if (not path.resolve().is_relative_to(repo) or
                any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
                    for p in (path, *path.parents) if p != repo and p.is_relative_to(repo))):
            raise ValueError("写入路径不安全")
        if path.exists() and not path.stat().st_mode & stat.S_IWUSR:
            raise ValueError("目标为只读文件")
    git(repo,"apply","--check","--index","-",data=patch)
    git(repo,"apply","--index","-",data=patch)
    changed = git(repo,"diff","--cached","--name-only","-z").decode().split("\0")[:-1]
    if not changed or not set(changed).issubset(set(r["plan"]["paths"])):
        raise ValueError("暂存范围变化，未提交。请检查 Git 工作区")
    try:
        identity(repo,"commit","-qm","Relay: "+r["need"][:120],"--only","--",*changed)
    except ValueError as error:
        raise ValueError("改动已写入，提交未完成。请检查 Git 工作区。"+str(error)) from None
    return git(repo,"rev-parse","HEAD").decode().strip()


class Registry:
    def __init__(self, output):
        self.file = Path(output).resolve() / ".projects.json"
        self.items = {}
        self.records = {}
        self.pending = {}
        if self.file.exists():
            saved = read_json(self.file)
            self.items, self.records = saved["projects"], saved["records"]

    def save(self):
        self.file.parent.mkdir(parents=True,exist_ok=True)
        dump(self.file,dict(projects=self.items,records=self.records))

    def repo(self, pid):
        if pid not in self.items:
            raise ValueError("项目未登记")
        expected = self.items[pid]["path"]
        path = directory(expected)
        if str(path)!=expected or not (path/".git").exists():
            raise ValueError("项目路径或仓库已变化，请重新导入")
        return path

    def inspect(self, data):
        mode = data["action"]
        root = directory(data["path"])
        if mode in ("new","fork"):
            root = child(root, data["name"])
            result = {"files":[],"skipped":[]}
        elif mode=="import":
            if root == Path.home().resolve():
                raise ValueError("请选择具体的项目目录")
            if (root/".git").exists():
                if (root/".git").is_symlink():
                    raise ValueError("不接入链接的 .git")
                try:
                    result = dict(snapshot(root), skipped=[])
                except ValueError as exc:
                    raise ValueError("请确认仓库有初始提交且符合快照要求。"+str(exc)) from None
                mode = "existing"
            else:
                result = scan(root)
                mode = "initialize"
        else:
            raise ValueError("无效项目操作")
        if self.file.is_relative_to(root):
            raise ValueError("项目不能包含 Relay 记录目录，请换用 --out")
        if mode != "existing" and any((p/".git").exists() for p in root.parents):
            raise ValueError("选择的路径在其他仓库内部，请选择仓库根目录或独立位置")
        return dict(result, action=mode, path=str(root), task=data.get("task"))

    def prepare(self, data):
        result = self.inspect(data)
        key = secrets.token_hex(16)
        self.pending = {key:(time.monotonic(),data,result)}
        return dict(result, ticket=key)

    def confirm(self, data, tasks):
        ticket = self.pending.pop(data["ticket"], None)
        if not ticket or data.get("confirm") is not True or time.monotonic()-ticket[0]>600:
            raise ValueError("请重新预览并确认项目")
        _, request, info = ticket
        if self.inspect(request) != info:
            raise ValueError("目录内容已变化，请重新预览")
        repo = Path(info["path"])
        mode = info["action"]
        if mode=="new":
            repo.mkdir()
            initialize(repo, [], [], True)
        elif mode=="initialize":
            initialize(repo, info["files"], info["skipped"], False)
        elif mode=="fork":
            task = tasks[info["task"]]
            reviewed_patch(task, data)
            with tempfile.TemporaryDirectory() as tmp:
                if task.pid:
                    origin = self.repo(task.pid)
                elif task.kind == "custom" and task.app.custom:
                    origin = task.app.custom["repo"]
                elif task.kind in ("filter","search","repair_demo"):
                    from demo import init_demo
                    origin = init_demo(Path(tmp).resolve()/"sample",
                                       "example-search" if task.kind=="search" else "example")
                else:
                    raise ValueError("请先登记来源项目")
                checkout(origin,task.data["base"],repo)
                git(repo,"switch","-c","relay-main")
                save_patch(repo,task,data,True)
        pid = next((k for k,v in self.items.items() if Path(v["path"])==repo),None)
        pid = pid or secrets.token_hex(10)
        self.items[pid] = dict(id=pid,name=repo.name,path=str(repo))
        self.save()
        return self.items[pid]

    def remember(self, task):
        if task.folder:
            self.records[task.id] = dict(pid=task.pid,kind=task.kind,fresh=task.fresh,folder=task.folder.name,created=task.created,
                mode=task.mode,manifest=task.data.get("manifest"),status=task.data.get("status"),
                saved=task.saved,base=task.data.get("base"))
            self.save()

    def restore(self, app, cls):
        for uid, item in self.records.items():
            if (item["pid"] and item["pid"] not in self.items) or not re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{8}",item["folder"]):
                continue
            folder = self.file.parent/item["folder"]
            try:
                if folder.is_symlink():
                    continue
                report = read_json(folder/"report.json")
                if item["status"] == "running" and report["status"] == "running":
                    report.update(status="failed", error="服务中断，未继续执行。可复验已有补丁或重新开始。")
                elif item["status"] != "running" and (report["status"] != item["status"] or report.get("manifest") != item["manifest"]):
                    continue
                task = cls(app,item.get("kind","project"),item["mode"],report["need"],None)
                task.fresh=item.get("fresh",False)
                task.id,task.folder,task.pid=uid,folder,item["pid"]
                task.created,task.saved,task.data,task.done=item["created"],item["saved"],report,True
                if report.get("manifest"):
                    task.patch=history(folder)[1].decode()
                app.tasks[uid]=task
            except (OSError,ValueError,KeyError,TypeError):
                continue
