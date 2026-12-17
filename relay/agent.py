"""Bounded read-only exploration and exact-match editing."""
from .policy import clean
from .workspace import KEY, protected, valid_path


def initial(files):
    result = {}
    budget = 16000
    for name, body in files.items():
        size = len(body.encode())
        if size <= budget:
            result[name] = body
            budget -= size
    return result


def observe(files, obj):
    op = obj["tool"]
    offset = obj.get("offset", 0)
    if type(offset) is not int or not 0 <= offset <= 24000:
        raise ValueError("分页参数无效")
    if op == "list":
        prefix = obj.get("prefix", "")
        if prefix:
            clean(prefix, 180)
        return [name for name in files if name.startswith(prefix)][offset:offset+80]
    if op == "read":
        name = obj["path"]
        if name not in files:
            raise ValueError("文件不在可读范围")
        return files[name][offset:offset+6000]
    if op == "grep":
        needle = clean(obj["query"], 160)
        matches = []
        for name, text in files.items():
            for i, line in enumerate(text.splitlines(), 1):
                if needle in line:
                    matches.append([name, i, line[:200]])
                    if len(matches) == offset + 20:
                        break
            if len(matches) == offset + 20:
                break
        return matches[offset:]
    raise ValueError("未授权的工具")


class Agent:
    def __init__(self, model, files, event):
        self.model = model
        self.files = files
        self.event = event
        self.observations = []
        self.seen = set()

    def __call__(self, payload):
        for _ in range(11):
            reply = self.model(dict(payload, observations=self.observations[-3:]))
            if "tool" not in reply:
                return reply
            if set(reply) - {"tool", "offset", "prefix", "query", "path"}:
                raise ValueError("工具请求含额外字段")
            key = str(sorted(reply.items()))
            if len(self.seen) >= 10 or key in self.seen:
                raise ValueError("工具调用重复或超过 10 次")
            self.seen.add(key)
            result = observe(self.files, reply)
            self.observations.append(dict(request=reply, result=result))
            self.event(payload["phase"], f"调用 {reply['tool']} · 返回 {len(result)} 项或字符")
        raise ValueError("工具预算耗尽")


def merge(files, prior, reply, allowed):
    if set(reply) == {"changes"} and isinstance(reply["changes"], dict) and reply["changes"]:
        changed = dict(prior, **reply["changes"])
    elif set(reply) == {"edits"} and isinstance(reply["edits"], list) and 1 <= len(reply["edits"]) <= 30:
        changed = prior.copy()
        for item in reply["edits"]:
            if not isinstance(item, dict) or set(item) != {"path", "old", "new"}:
                raise ValueError("编辑协议错误")
            name, old, new = item["path"], item["old"], item["new"]
            if name not in allowed or not isinstance(old, str) or not old or not isinstance(new, str):
                raise ValueError("编辑参数不合规")
            body = changed.get(name, files.get(name, ""))
            if body.count(old) != 1:
                raise ValueError("待替换文本必须唯一匹配一次")
            changed[name] = body.replace(old, new, 1)
    else:
        raise ValueError("仅允许 changes 或 edits")
    if changed == prior:
        raise ValueError("修复未产生变化")
    return changed


def restored_changes(root, files, patch, plan, git):
    git(root, "apply", "--index", "-", data=patch)
    # Only ordinary files can enter a restored candidate. Never follow links.
    paths = git(root, "diff", "--cached", "--name-only", "-z").decode().split("\0")[:-1]
    changes = {}
    for name in paths:
        if name not in plan["paths"] or not valid_path(name) or protected(name):
            raise ValueError("补丁范围不符")
        path = root / name
        if (not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root)
                or path.stat().st_size > 48000):
            raise ValueError("补丁文件不合规")
        body = path.read_bytes().decode()
        if KEY.search(body) or not body.strip() or "\0" in body:
            raise ValueError("补丁内容不合规")
        changes[name] = body
    if not changes:
        raise ValueError("空补丁")
    return changes
