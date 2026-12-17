"""Readable summary derived from the same data as report.json."""
import html
import shlex


def block(value):
    return "<pre>" + html.escape(str(value)) + "</pre>"


def write_review(folder, report):
    state = {"unverified": "证据未覆盖", "passed": "通过", "failed": "失败", "cancelled": "已取消"}[report["status"]]
    lines = [f"# Relay 交付记录 · {state}", block(report["need"]),
             f"阶段 `{report['stage']}` · 来源 {html.escape(report['source'])}",
             f"基线 `{report.get('base', '未获取')}`"]
    if report.get("manifest"):
        lines += ["清单摘要 " + block(report["manifest"])]
    for item in report.get("line_endings", []):
        lines.append(block(f"{item['path']} · {item['lines']} 处换行已统一为 {item['target']}"))
    if report.get("recovered_from"):
        lines.append("沿用失败任务的候选改动 " + block(report["recovered_from"]))
    if report.get("applied"):
        lines.append("已按确认写回工作树，未提交。")
    if "error" in report:
        lines += ["## 阻塞原因", block(report["error"])]
    for turn in report.get("dialogue", []):
        before = turn["assistant"]
        lines += ["## 需求澄清", block(before.get("question", before.get("scope",before.get("summary")))),
                  block(turn["user"])]
    if plan := report.get("plan"):
        if plan.get("requirements"):
            lines += ["## 已确认需求", block(plan["requirements"])]
        if plan.get("manual"):
            lines += ["## 人工验收", block(plan["manual"])]
        lines += ["## 确认范围与方案", block(plan["scope"]), block(plan["design"])]
        for key, title in [("tasks", "任务拆分"), ("criteria", "验收标准"), ("paths", "允许改动的文件")]:
            lines += [f"### {title}", block("\n".join(plan[key]))]
        for case in plan.get("cases", []):
            lines.append(block(case))
    if "environment" in report:
        lines += ["## 运行环境", block(report["environment"])]
    if "sha256" in report:
        lines += ["## 代码变更", "[查看补丁](changes.patch)",
                  f"SHA-256 `{report['sha256']}`", block(report["diffstat"])]
    for i, item in enumerate(report.get("attempts", []), 1):
        lines += [f"### [第 {i} 版补丁](attempt-{i}.patch)", block(item.get("error", "详见验收记录"))]
    if report.get("coverage"):
        lines += ["## 验收证据"]
        for row in report["coverage"]:
            lines.append(block(row["status"] + "  " + row["criterion"] + "  " + row.get("contains", "")))
    if report.get("before"):
        lines += ["## 基线对照", block("退出码 " + str(report["before"]["code"])),
                  block(report["before"]["output"])]
    lines += ["## 实际验收", "检查结果仅覆盖以下命令。"]
    for i, result in enumerate(report["results"], 1):
        status = "超时" if result["timeout"] else f"退出码 {result['code']}"
        lines += [f"### 第 {i} 组 · {status} · {result['seconds']} 秒",
                  block(shlex.join(result["argv"])), block(result["output"])]
        if result["truncated"]:
            lines.append("仅保留最后 32 KB 输出。")
    for argv in report["commands"][len(report["results"]):]:
        lines += ["未取得结果", block(argv)]
    lines += ["## 时间线（UTC）", block("\n".join(
        e["time"] + "  " + e["stage"] + "  " + (e.get("detail") or e.get("answer", ""))
        for e in report["events"])), "[查看完整记录](report.json)"]
    (folder / "review.md").write_bytes(("\n\n".join(lines) + "\n").encode())
