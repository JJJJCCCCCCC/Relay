"""Input contracts and independent evidence. Never accept commands from the model."""
import ast
import json
import posixpath
import re
from hashlib import sha256
from .workspace import KEY, valid_path, protected


def pairs(entries):
    obj = {}
    for k, v in entries:
        if k in obj:
            raise ValueError("JSON 包含重复字段")
        obj[k] = v
    return obj


def decode(data):
    if len(data) > 2_000_000:
        raise ValueError("JSON 过大")
    def invalid(_):
        raise ValueError("禁止非有限数字")
    obj = json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
    json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
    return obj


def read_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("记录文件不可用或过大")
    return decode(path.read_bytes())


def clean(value, limit=3000):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or re.search(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", value)
            or KEY.search(value)):
        raise ValueError("输入为空、超长、包含控制符或疑似密钥")
    return value


def validate(plan):
    if not isinstance(plan, dict):
        raise ValueError("方案必须是 JSON 对象")
    for key in ("scope", "design"):
        clean(plan.get(key))
    for key in ("tasks", "criteria", "paths"):
        group = plan.get(key)
        if not isinstance(group, list) or not 1 <= len(group) <= 32:
            raise ValueError(f"无效的方案字段 {key}")
        for item in group:
            clean(item)
        if len({v.strip().casefold() for v in group}) != len(group):
            raise ValueError("方案出现重复项")
    ids = plan.get("criterion_ids")
    if ids is not None or "criterion_ids" in plan:
        if isinstance(ids, list) and len(ids) != len(plan["criteria"]):
            raise ValueError(f"criterion_ids 有 {len(ids)} 项，criteria 有 {len(plan['criteria'])} 项。每条标准一个 ID，多条用例可共用同一 ID")
        if (not isinstance(ids, list)
                or not all(isinstance(i,str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}",i) for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("criterion_ids 须为唯一 ID 数组，字母开头，仅允许字母、数字、下划线或连字符，最多 32 字符")
    if len(plan["paths"]) > 12 or not all(valid_path(p) and not protected(p) for p in plan["paths"]):
        raise ValueError("路径不合法或命中保护规则")


def protect_checks(plan, checks):
    targets = {p.casefold() for p in plan["paths"]}
    for argv in checks:
        for i, value in enumerate(argv):
            path = posixpath.normpath(value.replace("\\", "/")).casefold()
            if i and argv[i-1] == "-m":
                path = path.replace(".", "/") + ".py"
            if any(path == name or path.endswith("/" + name) for name in targets):
                raise ValueError("不能改写验收命令引用的文件")


def static_output(argv):
    """Reject literal-only printers. Never try to evaluate arbitrary commands."""
    program = posixpath.basename(argv[0].replace("\\", "/")).lower().removesuffix(".exe")
    if program in {"echo", "printf", "true"}:
        return True
    if not re.fullmatch(r"python(?:[23](?:\.\d+)?)?", program) or "-c" not in argv:
        return False
    try:
        tree = ast.parse(argv[argv.index("-c") + 1])
    except (IndexError, SyntaxError):
        return False
    for statement in tree.body:
        if isinstance(statement, ast.Pass):
            continue
        if not isinstance(statement, ast.Expr):
            return False
        call = statement.value
        if isinstance(call, ast.Constant):
            continue
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == "print" and not call.keywords
                and all(isinstance(arg, ast.Constant) for arg in call.args)):
            return False
    return True


def validate_checks(checks, timeout):
    if (not isinstance(checks, list) or not 1 <= len(checks) <= 16
            or type(timeout) is not int or not 1 <= timeout <= 600):
        raise ValueError("必须指定 1–16 条验收命令，超时范围 1–600 秒")
    for argv in checks:
        if not isinstance(argv, list) or not 1 <= len(argv) <= 64:
            raise ValueError("验收命令格式错误")
        for arg in argv:
            clean(arg)
        if static_output(argv):
            raise ValueError("仅输出常量的命令不能作为验收依据")


def validate_evidence(rules, checks, plan=None):
    if not isinstance(rules, list) or len(rules) > 32:
        raise ValueError("证据规则应为数组")
    seen = set()
    for item in rules:
        if not isinstance(item, dict) or set(item) - {"id"} != {"criterion", "check", "contains"}:
            raise ValueError("证据规则需要 criterion、check、contains")
        index = item["check"]
        if type(index) is not int or not 1 <= index <= len(checks):
            raise ValueError("证据命令序号越界")
        name = clean(item["criterion"])
        marker = clean(item["contains"], 300)
        if len(marker.strip()) < 3 or not any(c.isalnum() for c in marker):
            raise ValueError("输出标记至少需要三个字符，且包含文字或数字")
        if "id" in item:
            uid = clean(item["id"], 32)
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", uid) or (plan and uid not in plan.get("criterion_ids", [])):
                raise ValueError(f"criterion_ids 缺少预设证据 ID 或格式不合法：{uid}")
            name = ("id", uid)
        elif plan and name not in plan["criteria"]:
            raise ValueError("证据与方案的验收标准不匹配")
        if name in seen:
            raise ValueError("证据与方案的验收标准不匹配")
        seen.add(name)
    if plan:
        targets = [plan["criterion_ids"].index(r["id"]) if "id" in r else plan["criteria"].index(r["criterion"]) for r in rules]
        if len(set(targets)) != len(targets):
            raise ValueError("同一标准重复绑定")


def assess(plan, rules, results):
    rows = []
    for i, text in enumerate(plan["criteria"]):
        uid = plan["criterion_ids"][i] if "criterion_ids" in plan else None
        rule = next((r for r in rules if (r["id"] == uid if "id" in r else r["criterion"] == text)), None)
        row = dict(criterion=text, status="UNVERIFIED")
        if rule:
            row.update(rule, criterion=text)
            if rule["check"] <= len(results):
                result = results[rule["check"] - 1]
                if result["code"] or result["timeout"]:
                    row["status"] = "CHECK_FAILED"
                elif rule["contains"].startswith("RELAY_OK_"):
                    lines = result["output"].splitlines()
                    row["status"] = "MATCHED" if rule["contains"] in lines else "MISSING"
                elif any(re.search(r"(?<!\w)" + re.escape(rule["contains"]) + r"(?!\w)", line)
                         and not re.search(
                        r"(?i)\b(?:skipped|skip|xfail|expected failure|deselected|disabled)\b", line)
                        for line in result["output"].splitlines()):
                    row["status"] = "MATCHED"
                else:
                    row["status"] = "MISSING"
        rows.append(row)
    independent = plan.get("regression", [])
    if independent:
        for rule in independent:
            local = dict(criteria=[rule["criterion"]])
            if "id" in rule:
                local["criterion_ids"] = [rule["id"]]
            entry = assess(local, [rule], results)[0]
            entry["source"] = "regression"
            rows.append(entry)
    return rows


def digest(report):
    data = {k: report[k] for k in ("base", "sha256", "plan", "need", "commands",
                                     "timeout", "evidence", "image")}
    if report.get("red_check") is not None:
        data["red_check"] = report["red_check"]
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def history(folder):
    report = read_json(folder / "report.json")
    if not isinstance(report, dict) or report.get("schema") != 2:
        raise ValueError("需要 v2 记录")
    validate(report["plan"])
    validate_checks(report["commands"], report["timeout"])
    protect_checks(report["plan"], report["commands"])
    validate_evidence(report["evidence"], report["commands"], report["plan"])
    validate_evidence(report["plan"].get("regression", []), report["commands"])
    clean(report["need"])
    if digest(report) != report["manifest"]:
        raise ValueError("历史清单发生变化")
    path = folder / "changes.patch"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("历史补丁路径不合法")
    patch = path.read_bytes()
    if sha256(patch).hexdigest() != report["sha256"]:
        raise ValueError("历史补丁摘要不一致")
    return report, patch
