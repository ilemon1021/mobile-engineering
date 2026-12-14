"""Check declared write ownership; this program never dispatches or grants access."""
import json
import sys
from pathlib import PurePosixPath
from unicodedata import normalize

ROLES = {"Android": "android-agent", "iOS": "ios-agent", "HarmonyOS": "harmony-agent"}


def paths(items):
    if not isinstance(items, list):
        raise ValueError("路径需为数组")
    for item in items:
        if not isinstance(item, str) or not item.strip() or any(c in item for c in "\\:*?[]\0"):
            raise ValueError("请使用明确的仓库相对路径")
        path = PurePosixPath(normalize("NFC", item.casefold()))
        if path.is_absolute() or not path.parts or ".." in path.parts or ".git" in path.parts:
            raise ValueError(f"路径越界 {item}")
        yield path


def plan(data):
    selected = data["platforms"]
    jobs = data["writes"]
    if (not isinstance(selected, list) or not selected or not isinstance(jobs, dict)
            or not all(isinstance(s, str) and s in ROLES for s in selected)
            or len(set(selected)) != len(selected) or set(jobs) != set(selected)):
        raise ValueError("任务必须与已选端一一对应")
    owners = [(path, "主 Agent") for path in paths(data["shared"])]
    work = []
    for platform in selected:
        writes = list(paths(jobs[platform]))
        if not writes:
            raise ValueError("执行计划必须明确各端写入范围")
        for path in writes:
            for other, owner in owners:
                if path == other or path in other.parents or other in path.parents:
                    raise ValueError(f"{owner} 与 {platform} 范围重叠 {other} / {path}")
            owners.append((path, platform))
        work.append({"platform": platform, "role": ROLES[platform], "writes": jobs[platform]})
    if data.get("implementation_allowed") is not True:
        return {"mode": "plan-only", "jobs": work}
    parallel = (len(work) > 1 and data.get("delegation_allowed") is True
                and data.get("host_supports_delegation") is True)
    return {"mode": "parallel" if parallel else "serial", "jobs": work,
            "review": "reviewer-agent"}


if __name__ == "__main__":
    try:
        print(json.dumps(plan(json.load(sys.stdin)), ensure_ascii=False))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(f"计划无效 {error}")
