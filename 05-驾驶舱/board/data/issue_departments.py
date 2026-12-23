"""问题责任部门只取钉钉授权的部门路径。历史文本只用于匹配，不能生成新部门。"""
from __future__ import annotations

from collections import Counter

SNAPSHOT_KEY = "dingtalk_department_paths"


def directory(paths: list[list[str]] | None, visible_issues: list[dict] | None = None) -> dict:
    """维护人员使用完整目录。只读人员只返回可见问题实际涉及的路径。"""
    by_path = {"-".join(parts): parts for parts in paths or []}
    counts = Counter(parts[-1] for parts in by_path.values())
    # 先在完整目录中判断重名，避免裁剪后误把旧短名归到同名的另一部门。
    aliases = {parts[-1]: path for path, parts in by_path.items() if counts[parts[-1]] == 1}
    for short in ("国内注册", "国际注册"):
        if short + "部" in aliases:
            aliases.setdefault(short, aliases[short + "部"])
    if visible_issues is not None:
        used = {item.strip() for row in visible_issues for item in str(row.get("respDept") or "").split("、")}
        wanted = {name if name in by_path else aliases.get(name) for name in used}
        by_path = {path: parts for path, parts in by_path.items() if path in wanted}
        aliases = {name: path for name, path in aliases.items() if path in wanted}
    return {"paths": list(by_path.values()), "aliases": aliases}
