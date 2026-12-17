"""Local, single-user Relay workbench. Run python -m relay.web."""
import argparse
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import urllib.error
import shlex
import tempfile
import threading
import time
from urllib.parse import urlsplit
import webbrowser

from demo import init_demo
from . import model
from .engine import deliver, Cancelled, quiet_console
from .policy import clean, decode, history, read_json, validate_checks, validate_evidence
from .workspace import baseline, checkout
from . import projects

BASE = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "ui"
BUILTINS = {"live": "filter", "fault": "fault", "search": "search", "repaired": "filter"}
SAMPLES = {"filter": "live", "search": "search", "fault": "fault", "repair_demo":"fault"}
ARTIFACTS = {"report.json", "review.md", "changes.patch"}


def parse_config(body):
    url = clean(body["url"].strip(), 500)
    model_id = clean(body["model"].strip(), 140)
    key = body["key"].strip()
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.fragment or parsed.query or "\\" in url or any(x.isspace() for x in url)):
        raise ValueError("请输入不含凭据和查询参数的 HTTPS 地址")
    url = url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    if not 8 <= len(key) <= 1024 or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("API Key 为空或格式不正确")
    if key in url or key in model_id:
        raise ValueError("请只在密钥栏填写 API Key")
    return dict(RELAY_API_KEY=key, RELAY_URL=url, RELAY_MODEL=model_id)


def public(config):
    return {"url": config["RELAY_URL"], "model": config["RELAY_MODEL"]} if config else None


def probe(config):
    token = model.session.set(dict(config, timeout=25))
    try:
        answer = model.request_once([{"role":"user","content":'Return only this JSON object: {"ok":true}'}])
        if answer.get("ok") is not True:
            raise ValueError("服务已响应，但未返回预期 JSON")
    except urllib.error.HTTPError as error:
        hint = "请求限流，请稍后重试或检查配额" if error.code == 429 else "模型服务暂时不可用"
        raise ValueError(f"模型请求失败 HTTP {error.code}，{hint}") from None
    except Exception as error:
        if isinstance(error, ValueError) and str(error).startswith("模型请求失败 HTTP"):
            raise
        reason = getattr(error,"reason",error)
        if isinstance(reason,TimeoutError):
            raise ValueError("本地服务正常，但模型接口等待超时。请检查网络、代理和服务地址。") from None
        if isinstance(error,(urllib.error.URLError, ConnectionError)):
            raise ValueError("本地服务正常，但连接不到模型接口。请检查服务地址、网络、代理和证书。") from None
        raise ValueError("模型未返回预期的 JSON。请检查模型名称、完整接口地址及 JSON 支持。") from None
    finally:
        model.session.reset(token)


def read_patch(path):
    file = path / "changes.patch"
    if not file.is_file() or file.is_symlink() or file.stat().st_size > 2_000_000:
        return ""
    return file.read_text(encoding="utf8", errors="replace")


def recoverable(task):
    r = task.data
    return bool(task.done and task.pid and task.folder and task.mode=="online"
                and r.get("status")=="failed" and r.get("stage")=="apply"
                and r.get("approved") is True and not r.get("attempts")
                and not task.patch and r.get("model_turns")
                and ("trailing whitespace" in r.get("error","") or "行尾空白" in r.get("error","")))


def saved_candidate(task):
    if not recoverable(task) or task.folder.is_symlink():
        raise ValueError("当前任务没有可恢复的首次生成记录")
    r = read_json(task.folder/"report.json")
    if r != task.data or type(r["model_turns"]) is not int or not 1 <= r["model_turns"] <= 32:
        raise ValueError("原任务记录已变化，无法继续")
    prefix = f"{r['model_turns']:02}"
    request = read_json(task.folder/(prefix+".request.json"))["input"]
    if (request.get("phase")!="implement" or request.get("guided") is not True
            or request.get("approved")!=r["plan"] or request.get("need")!=task.need
            or request.get("requirements")!=r.get("requirements")
            or request.get("dialogue")!=r.get("dialogue")):
        raise ValueError("模型请求与原已确认方案不一致")
    return dict(report=r, folder=task.folder.name, reply=read_json(task.folder/(prefix+".reply.json")))


class Task:
    def __init__(self, app, kind, mode, need, config, previous=None):
        self.app, self.kind, self.mode, self.need = app, kind, mode, need
        self.id = secrets.token_hex(8)
        self.created = time.time()
        self.previous = previous
        self.pid, self.saved = None, None
        self.config = config
        self.guard = threading.Condition()
        self.stop = threading.Event()
        self.answer = self.waiting = self.folder = None
        self.done = False
        self.rev = 0
        self.data = {"status":"running", "need":need, "stage":"start", "events":[], "results":[]}
        self.files, self.proposal, self.patch = [], {}, ""
        self.recorded = ""
        self.fresh = False
        self.replay = mode == "offline"

    def snapshot(self, brief=False):
        with self.guard:
            r = {"fresh":self.fresh, "id": self.id, "pid":self.pid, "saved":self.saved,
                 "project":self.app.registry.items[self.pid]["name"] if self.pid else None, "kind":self.kind, "mode":self.mode, "need":self.need,
                 "created":self.created, "status":self.data["status"] if self.done else "running",
                 "done":self.done, "rev":self.rev, "stage":self.data["stage"]}
            if not brief:
                r.update(recoverable=recoverable(self),report=self.data, prompt=self.waiting, files=self.files,
                         proposal=self.proposal, patch=self.patch,
                         model=public(self.config), cancelling=self.stop.is_set(),
                         folder=self.folder.name if self.folder else None)
            return r

    def notify(self, event, data):
        with self.guard:
            if event == "proposal":
                self.proposal = data
            if event == "files":
                self.files = data
            if event == "progress":
                self.folder, report = data
                self.data = copy.deepcopy(report)
                if report["stage"] == "review":
                    self.patch = read_patch(self.folder)
            self.rev += 1

        if event == "progress" and self.data["stage"] == "snapshot":
            with self.app.lock:
                self.app.registry.remember(self)

    def ask(self, message):
        if "confirm" in message:
            action = "confirm"
        elif "send" in message:
            action = "send"
        elif "test" in message:
            action = "test"
        elif "go" in message:
            action = "go"
        else:
            action = "clarify"
        with self.guard:
            self.answer = None
            self.waiting = dict(id=secrets.token_hex(8), action=action,
                                example=self.recorded if action=="clarify" and self.replay else "")
            self.rev += 1
            if not self.guard.wait_for(lambda:self.answer is not None or self.stop.is_set(), timeout=1800):
                self.stop.set()
            self.waiting = None
            self.rev += 1
            if self.stop.is_set():
                raise Cancelled()
            return self.answer

    def respond(self, data):
        with self.guard:
            if self.done:
                raise ValueError("任务已结束")
            if data.get("cancel") is True:
                self.stop.set()
            else:
                if not self.waiting or self.waiting["id"] != data["prompt"] or self.answer is not None:
                    raise ValueError("确认已失效，请刷新当前任务")
                action = self.waiting["action"]
                value = clean(data["answer"].strip())
                if action in ("test","send") and value != action:
                    raise ValueError("确认无效")
                if self.replay and value != (self.recorded if action == "clarify" else action):
                    raise ValueError("离线回放只能使用存档的回答。请切换在线模型修改需求。")
                self.answer = value
            self.rev += 1
            self.guard.notify_all()

    def run(self, options):
        quiet_token = quiet_console.set(True)
        token = model.session.set(self.config)
        try:
            recovery = saved_candidate(self.previous) if self.mode in ("format","recover") else None
            with tempfile.TemporaryDirectory(prefix="relay-ui-") as temp:
                if self.pid:
                    repo = self.app.registry.repo(self.pid)
                    profile = self.app.project_profile(repo)
                    if self.previous or self.fresh:
                        origin = repo
                        repo = Path(temp).resolve()/"original"
                        checkout(origin, self.previous.data["base"] if self.previous else profile["base"], repo)
                    checks = [*projects.BASIC, projects.SYNTAX]
                    if options.get("unitTests") is True:
                        checks.append(["python","-m","unittest","-v"])
                    evidence, red = [], None
                    custom = profile
                    if custom:
                        checks, evidence, red = custom["checks"], custom["evidence"], custom["red"]
                    elif options.get("acceptance"):
                        profile = options["acceptance"]
                        checks, evidence, red = profile["checks"], profile["evidence"], profile.get("red")
                elif self.kind == "custom":
                    if not self.app.custom:
                        raise ValueError("请用原仓库启动工作台后复验")
                    repo = self.app.custom["repo"]
                    if self.previous:
                        original = repo
                        repo = Path(temp).resolve()/"original"
                        checkout(original,self.previous.data["base"],repo)
                    checks, evidence = self.app.custom["checks"], self.app.custom["evidence"]
                    red = self.app.custom["red"]
                else:
                    search = self.kind == "search"
                    repo = init_demo(Path(temp).resolve() / "project", "example-search" if search else "example")
                    checks = [["python","-m","unittest","-v"],["python","acceptance.py"]]
                    evidence = read_json(BASE / ("search-evidence.json" if search else "evidence.json"))
                    red = 2
                if self.fresh and not self.pid and not self.previous:
                    original = repo
                    repo = Path(temp).resolve()/"exercise"
                    checkout(original,self.app.custom["base"],repo)
                if (self.mode == "online" and (self.pid or self.kind=="custom")
                        and options.get("practiceRules",False) is False):
                    exercise = profile if self.pid else self.app.custom
                    if (exercise and exercise.get("base") and checks == [
                            ["python","-m","unittest","-v","test_base"],
                            ["python","-m","unittest","-v","test_feature"]]):
                        checks, evidence, red = checks[:1], [], None
                replay = verify = repair_demo = None
                image = options.get("image") or None
                timeout = options.get("timeout",60)
                if recovery:
                    old = recovery["report"]
                    timeout, image = old["timeout"], old["image"]
                    if self.mode=="format":
                        checks, evidence, red = [*projects.BASIC,projects.SYNTAX], [], None
                    else:
                        checks, evidence, red = old["commands"], old["evidence"], old.get("red_check")
                elif self.previous:
                    verify = self.previous.folder
                    record, _ = history(verify)
                    if record["manifest"] != self.previous.data["manifest"]:
                        raise ValueError("交付记录已变化")
                    checks, timeout, image = (record[k] for k in ("commands","timeout","image"))
                    red = record.get("red_check")
                if self.replay:
                    replay = BASE / "records" / SAMPLES[self.kind]
                    if self.kind == "repair_demo":
                        repair_demo = dict(sha256=history(replay)[0]["sha256"],
                                           reply=read_json(BASE/"records/repaired/01.reply.json"))
                    self.recorded = read_json(replay/"report.json")["dialogue"][0]["user"]
                folder, report = deliver(repo, self.need, checks, self.app.output,
                    replay=replay, reader=self.ask, evidence=evidence, verify=verify, timeout=timeout,
                    image=image, red_check=red, guided=self.mode in ("online","recover"), repair_demo=repair_demo, recovery=recovery,
                    repairs=options.get("repairs",1) if self.mode in ("online","recover") else int(bool(repair_demo)),
                    notify=self.notify, stopped=self.stop.is_set, project=bool(self.pid))
                with self.guard:
                    self.folder, self.data = folder, report
                    self.patch = read_patch(folder)
        except Exception as error:
            with self.guard:
                self.data = dict(self.data, status="failed", error=str(error)[:600])
        finally:
            model.session.reset(token)
            quiet_console.reset(quiet_token)
            with self.app.lock:
                try:
                    self.app.registry.remember(self)
                except OSError:
                    self.data["saveWarning"] = "项目记录索引未保存，运行目录仍在本机"
            with self.guard:
                self.config = None
                self.done = True
                self.waiting = None
                self.rev += 1


class Workbench:
    def __init__(self, output, custom=None, profiles=()):
        self.profiles = {p["repo"]: p for p in profiles}
        if custom:
            self.profiles[custom["repo"]] = custom
        self.output, self.custom = output, custom
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.tasks = {}
        self.registry = projects.Registry(output)
        self.config = None
        if os.getenv("RELAY_MODEL") and os.getenv("RELAY_API_KEY"):
            self.config = parse_config(dict(model=os.environ["RELAY_MODEL"], key=os.environ["RELAY_API_KEY"],
                                            url=model.endpoint()))
        for name, kind in BUILTINS.items():
            folder = BASE/"records"/name
            report, _ = history(folder)
            task = Task(self, kind, "sample", report["need"], None)
            task.id, task.data, task.done, task.folder = name, report, True, folder
            task.patch = read_patch(folder)
            from datetime import datetime
            task.created = datetime.fromisoformat(report["events"][0]["time"]).timestamp()
            self.tasks[name] = task
        self.registry.restore(self,Task)

    def project_profile(self, repo):
        return self.profiles.get(repo)

    def state(self):
        with self.lock:
            tasks = sorted([task.snapshot(True) for task in self.tasks.values()],
                           key=lambda t:t["created"], reverse=True)
            custom = None
            if self.custom:
                custom = dict(self.custom, repo=str(self.custom["repo"]))
            profiles = {}
            for pid, item in self.registry.items.items():
                profile = self.project_profile(Path(item["path"]))
                if profile:
                    profiles[pid] = {key: profile[key] for key in ("checks","evidence","red","base") if key in profile}
            return dict(tasks=tasks, profiles=profiles, config=public(self.config), custom=custom, projects=list(self.registry.items.values()),
                        samples={kind: {"need": self.tasks[k].need, "checks":self.tasks[k].data["commands"],
                                  "evidence":self.tasks[k].data["evidence"]} for kind,k in SAMPLES.items()})

    def start(self, data):
        with self.lock:
            if any(not t.done for t in self.tasks.values()):
                raise ValueError("已有任务进行中，请先继续或取消")
            mode = data["mode"]
            if mode not in ("verify", "offline", "online","recover","format"):
                raise ValueError("请选择运行模式")
            previous = None
            if mode in ("recover","format"):
                previous = self.tasks[data["id"]]
                if not recoverable(previous):
                    raise ValueError("只能恢复存在换行或行尾空白错误的已确认项目任务")
                if mode=="recover" and not self.config:
                    raise ValueError("继续生成业务验收用例前请连接模型")
                kind, need = previous.kind, previous.need
            elif mode == "verify":
                previous = self.tasks[data["id"]]
                if not previous.done or not previous.patch:
                    raise ValueError("没有可复验的补丁")
                kind, need = previous.kind, previous.need
            else:
                kind = data["kind"]
                if kind=="project":
                    if mode!="online":
                        raise ValueError("本地项目需使用在线模型")
                    self.registry.repo(data["pid"])
                elif kind not in SAMPLES and not (kind=="custom" and self.custom):
                    raise ValueError("请先注册本地仓库")
                if mode == "offline":
                    if kind == "custom":
                        raise ValueError("离线演示只可用于内置仓库")
                    need = self.tasks[SAMPLES[kind]].need
                else:
                    if kind in ("fault","repair_demo") or not self.config:
                        raise ValueError("请先连接模型并选用有效仓库")
                    need = clean(data["need"].strip())
            if mode == "online" and kind == "project" and data.get("acceptance") is not None:
                profile = data["acceptance"]
                if not isinstance(profile, dict) or set(profile) - {"checks","evidence","red"}:
                    raise ValueError("验收配置需要 checks、evidence 和可选的 red")
                validate_checks(profile.get("checks"), data.get("timeout",60))
                validate_evidence(profile.get("evidence"), profile["checks"])
                red = profile.get("red")
                if red is not None and (type(red) is not int or not 1 <= red <= len(profile["checks"])):
                    raise ValueError("基线检查序号越界")
            task = Task(self, kind, mode, need, self.config if mode in ("online","recover") else None, previous)
            if kind=="project":
                task.pid = previous.pid if previous else data["pid"]
            if previous:
                task.fresh = previous.fresh
            if mode=="online" and data.get("fresh") is True:
                profile = self.project_profile(self.registry.repo(task.pid)) if task.pid else self.custom if kind=="custom" else None
                if not profile or not profile.get("base"):
                    raise ValueError("当前项目未配置练习基线")
                task.fresh = True
            self.tasks[task.id] = task
            threading.Thread(target=task.run, args=(data,), daemon=True).start()
            return task.snapshot()

    def post(self, path, data):
        if path == "/api/projects/pick":
            return dict(path=projects.pick_directory())
        if path.startswith("/api/projects/"):
            with self.lock:
                if path=="/api/projects/files":
                    return projects.snapshot(self.registry.repo(data["pid"]))
                if path=="/api/projects/read":
                    return projects.preview(self.registry.repo(data["pid"]),data["name"],data["head"])
                if any(not t.done for t in self.tasks.values()):
                    raise ValueError("请先完成或取消当前任务")
                if path=="/api/projects/prepare":
                    return self.registry.prepare(data)
                if path=="/api/projects/confirm":
                    return self.registry.confirm(data,self.tasks)
                if path=="/api/projects/save":
                    task = self.tasks[data["id"]]
                    if task.fresh or not task.pid or task.saved or data.get("confirm") is not True:
                        raise ValueError("请确认保存尚未提交的本地项目版本")
                    repo = self.registry.repo(task.pid)
                    task.saved = projects.save_patch(repo,task,data)
                    task.rev+=1
                    self.registry.remember(task)
                    return {"commit":task.saved,"pid":task.pid}
        if path == "/api/start":
            return self.start(data)
        if path == "/api/respond":
            task = self.tasks[data["id"]]
            task.respond(data)
            return task.snapshot()
        if path == "/api/connect":
            config = parse_config(data)
            probe(config)
            with self.lock:
                self.config = config
            return public(config)
        if path == "/api/disconnect":
            with self.lock:
                self.config = None
            return {"ok":True}
        raise ValueError("未知请求")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", code=200, download=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        app = self.server.app
        host = self.headers.get("Host", "")
        path = self.path
        if host != f"127.0.0.1:{self.server.server_port}":
            return self.send({"error":"请从启动链接进入"},code=403)
        if self.command == "GET" and path in ("/reports/success.html","/reports/failure.html","/reports/line-endings.html","/reports/case.css"):
            mime = "text/css" if path.endswith(".css") else "text/html"
            return self.send((BASE/path[1:]).read_bytes(),mime)
        if self.command == "GET" and path in ("/","/app.js","/ui.css"):
            name, mime = {"/":("index.html","text/html"),"/app.js":("app.js","application/javascript"),
                          "/ui.css":("ui.css","text/css")}[path]
            return self.send((STATIC/name).read_bytes().replace(b"__WEB_TOKEN__",app.token.encode()),mime)
        if not secrets.compare_digest(self.headers.get("X-Relay", ""),app.token):
            return self.send({"error":"会话已过期，请刷新页面"},code=403)
        if self.command == "POST":
            if (self.headers.get("Origin") != "http://"+host or
                    self.headers.get_content_type() != "application/json"):
                return self.send({"error":"仅接受本机页面请求"},code=403)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 50000:
                return self.send({"error":"请求大小错误"},code=400)
            data = decode(self.rfile.read(length))
            return self.send(app.post(path, data))
        if path == "/api/health":
            return self.send({"ok": True})
        if path == "/api/state":
            return self.send(app.state())
        if path.startswith("/api/task/"):
            parts = path.split("/")
            task = app.tasks[parts[3]]
            if len(parts)==4:
                return self.send(task.snapshot())
            if len(parts)==5 and parts[4] in ARTIFACTS and task.done and task.folder:
                file = task.folder/parts[4]
                if file.is_file() and not file.is_symlink():
                    return self.send(file.read_bytes(),"application/octet-stream",download=parts[4])
        return self.send({"error":"未找到记录"}, code=404)

    def do_GET(self):
        try:
            self.dispatch()
        except (ConnectionError, TimeoutError):
            pass
        except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError) as err:
            self.send({"error":str(err) if isinstance(err,ValueError) else "请求无效或记录不存在"},code=400)
        except Exception:
            self.send({"error":"本地服务异常，请查看任务目录"},code=500)

    do_POST = do_GET


def serve(port=8765, custom=None, output=None, profiles=()):
    class LocalServer(ThreadingHTTPServer):
        allow_reuse_address = os.name != "nt"

        def server_bind(self):
            if os.name == "nt":
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()
    httpd = LocalServer(("127.0.0.1", port), Handler)
    httpd.app = Workbench(output or BASE/".runs", custom, profiles)
    return httpd


def main():
    parser = argparse.ArgumentParser(description="Relay 本地交付工作台")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--open",action="store_true",help="启动后打开浏览器")
    parser.add_argument("--repo",type=Path,help="额外授权的 Git 仓库根目录")
    parser.add_argument("--check",action="append",help="自有仓库验收命令，可重复指定")
    parser.add_argument("--evidence",type=Path)
    parser.add_argument("--project-evidence", action="append", nargs=2, type=Path,
                        metavar=("REPO","JSON"), help="已知项目导入时沿用启动命令并使用指定证据")
    parser.add_argument("--practice-base",action="append",nargs=2,metavar=("PATH","SHA"))
    parser.add_argument("--red-check",type=int)
    parser.add_argument("--out",type=Path,default=BASE/".runs")
    args=parser.parse_args()
    custom=None
    profiles=[]
    if args.project_evidence and not args.repo:
        parser.error("--project-evidence 需搭配 --repo 使用")
    if args.repo:
        if not args.check:
            parser.error("自有仓库需要 --check")
        repo = args.repo.resolve()
        if args.out.resolve().is_relative_to(repo):
            parser.error("请通过 --out 指定目标仓库外的记录目录")
        baseline(repo)
        checks=[shlex.split(arg) for arg in args.check]
        evidence=read_json(args.evidence) if args.evidence else []
        validate_checks(checks,60)
        validate_evidence(evidence,checks)
        custom=dict(repo=repo,checks=checks,evidence=evidence,red=args.red_check)
        for path, rule_file in args.project_evidence or []:
            if path.resolve() != path.absolute() or not path.is_dir():
                parser.error("项目证据目录无效")
            rules = read_json(rule_file)
            validate_evidence(rules,checks)
            profiles.append(dict(custom, repo=path.resolve(), evidence=rules))
    for path, sha in args.practice_base or []:
        profile = next((p for p in [custom,*profiles] if p and p["repo"]==Path(path).resolve()),None)
        if not profile or len(sha)!=40 or any(c not in "0123456789abcdef" for c in sha):
            parser.error("练习基线需要已配置的项目和完整提交 SHA")
        profile["base"]=sha
    try:
        server = serve(args.port,custom,args.out.resolve(),profiles)
    except OSError as error:
        if not args.open or error.errno not in (48,98,10048,10013):
            raise
        server = serve(0,custom,args.out.resolve(),profiles)
        print("指定端口已被占用，请使用本次新打开的页面。",flush=True)
    with server as httpd:
        url=f"http://127.0.0.1:{httpd.server_port}/"
        print(f"Relay   {url}   按 Ctrl+C 停止服务",flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
