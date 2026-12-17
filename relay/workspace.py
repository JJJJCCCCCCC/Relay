"""Git snapshots and checks. No commands are accepted from model replies."""
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import threading
import uuid
import time


def environment():
    keep = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "COMSPEC",
            "PATHEXT", "LANG", "LC_ALL", "HOME", "USERPROFILE", "LOCALAPPDATA"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", GIT_TERMINAL_PROMPT="0",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return env


def git(repo, *args, data=None):
    result = sp.run(["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.autocrlf=false", "-c", "core.quotepath=false",
                     *args], cwd=repo, input=data, capture_output=True, timeout=45,
                    env=environment())
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).decode("utf8", "replace").strip() or "Git 操作失败")
    return result.stdout


def baseline(repo):
    repo = repo.resolve()
    if Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() != repo:
        raise ValueError("请传入 Git 仓库根目录")
    if git(repo, "status", "--porcelain"):
        raise ValueError("仓库包含未提交改动，请先处理后重试")
    return git(repo, "rev-parse", "HEAD").decode().strip()


def checkout(repo, base, dest):
    entries = git(repo, "ls-tree", "-rzl", base).split(b"\0")
    if any(row.startswith((b"120000 ", b"160000 ")) for row in entries):
        raise ValueError("暂不支持符号链接或子模块")
    if len(entries) > 5001:
        raise ValueError("快照超过 5000 个文件")
    if sum(int(row.split(b"\t", 1)[0].split()[-1]) for row in entries if row) > 32_000_000:
        raise ValueError("快照超过 32 MB，请选择小型仓库")
    # Export only the current tree and one commit, with no shared objects or hooks.
    dest.mkdir()
    git(dest, "init", "-q")
    pack = git(repo, "pack-objects", "--stdout", "--revs", data=(base + "^{tree}\n").encode())
    git(dest, "unpack-objects", data=pack)
    git(dest, "hash-object", "-w", "-t", "commit", "--stdin", data=git(repo, "cat-file", "commit", base))
    (dest / ".git/shallow").write_bytes((base + "\n").encode())
    git(dest, "checkout", "-q", "--detach", base)


EXTENSIONS = set("py js jsx ts tsx css html rs go java cpp h c cs rb php md txt json toml vue svelte sql".split())
PRIVATE = re.compile(r"secret|credential|auth\.json|\.pem|\.key|private[_-]?key|password|token|\.env|id_rsa", re.I)
KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[\w-]{16,}|gh[pousr]_\w{20,}|"
                 r"""(?i:(?:api[_-]?key|password|access[_-]?key|client[_-]?secret|token)["']?\s*[:=]\s*["']?[^\s,;"'{}]{4,})""")


def valid_path(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w./ -]{1,180}", name):
        return False
    parts = name.split("/")
    return (all(part and not part.startswith((".", " ", "-")) and not part.endswith((" ", "."))
                and not re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?", part)
                for part in parts) and "." in parts[-1] and
            parts[-1].rsplit(".", 1)[1] in EXTENSIONS and not PRIVATE.search(name))


def context(root, allow_empty=False):
    files, skipped = {}, 0
    for raw in git(root, "ls-files", "-z").split(b"\0")[:-1]:
        name = raw.decode("utf8", "replace")
        if valid_path(name) and (root / name).stat().st_size <= 24000:
            try:
                value = (root / name).read_bytes().decode()
            except UnicodeDecodeError:
                pass
            else:
                if "\0" not in value and not KEY.search(value):
                    files[name] = value
                    continue
        skipped += 1
    if not files and not allow_empty:
        raise ValueError("没有可提供给模型的文本文件")
    return files, skipped


def protected(name):
    path = Path(name.lower())
    return (any(p in {"test", "tests", "spec", "specs", "__tests__"} for p in path.parts)
            or path.name in {"acceptance.py", "conftest.py", "pytest.ini", "pyproject.toml",
                             "package.json", "tox.ini", "sitecustomize.py", "usercustomize.py"}
            or bool(re.search(r"(^test[_.]|[_.](test|spec)([_.]|$))", path.name)))


def normalize_endings(root, files, changes):
    """Honor indexed Git attributes before falling back to the original file."""
    raw = git(root, "check-attr", "--cached", "-z", "text", "eol", "--", *changes)
    items = raw.decode().split("\0")[:-1]
    attrs = {name: {} for name in changes}
    for name, key, value in zip(items[::3], items[1::3], items[2::3]):
        attrs[name][key] = value
    notes = []
    for name, body in changes.items():
        original = files.get(name, "")
        attr = attrs[name]
        eol = attr.get("eol") if attr.get("text") != "unset" else None
        if eol not in ("lf", "crlf"):
            eol = "crlf" if "\r\n" in original and original.count("\r\n")==original.count("\n") else "lf"
        count = body.count("\r\n")
        converted = body.count("\n") - count if eol == "crlf" else count
        if converted:
            normalized = body.replace("\r\n","\n")
            changes[name] = normalized.replace("\n","\r\n") if eol=="crlf" else normalized
            notes.append(dict(path=name, lines=converted, target=eol.upper()))
    return notes


def edit(root, files, allowed, changes, *, endings=None):
    if not isinstance(changes, dict) or not 1 <= len(changes) <= 12:
        raise ValueError("应返回 1–12 个文件")
    if len({k.casefold() for k in changes}) != len(changes):
        raise ValueError("文件名大小写冲突")
    for name, body in changes.items():
        if not valid_path(name) or name not in allowed or protected(name):
            raise ValueError(f"文件超出确认范围 {name!r}")
        path = root / name
        if (not path.resolve().is_relative_to(root) or path.is_symlink()
                or (path.exists() and name not in files)):
            raise ValueError(f"路径不可写 {name}")
        if not isinstance(body, str) or not body.strip() or len(body.encode()) > 48000 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", body) or KEY.search(body):
            raise ValueError(f"文件内容不合规 {name}")
    notes = normalize_endings(root, files, changes)
    if endings is not None:
        endings.extend(notes)
    for name, body in changes.items():
        if len(body.encode()) > 48000:
            raise ValueError(f"规范换行后文件过大 {name}")
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode())
    git(root, "add", "--", *changes)
    try:
        git(root, "-c", "core.whitespace=cr-at-eol", "diff", "--cached", "--check")
    except ValueError as exc:
        # Do not spill source lines from git's verbose diagnostics into the UI.
        hits = re.findall(r"(?m)^(.+?):(\d+): trailing whitespace\.", str(exc))
        if hits:
            sample = "、".join(f"{name}:{line}" for name, line in hits[:3])
            raise ValueError(f"Git 检测到 {len(hits)} 处行尾空白，位置示例 {sample}") from None
        raise
    patch = git(root, "diff", "--cached", "--binary", "--no-ext-diff", "--no-color")
    if not patch:
        raise ValueError("没有实际改动")
    return patch


def terminate(proc):
    if os.name == "nt":
        sp.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def command_for(root, argv, image, ident):
    command = list(argv)
    if command == ["git","diff","--cached","--check"]:
        command[1:1] = ["-c","core.whitespace=cr-at-eol"]
    if image:
        if not re.fullmatch(r"[a-z0-9][a-z0-9._:/@-]{0,180}", image) or "," in str(root):
            raise ValueError("容器镜像名或挂载路径不合法")
        return ["docker", "run", "--rm", "--pull=never", "--name", ident, "--network=none",
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                "--user=65534:65534", "--pids-limit=96", "--cpus=1", "--memory=512m",
                "--mount", f"type=bind,src={root},dst=/project,readonly",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/project",
                "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "PYTHONUTF8=1",
                "--entrypoint", command[0], image, *command[1:]]
    if command[0] in ("python", "python3"):
        command[0] = sys.executable
    return command


def check(root, argv, timeout, image=None, stopped=None):
    ident = "relay-" + uuid.uuid4().hex
    command = command_for(root, argv, image, ident)
    start = time.monotonic()
    proc = sp.Popen(command, cwd=root, env=environment(), stdin=sp.DEVNULL,
                    stdout=sp.PIPE, stderr=sp.STDOUT, start_new_session=os.name != "nt")
    tail = bytearray()
    truncated = False

    def drain():
        nonlocal truncated
        with proc.stdout as stream:
            while block := stream.read1(8192):
                tail.extend(block)
                if len(tail) > 32000:
                    truncated = True
                    del tail[:-32000]

    worker = threading.Thread(target=drain, daemon=True)
    worker.start()
    timed_out = False
    try:
        while proc.poll() is None:
            if stopped and stopped():
                break
            remaining = timeout - (time.monotonic() - start)
            if remaining <= 0:
                timed_out = True
                break
            try:
                proc.wait(timeout=max(.01, min(.4 if stopped else 5, remaining)))
            except sp.TimeoutExpired:
                if not stopped and remaining > 5:
                    print(f"  · 验收中 {time.monotonic()-start:.1f}s", flush=True)
    finally:
        if proc.poll() is None:
            terminate(proc)
            if image:
                sp.run(["docker", "rm", "-f", ident], env=environment(), capture_output=True, timeout=15)
        worker.join(1)
    if worker.is_alive():
        raise ValueError("验收进程退出后输出流仍未关闭，请检查后台子进程")
    output = tail.decode("utf8", "replace").replace("\r\n", "\n").replace(str(root), "<repo>")
    return dict(argv=argv, code=proc.returncode, timeout=timed_out, truncated=truncated,
                seconds=round(time.monotonic() - start, 3), output=KEY.sub("[redacted]", output))


def unexpected_files(root):
    """Also inspect ignored files: tests can affect subsequent imports."""
    rows = git(root, "ls-files", "--others", "-z").split(b"\0")
    return [s.decode("utf8", "replace") for s in rows if s and not s.endswith(b".pyc")]
