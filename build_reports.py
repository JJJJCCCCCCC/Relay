"""Build read-only, offline case pages from two archived API runs."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from html import escape
import json

from relay.policy import history, validate, read_json

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "reports"
ZONE = timezone(timedelta(hours=8))


def stamp(event):
    return datetime.fromisoformat(event["time"]).astimezone(ZONE)


def case(success):
    folder = ROOT / "evidence" / ("stock-online" if success else "stock-failed")
    r = read_json(folder / "report.json")
    first = read_json(folder / "01.reply.json")
    if r["source"] != "api/deepseek-flash" or r["status"] != ("passed" if success else "failed"):
        raise ValueError("Unexpected source or result")
    if success:
        history(folder)
        verified, _ = history(ROOT / "evidence/stock-verify")
        if (verified["parent"] != r["manifest"] or verified["status"] != "passed"
                or verified["model_turns"] or len(r["coverage"])!=4
                or any(row["status"]!="MATCHED" for row in r["coverage"])):
            raise ValueError("Incomplete verification")
    else:
        if r["stage"]!="plan" or r["attempts"] or r["results"] or (folder/"changes.patch").exists():
            raise ValueError("Unexpected failure stage")
        # Diagnose the historical reply using the current alias normalization.
        plan = dict(first)
        plan["criterion_ids"] = plan.pop("criteria_ids")
        try:
            validate(plan)
        except ValueError as exc:
            reason = str(exc)
            if "criterion_ids" not in reason:
                raise
        else:
            raise ValueError("Expected a criteria mismatch")
    events = r["events"]
    start, end = stamp(events[0]), stamp(events[-1])
    duration = (end-start).total_seconds()
    tokens = sum(m["total_tokens"] for m in r["usage"])
    status = "交付通过" if success else "方案未通过"
    label = "success" if success else "failure"
    other = "failure" if success else "success"
    switch = "查看失败记录" if success else "查看成功记录"
    steps = ["锁定基线","方案确认","生成补丁","自动验收","完成交付"]
    if not success:
        steps[1] = "方案校验失败"
    track = "".join(f'<li class="{"" if success or i<2 else "muted"}"><b>{i+1:02}</b>{s}</li>' for i,s in enumerate(steps))
    metrics = [("模型调用", str(r["model_turns"])+" 次"),("记录时长",f"{duration:.1f} 秒"),
               ("总 Token",f"{tokens:,}"),("证据匹配","4 / 4") if success else ("代码改动","0 个文件")]
    stats = "".join(f'<div><small>{k}</small><strong>{v}</strong></div>' for k,v in metrics)
    if success:
        rows = "".join(f'<p class="row"><code>{x["id"]}</code>{escape(x["criterion"])}<b>通过</b></p>' for x in r["coverage"])
        left = '<h2>验收证据</h2>'+rows
        right = """<h2>执行结果</h2><p>首版方案请求修改受保护的 test_feature.py，程序拒绝后，模型重新规划，只改动 app.py。</p>
        <p>旧版未通过新增测试。补丁版通过 1 项原接口检查和 3 项新增检查。</p><aside>独立复验通过 · 0 次模型调用</aside>"""
        note = "历史业务规则为库存小于等于 5 时预警。该任务使用预设验收标准，未发生用户追问。"
    else:
        left = f"""<h2>模型方案中的数量冲突</h2>
        <div class="bar"><span>验收标准</span><progress max="10" value="{len(first['criteria'])}"></progress><b>{len(first['criteria'])}</b></div>
        <div class="bar"><span>标准 ID</span><progress max="10" value="{len(first['criteria_ids'])}"></progress><b>{len(first['criteria_ids'])}</b></div>
        <div class="bar"><span>业务用例</span><progress max="10" value="{len(first['cases'])}"></progress><b>{len(first['cases'])}</b></div>
        <aside>原始报错 · {escape(r['error'])}</aside>"""
        right = """<h2>为什么停止</h2><p>模型使用了 criteria_ids，旧版只读取 criterion_ids，无法绑定业务用例。</p>
        <p>当前版本可识别别名，但仍需每条标准对应一个 ID。多条用例可共用同一个 ID。</p><aside>未生成补丁 · 未执行验收</aside>"""
        note = "本页记录历史线上调用。下方诊断使用当前校验器检查原始回复，无需重新请求模型。"
    timeline = "".join(f'<li><time>{stamp(e):%H:%M:%S}</time><code>{escape(e["stage"])}</code><span>{escape(e.get("detail") or e.get("answer",""))}</span></li>' for e in events)
    def panel(title, body):
        return f'<details><summary>{title}</summary><pre>{escape(body)}</pre></details>'
    evidence = panel("首轮模型回复",json.dumps(first,ensure_ascii=False,indent=2))
    if success:
        evidence += panel("实际代码补丁",(folder/"changes.patch").read_text("utf8"))
        evidence += panel("修改前后测试日志","\n".join(x["output"] for x in [r["before"],*r["results"]]))
    else:
        evidence += panel("当前版本重新校验的结果",reason)
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Relay · {status}</title><link rel="stylesheet" href="case.css">
    <body class="{label}"><main><header><b>Relay <span> / 真实模型记录</span></b><a href="{other}.html">{switch} →</a></header>
    <section><div class="meta"><em>{status}</em> DeepSeek Flash　·　API 存档　·　{start:%Y-%m-%d %H:%M:%S} UTC+8</div>
    <h1>{escape(r['need'])}</h1><div class="stats">{stats}</div><ol class="track">{track}</ol></section>
    <article><div>{left}</div><div>{right}</div></article><footer>{note}<br>Git 基线　{r["base"]}</footer>
    <details><summary>执行时间线</summary><ul>{timeline}</ul></details>{evidence}
    <p class="bottom">来源文件　evidence/{folder.name}/report.json</p></main></body></html>"""
    (OUT / (label+".html")).write_text(page, encoding="utf8")
    print(label, status, r["source"], r["base"][:8])


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    case(True)
    case(False)
