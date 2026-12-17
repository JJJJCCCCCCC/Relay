"""Build a deterministic standalone target and replay a recorded conversation."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
import tempfile
import sys

from relay.engine import deliver
from relay.workspace import environment, git

HERE = Path(__file__).resolve().parent


def init_demo(dest, source="example"):
    dest.mkdir(parents=True)
    for file in (HERE / source).iterdir():
        if file.is_file() and file.suffix in {".py", ".md"}:
            (dest / file.name).write_bytes(file.read_bytes().replace(b"\r\n", b"\n"))
    git(dest, "init", "-q", "-b", "main")
    git(dest, "add", ".")
    git(dest, "update-index", "--chmod=-x", "--", "README.md", "todo.py", "test_todo.py", "acceptance.py")
    # A fixed commit identity makes --verify work on a fresh machine.
    env = environment()
    for role in ("AUTHOR", "COMMITTER"):
        env.update({f"GIT_{role}_DATE": "2025-01-01T00:00:00Z", f"GIT_{role}_NAME": "Relay Demo",
                    f"GIT_{role}_EMAIL": "demo@example.invalid"})
    subprocess.run(["git", "commit", "-qm", "Pocket List baseline"], cwd=dest, env=env, check=True)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["init", "success", "failure"])
    parser.add_argument("--target", type=Path, default=HERE / ".sandbox" / "todo")
    parser.add_argument("--search", action="store_true", help="init 时创建关键词搜索仓库")
    args = parser.parse_args()
    if args.mode == "init":
        print(init_demo(args.target.resolve(), "example-search" if args.search else "example"))
        return 0
    print("离线演示 · 复用模型回复与演示确认，实际应用补丁并运行两组测试")
    checks = [["python", "-m", "unittest", "-v"], ["python", "acceptance.py"]]
    with tempfile.TemporaryDirectory() as tmp:
        repo = init_demo(Path(tmp) / "todo")
        fixture = Path(tmp) / "model"
        shutil.copytree(HERE / "records" / "live", fixture,
                        ignore=shutil.ignore_patterns("report.json", "*.md", "*.patch"))
        conversation = json.loads((HERE / "records/live/report.json").read_bytes())
        if args.mode == "failure":
            print("注入故障 · 模拟漏掉 open 分支，返回全部记录")
            file = fixture / "03.reply.json"
            reply = json.loads(file.read_bytes())
            before = 'if status == "all":'
            after = 'if status in ("all", "open"):'
            if reply["changes"]["todo.py"].count(before) != 1:
                sys.exit("故障注入点不匹配")
            reply["changes"]["todo.py"] = reply["changes"]["todo.py"].replace(before, after)
            file.write_text(json.dumps(reply), encoding="utf8")
        replies = iter([conversation["dialogue"][0]["user"], "go", "test"])

        def respond(message):
            answer = next(replies)
            print(message + answer)
            return answer

        folder, result = deliver(repo, conversation["need"], checks, HERE / ".runs",
                                 replay=fixture, reader=respond, evidence=conversation["evidence"], red_check=2)
        codes = [r["code"] for r in result["results"]]
        if args.mode == "success" and result["status"] == "passed" and codes == [0, 0]:
            return 0
        if (args.mode == "failure" and result["stage"] == "check" and codes == [0, 1]
                and "FAIL: test_open" in result["results"][-1]["output"]):
            print("已定位预期故障 · test_open")
            return 1
        print(f"与演示预期不一致，请查看 {folder}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
