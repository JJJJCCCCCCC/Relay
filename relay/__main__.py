import argparse
from pathlib import Path
import shlex
import sys

from .engine import deliver
from .policy import history, read_json


def main():
    parser = argparse.ArgumentParser(description="Relay | 从需求到可复验的 Git 补丁")
    parser.add_argument("repo", type=Path, help="干净的本地 Git 仓库根目录")
    parser.add_argument("need", nargs="?", help="一句话需求")
    parser.add_argument("--out", type=Path, default=Path(".runs"), help="记录父目录")
    parser.add_argument("--check", action="append", help="可信验收命令，可多次指定，不经过 shell")
    parser.add_argument("--timeout", type=int, default=60, help="每条验收命令的超时秒数")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify", type=Path, help="复验历史补丁与命令，不调用模型")
    group.add_argument("--resume", type=Path, help="从已持久化的补丁重新验收，允许受限修复")
    parser.add_argument("--repairs", type=int, choices=(0, 1, 2), default=0, help="允许向模型反馈验收日志并修复的次数")
    parser.add_argument("--evidence", type=Path, help="由需求方指定的验收证据 JSON")
    parser.add_argument("--image", help="本地已存在的 Docker 镜像，禁止回退到本机")
    parser.add_argument("--bridge", action="store_true", help="通过文件与外部 Coding Agent 交互")
    parser.add_argument("--apply", action="store_true", help="仅复验通过后询问是否把补丁写入工作树")
    parser.add_argument("--red-check", type=int, help="在原始提交上先运行第 N 组验收，要求先失败再通过")
    parser.add_argument("--pin", help="与单独保存的 manifest 摘要核对（verify 或 resume）")
    args = parser.parse_args()
    if args.apply and not args.verify:
        parser.error("--apply 只能和 --verify 一起使用")
    if args.pin and not (args.resume or args.verify):
        parser.error("--pin 需要 --verify 或 --resume")
    evidence = read_json(args.evidence) if args.evidence else []
    if args.verify or args.resume:
        if args.check or args.need or args.evidence or (args.verify and (args.repairs or args.bridge)):
            parser.error("历史模式沿用记录中的命令、需求和证据，verify 不调用模型")
        record, _ = history(args.verify or args.resume)
        if args.pin and record["manifest"] != args.pin:
            parser.error("记录摘要和可信摘要不符")
        need, checks, timeout = record["need"], record["commands"], record["timeout"]
        args.image = args.image or record["image"]
    else:
        need = (args.need or input("想改什么？ ")).strip()
        checks = [shlex.split(s) for s in (args.check or [input("可信验收命令 > ")])]
        timeout = args.timeout
        if not need:
            parser.error("需求不能为空")
    _, report = deliver(args.repo, need, checks, args.out, bridge=args.bridge,
                        guided=True, verify=args.verify, resume=args.resume, repairs=args.repairs,
                        evidence=evidence, image=args.image, timeout=timeout, apply=args.apply, red_check=args.red_check)
    return {"passed": 0, "failed": 1, "cancelled": 2, "unverified": 3}[report["status"]]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, EOFError, TypeError, RecursionError) as error:
        sys.exit(f"无法启动 · {error}")
