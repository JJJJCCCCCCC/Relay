"""Compile reviewed examples into a fixed runner. Model output is JSON data only."""
import json
import re

from .policy import clean, validate_checks, validate_evidence

GUIDE = """方案需明确输入、预期结果、边界条件和非目标。缺少关键信息先用 question 澄清。
增加 criterion_ids 数组，按 criteria 顺序列出唯一 ID，例如 C01。已有 evidence.id 必须沿用，允许改写对应描述。
若没有预设证据且需求可用 Python 公共函数验证，请在方案生成 cases 数组，覆盖正常和边界输入。
每项为 {"id":"C01","module":"app","function":"search","args":[["A"],"a"],"expected":["A"]}。
每条标准分配一个 ID。多个不同用例可共用 ID，全部通过才匹配。
断言异常时用 raises 字段替代 expected，例如 "raises":"PermissionError"。仅支持 ValueError、PermissionError、TypeError、KeyError、IndexError。
有预设证据时省略 cases。只能调用 paths 中的 Python 源文件。无法自动验证时说明人工验收步骤并省略 cases。"""

RUNNER = """import importlib,inspect,json,sys
cases=json.loads(sys.argv[1])
sys.path.insert(0,'.')
failed=set()
for c in cases:
    try:
        module=importlib.import_module(c['module'])
    except ModuleNotFoundError as e:
        if e.name != c['module'].split('.')[0] and e.name != c['module']:
            raise
        module=None
    fn=getattr(module,c['function'],None)
    if callable(fn):
        try:
            inspect.signature(fn).bind(*c['args'])
        except TypeError:
            fn=None
    original=json.dumps(c['args'],sort_keys=True,allow_nan=False)
    ok=False
    actual='missing function or signature mismatch'
    if callable(fn):
        try:
            actual=fn(*c['args'])
        except Exception as exc:
            if 'raises' not in c:
                raise
            actual=type(exc).__name__
            ok=type(exc).__module__=='builtins' and c.get('raises')==actual
        else:
            ok='expected' in c and json.dumps(actual,sort_keys=True,allow_nan=False)==json.dumps(c['expected'],sort_keys=True,allow_nan=False)
    if c.get('unchanged') and json.dumps(c['args'],sort_keys=True,allow_nan=False)!=original:
        ok=False
        actual='input was modified'
    if not ok:
        failed.add(c['id'])
        print('RELAY_FAIL_'+c['id'], 'expected',repr(c.get('expected',c.get('raises')))[:300],'actual',repr(actual)[:300])
for uid in dict.fromkeys(c['id'] for c in cases):
    if uid not in failed:
        print('RELAY_OK_'+uid)
sys.exit(int(bool(failed)))
"""


EXCEPTIONS = {"ValueError","PermissionError","TypeError","KeyError","IndexError"}


def normalize_case(raw, plan, index):
    label = f"cases[{index}]"
    if not isinstance(raw, dict):
        raise ValueError(f"{label} 必须是对象")
    case = dict(raw)
    keys = {"id","module","function","args"}
    if "unchanged" in case and type(case["unchanged"]) is not bool:
        raise ValueError(f"{label}.unchanged 必须为布尔值")
    if set(case)-{"unchanged"} not in (keys | {"expected"}, keys | {"raises"}):
        raise ValueError(f"{label} 需要 id、module、function、args，以及 expected 或 raises 二选一")
    uid = case["id"]
    ids = plan.get("criterion_ids", [])
    if uid not in ids:
        raise ValueError(f"{label}.id 未在 criterion_ids 中声明")
    if not isinstance(case["args"], list):
        raise ValueError(f"{label}.args 必须是参数数组")
    if (not re.fullmatch(r"[a-zA-Z]\w*(?:\.[a-zA-Z]\w*)*", clean(case["module"]))
            or case["module"].replace(".", "/") + ".py" not in plan["paths"]):
        raise ValueError(f"{label}.module 必须对应 paths 内的 Python 模块")
    if not re.fullmatch(r"[a-zA-Z]\w*", clean(case["function"])):
        raise ValueError(f"{label}.function 必须是公共函数名")
    value = case.get("expected")
    if isinstance(value, str) and value.startswith("__RAISES__:"):
        case["raises"] = case.pop("expected").split(":",1)[1]
    elif isinstance(value, str) and value in EXCEPTIONS:
        text = plan["criteria"][ids.index(uid)]
        if value in text and re.search(r"抛出?|引发|raises?", text, re.I):
            case["raises"] = case.pop("expected")
    if "raises" in case and (not isinstance(case["raises"],str) or case["raises"] not in EXCEPTIONS):
        raise ValueError(f"{label}.raises 仅支持 " + ", ".join(sorted(EXCEPTIONS)))
    return case


def compile_cases(plan, checks, rules, timeout):
    cases = plan.get("cases", [])
    if not isinstance(cases, list) or len(cases) > 32:
        raise ValueError("业务用例须为数组，最多 32 项")
    if not cases:
        return checks, rules
    if rules:
        raise ValueError("已有固定 evidence，请省略 cases，按预设证据返回 criterion_ids")
    bindings = {}
    normalized = []
    seen = set()
    for index, raw in enumerate(cases):
        case = normalize_case(raw, plan, index)
        key = json.dumps(case, sort_keys=True, allow_nan=False)
        if key in seen:
            raise ValueError(f"cases[{index}] 重复，请为同一标准提供不同的用例")
        seen.add(key)
        normalized.append(case)
        uid = case["id"]
        bindings[uid] = dict(id=uid, criterion=plan["criteria"][plan["criterion_ids"].index(uid)],
                             check=len(checks)+1, contains="RELAY_OK_"+uid)
    bindings = list(bindings.values())
    command = ["python", "-I", "-B", "-c", "exec("+repr(RUNNER)+")",
               json.dumps(normalized, ensure_ascii=False, allow_nan=False, separators=(",", ":"))]
    commands = checks + [command]
    validate_checks(commands, timeout)
    validate_evidence(bindings, commands, plan)
    plan["cases"] = normalized
    return commands, bindings
