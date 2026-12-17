"""State transitions and the human confirmation gates."""
from datetime import datetime, timezone
from contextvars import ContextVar
from hashlib import sha256
import json
import stat
from pathlib import Path
import re
import tempfile
import uuid

import os
import platform
from .acceptance import GUIDE, compile_cases
from .guided import clarify, sources, design_tests
from .agent import Agent, initial, merge, restored_changes
from .policy import clean, assess, digest, history, protect_checks, validate, validate_checks, validate_evidence
from .review import write_review
from .model import Model, dump, endpoint
from urllib.parse import urlsplit
from .workspace import baseline, checkout, check, context, edit, git, unexpected_files


quiet_console = ContextVar("quiet_console", default=False)


class Cancelled(Exception):
    pass


def show(text):
    if quiet_console.get():
        return
    # Never render ANSI escape sequences from the model or the tested process.
    print(re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "�", str(text)), flush=True)



def describe(plan, checks):
    show("\n  范围  " + plan["scope"] + "\n  设计  " + plan["design"])
    for key, label in [("tasks", "任务"), ("criteria", "验收"), ("paths", "文件")]:
        for i, value in enumerate(plan[key], 1):
            show(f"  {label} {i}  {value}")
    if plan.get("cases"):
        show("  业务用例 " + json.dumps(plan["cases"], ensure_ascii=False))
    for argv in checks:
        show("  执行  " + json.dumps(argv, ensure_ascii=False))


def negotiate(ask, payload, checks, prompt, notify=None, *, repairs=0, event=None):
    correction = {}
    remaining = repairs
    for turn in range(8):
        plan = ask(dict(phase="plan", **payload, **correction))
        correction = {}
        if isinstance(plan.get("question"), str) and plan["question"].strip():
            show("  ? " + clean(plan["question"]))
            if notify:
                notify("proposal", plan)
            reply = prompt("补充需求（/cancel 取消）")
        else:
            try:
                plan = dict(plan)
                if "criteria_ids" in plan:
                    alias = plan.pop("criteria_ids")
                    if plan.setdefault("criterion_ids", alias) != alias:
                        raise ValueError("criterion_ids 和 criteria_ids 冲突，请仅返回 criterion_ids")
                if payload.get("guided"):
                    if set(plan) - {"scope","tasks","design","criteria","paths","criterion_ids"}:
                        raise ValueError("方案阶段只返回 scope、tasks、design、criteria、paths；改动后再生成 cases")
                    if isinstance(plan.get("criteria"),list):
                        plan.setdefault("criterion_ids",[f"C{i+1:02}" for i in range(len(plan["criteria"]))])
                validate(plan)
                protect_checks(plan, checks)
                rules = payload.get("evidence", [])
                validate_evidence(rules, checks, plan)
                preview, bindings = compile_cases(plan, checks, rules, 60)
                protect_checks(plan, preview)
            except ValueError as exc:
                if not remaining or turn == 7:
                    raise
                remaining -= 1
                correction = dict(plan_error=str(exc), rejected_plan=plan,
                                  instruction="请根据 plan_error 修正方案，返回完整 plan，保留用户需求和预设证据。")
                if event:
                    event("plan", f"方案校验失败，重新规划 {repairs-remaining}/{repairs} · {exc}")
                continue
            pending = [r["criterion"] for r in assess(plan, bindings, []) if "check" not in r and not payload.get("guided")]
            if pending:
                show("  需人工核实 " + "、".join(pending))
            if notify:
                notify("proposal", dict(plan, pending=pending, bindings=bindings))
            describe(plan, preview)
            reply = prompt("输入 go 确认，或说明要修改的地方（/cancel 取消）")
            if reply == "go":
                return plan
        payload["dialogue"].append(dict(assistant=plan, user=reply))
    raise ValueError("已达 8 轮上限，请缩小需求后重新开始")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def deliver(repo, need, checks, output, *, bridge=False, replay=None, timeout=60,
            reader=input, verify=None, resume=None, repairs=0, evidence=None, image=None, apply=False,
            red_check=None, notify=None, stopped=None, project=False, guided=False, repair_demo=None, recovery=None):
    repo, output = Path(repo).resolve(), Path(output).resolve()
    if recovery and (verify or resume or replay or bridge):
        raise ValueError("恢复候选改动不可与其他历史模式混用")
    if recovery and not guided:
        repairs = 0
    if output.is_relative_to(repo):
        raise ValueError("运行记录必须存放在目标仓库外，请指定 --out")
    folder = output / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    clean(need)
    validate_checks(checks, timeout)
    if not 0 <= repairs <= 2:
        raise ValueError("修复上限须为 0–2")
    folder.mkdir(parents=True, mode=0o700)
    guided = guided and not (verify or replay or resume)
    model = Model(folder, bridge, replay)
    report = dict(status="running", source="verify" if verify else model.label, need=need,
                  schema=2, commands=checks, timeout=timeout, events=[], results=[], attempts=[],
                  image=image, red_check=red_check, evidence=[] if evidence is None else evidence)
    show(f"\n  RELAY  /  {report['source']}\n  记录  {folder}")

    def event(stage, message):
        if report["status"] == "running" and stopped and stopped():
            raise Cancelled()
        report["stage"] = stage
        report["events"].append(dict(time=now(), stage=stage, detail=message))
        dump(folder / "report.json", report)
        if notify:
            notify("progress", (folder, report))
        show(f"\n[{stage}] {message}")

    def prompt(message):
        reply = reader(message + " > ").strip()
        if reply in ("", "/cancel"):
            raise Cancelled()
        clean(reply)
        report["events"].append(dict(time=now(), stage=report["stage"], prompt=message, answer=reply))
        dump(folder / "report.json", report)
        return reply

    try:
        event("snapshot", "检查仓库并锁定基线")
        if os.getenv("RELAY_REQUIRE_CONTAINER") == "1" and not image:
            raise ValueError("当前服务强制容器隔离，请指定已安装的 Docker 镜像")
        report["environment"] = dict(python=platform.python_version(), system=platform.system(),
                                     git=git(repo, "--version").decode().strip(), image=image)
        base = report["base"] = baseline(repo)
        if recovery:
            old = recovery["report"]
            if base != old["base"] or need != old["need"] or image != old["image"]:
                raise ValueError("原任务基线、需求或容器配置已改变")
            validate(old["plan"])
            protect_checks(old["plan"], checks)
            report.update(recovered_from=recovery["folder"], dialogue=old["dialogue"],
                          requirements=old["requirements"], plan=old["plan"], approved=True)
            if not guided:
                report["source"] = "format"
                report["format_only"] = True
        if verify or resume:
            event("verify", "核对历史清单、补丁及基线")
            original, saved = history(verify or resume)
            if (base != original["base"] or need != original["need"] or checks != original["commands"]
                    or timeout != original["timeout"]):
                raise ValueError("历史仓库、命令或需求不匹配")
            if original["image"] and image != original["image"]:
                raise ValueError("不可降低或改变容器隔离条件")
            if original.get("environment") and original["environment"] != report["environment"]:
                event("verify", "复验环境与原记录不同，请对照 environment")
            if original.get("format_only"):
                report["format_only"] = True
            prior_red = original.get("red_check")
            if prior_red is not None and red_check not in (None, prior_red):
                raise ValueError("不可替换已绑定的基线检查")
            report.update(evidence=original["evidence"], parent=original["manifest"],
                          red_check=red_check if red_check is not None else prior_red)
        red_check = report["red_check"]
        if red_check is not None and (type(red_check) is not int or not 1 <= red_check <= len(checks)):
            raise ValueError("基线检查序号超出范围")
        rules = report["evidence"]
        validate_evidence(rules, checks)
        show("  隔离  " + (image or "本机临时副本，命令拥有当前用户权限"))
        for r in rules:
            show(f"  标准  {r['criterion']}  →  第 {r['check']} 组需含 {r['contains']!r}")
        with tempfile.TemporaryDirectory(prefix="relay-") as tmp:
            root = Path(tmp).resolve() / "source"
            checkout(repo, base, root)
            files, skipped = context(root, allow_empty=project)
            if not replay and not verify:
                terms = set(re.findall(r"[a-zA-Z_]\w{2,}|[\u4e00-\u9fff]{2,}", need.casefold()))
                terms = sorted(terms, key=lambda term: (-len(term), term))[:20]
                def relevance(name):
                    body = files[name].casefold()
                    return sum(5*(term in name.casefold()) + (term in body) for term in terms)
                files = {k: files[k] for k in sorted(files, key=relevance, reverse=True)}
            if guided or recovery:
                files = sources(files)
            if notify:
                notify("files", list(files))
            payload = dict(need=need, files=initial(files), dialogue=[], checks=checks,
                           evidence=rules, catalog=list(files)[:100], file_count=len(files))
            if not replay and (project or not rules or any("id" in r for r in rules)):
                payload["acceptance_guidance"] = GUIDE
            if project and not rules:
                payload["project_guidance"] = ("这是可连续迭代的本地项目。只有 README 或目录为空时，根据需求创建实际可运行的源码，"
                   "可新增文件。先澄清必要信息。禁止改测试、依赖清单和隐藏文件。"
                   "内置命令只做基础检查，验收标准仍应具体反映业务行为。")
            if guided:
                payload = dict(guided=True,need=need,files=initial(files),catalog=list(files)[:100],
                               file_count=len(files),dialogue=[])
            agent = Agent(model, files, event)
            if not verify and (not recovery or guided):
                event("plan", f"{base[:10]} · {len(files)} 个可读文件，跳过 {skipped} 项")
                show("  可读  " + ", ".join(files))
                if not (bridge or replay):
                    show(f"  模型  {model.label}  ·  {urlsplit(endpoint()).netloc}")
                    if prompt("以上文件、需求以及启用修复时的错误日志可发给模型，输入 send 继续") != "send":
                        raise Cancelled()
            if recovery:
                plan = old["plan"]
                payload.update(requirements=old["requirements"],dialogue=old["dialogue"])
                event("apply","从原始提交和保存的模型回复重建候选改动，不重复生成代码")
                changes = merge(files, {}, recovery["reply"], plan["paths"])
            elif verify or resume:
                plan = original["plan"]
                describe(plan, checks)
                if resume and prompt("输入 go 沿用此方案并从补丁重新验收") != "go":
                    raise Cancelled()
                changes = restored_changes(root, files, saved, plan, git)
                # Rebuild the patch solely from permitted text files in a fresh copy.
                root = Path(tmp).resolve() / "restored"
                checkout(repo, base, root)
            else:
                if guided:
                    clarify(agent,payload,report,prompt,notify,event,show)
                    event("plan","需求已确认，正在规划任务和验收标准")
                plan = negotiate(agent, payload, checks, prompt, notify, repairs=0 if replay else repairs, event=event)
                if plan.get("cases"):
                    checks, rules = compile_cases(plan, checks, rules, timeout)
                    red_check = red_check or len(checks)
                    report.update(commands=checks, evidence=rules, red_check=red_check)
                report.update(dialogue=payload["dialogue"], approved=True, plan=plan)
                event("implement", "按已确认方案生成改动")
                changes = merge(files, {}, agent(dict(phase="implement", **payload, approved=plan)), plan["paths"])
            report["plan"] = plan
            for attempt in range(1, 2 + (0 if verify else repairs)):
                if attempt > 1:
                    root = Path(tmp).resolve() / f"retry-{attempt}"
                    checkout(repo, base, root)
                event("apply", f"第 {attempt} 版 · 校验修改范围")
                endings = []
                patch = edit(root, files, plan["paths"], changes, endings=endings)
                if endings:
                    report.setdefault("line_endings", []).extend(endings)
                    for item in endings:
                        event("apply", f"{item['path']} · 已将 {item['lines']} 处换行统一为 {item['target']}，Git 格式检查通过")
                if attempt == 1 and (verify or resume) and patch != saved:
                    raise ValueError("还原的代码不能精确复现原补丁")
                if any(a["sha256"] == sha256(patch).hexdigest() for a in report["attempts"]):
                    raise ValueError("重复提交相同补丁")
                if guided and attempt == 1:
                    independent = rules
                    plan, checks, rules = design_tests(agent,payload,plan,changes,checks,timeout,repairs,event)
                    if independent:
                        plan["regression"] = independent
                    plan["requirements"] = payload["requirements"]
                    if rules:
                        red_check = len(checks)
                    report.update(plan=plan,commands=checks,evidence=rules,red_check=red_check)
                    if plan.get("manual"):
                        show("人工验收 " + plan["manual"])
                    if plan["cases"]:
                        show("模型生成用例 " + json.dumps(plan["cases"],ensure_ascii=False))
                report.pop("coverage", None)
                report.update(results=[], sha256=sha256(patch).hexdigest(),
                              diffstat=git(root, "diff", "--cached", "--stat").decode().strip())
                report["manifest"] = digest(report)
                (folder / "changes.patch").write_bytes(patch)
                (folder / f"attempt-{attempt}.patch").write_bytes(patch)
                record = dict(sha256=report["sha256"], results=report["results"])
                report["attempts"].append(record)
                event("review", f"第 {attempt} 版 · 待审阅")
                show(patch.decode("utf8", "replace"))
                for argv in checks:
                    show("  执行  " + json.dumps(argv, ensure_ascii=False))
                if red_check and attempt == 1:
                    show(f"  对照  先在未修改的提交运行第 {red_check} 组，预期退出 1")
                if prompt("仅信任当前补丁和命令时输入 test") != "test":
                    raise Cancelled()
                if baseline(repo) != base:
                    raise ValueError("验收前仓库已经变化")
                if red_check and attempt == 1:
                    event("baseline_check", "在干净副本执行指定的新增功能检查")
                    clean_root = Path(tmp).resolve() / "before"
                    checkout(repo, base, clean_root)
                    old = check(clean_root, checks[red_check-1], timeout, image, stopped)
                    if stopped and stopped():
                        raise Cancelled()
                    report["before"] = old
                    show(old["output"])
                    if rules and plan.get("cases") and red_check == len(checks) and not re.search(
                            r"(?m)^RELAY_FAIL_[\w-]+ expected ", old["output"]):
                        raise ValueError("基线缺少业务断言失败，检查用例或运行环境")
                    if old["timeout"] or old["code"] != 1:
                        raise ValueError("基线检查没有按预期失败，不能证明新增功能有效")
                    if git(clean_root, "status", "--porcelain") or unexpected_files(clean_root):
                        raise ValueError("基线检查引起文件变化")
                reason = None
                for i, argv in enumerate(checks, 1):
                    event("check", f"{i}/{len(checks)}  {argv}")
                    result = check(root, argv, timeout, image, stopped)
                    if stopped and stopped():
                        raise Cancelled()
                    report["results"].append(result)
                    show(result["output"])
                    if git(root, "diff", "--name-only") or git(root, "diff", "--cached", "--binary",
                                                                "--no-ext-diff", "--no-color") != patch:
                        raise ValueError("验收过程改变了受跟踪代码，结果无效")
                    if unexpected_files(root):
                        raise ValueError("验收新增了未审阅的文件，结果无效")
                    if result["timeout"]:
                        record["category"] = "timeout"
                        raise ValueError(f"验收 {i} 超时")
                    if result["code"]:
                        reason = f"验收 {i}/{len(checks)} 失败，退出码 {result['code']}"
                        break
                    if re.search(r"(?im)^Ran 0 tests?\b|^no tests ran\b", result["output"]):
                        raise ValueError("验收没有运行任何测试")
                rows = assess(plan, rules, report["results"])
                report["coverage"] = record["coverage"] = rows
                for row in rows:
                    show(f"  {row['status']}  {row['criterion']}")
                if not reason and any(row["status"] == "MISSING" for row in rows):
                    reason = "命令退出成功，但缺少约定输出"
                if not reason:
                    break
                record["error"] = reason
                infra = (image and result["code"] in (125, 126, 127)) or "ModuleNotFoundError:" in result["output"]
                record["category"] = ("environment" if infra else "evidence" if not result["code"]
                                      else "syntax" if "SyntaxError" in result["output"] else "test")
                if verify or attempt > repairs or infra:
                    raise ValueError(reason)
                event("repair", reason + (" · 回放存档修复，需再次确认" if repair_demo else " · 反馈给模型，修复后需再次确认"))
                feedback = dict(category=record["category"], reason=reason, log=result["output"][-4000:], coverage=rows)
                if repair_demo:
                    if "FAIL: test_open" not in result["output"] or record["sha256"] != repair_demo["sha256"]:
                        raise ValueError("演示故障与归档不符，不能套用修复")
                    answer = repair_demo["reply"]
                else:
                    answer = agent(dict(phase="repair", **payload, approved=plan, current=changes, failure=feedback))
                changes = merge(files, changes, answer, plan["paths"])
            event("finish", "复核仓库基线")
            if baseline(repo) != base:
                raise ValueError("原始仓库变化")
        complete = all(row["status"] == "MATCHED" for row in rows)
        if apply:
            if not verify or not complete:
                raise ValueError("只有证据完整的复验才可申请写回")
            event("install", "准备写回已复验补丁，默认保留原仓库")
            show(f"  目标  {repo}  ·  {base}  ·  {report['sha256']}")
            show(patch.decode("utf8", "replace"))
            if prompt("输入 apply 写入工作树（不提交），其他输入取消") != "apply":
                raise Cancelled()
            if baseline(repo) != base:
                raise ValueError("写回前仓库发生变化")
            for name in changes:
                path = repo / name
                if path.is_symlink() or not path.resolve().is_relative_to(repo):
                    raise ValueError("写回路径不安全")
                if path.exists() and not path.stat().st_mode & stat.S_IWUSR:
                    raise ValueError("目标文件为只读，拒绝写回")
            git(repo, "apply", "--check", "-", data=patch)
            git(repo, "apply", "-", data=patch)
            report["applied"] = True
        report["status"] = "passed" if complete else "unverified"
        event("done", "仅完成格式和语法复查，未验证业务需求" if report.get("format_only") else
              "检查通过，所有标准均有约定输出" if complete else "检查通过，尚有标准未绑定证据")
    except (Cancelled, KeyboardInterrupt, EOFError):
        report["status"] = "cancelled"
        event(report["stage"], "操作取消")
    except Exception as e:
        report["status"] = "failed"
        report["error"] = str(e).replace(str(locals().get("root", repo)), "<repo>")
        event(report["stage"], f"失败 · {report['error']}")
    report.update(model_turns=model.turn, usage=model.usage)
    dump(folder / "report.json", report)
    write_review(folder, report)
    show(f"  {report['status'].upper()}  {folder / 'review.md'}")
    return folder, report
