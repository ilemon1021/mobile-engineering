#!/usr/bin/env python3
"""Read-only structural checks for mobile-feature-delivery Markdown workpacks.

This does not approve documents, judge test quality, or establish acceptance.
Uses only the Python standard library; supports the bundled Markdown templates.
"""

import argparse
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit


PLATFORMS = {"Android", "iOS", "HarmonyOS"}
STATUSES = {"通过", "不通过", "阻塞", "未测"}


def prose(text):
    """Exclude fenced examples/code from structural checks."""
    lines, fence = [], None
    for line in text.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            lines.append(line)
    return "\n".join(lines)


def field(text, label):
    match = re.search(rf"^[ \t]*-[ \t]*{re.escape(label)}[ \t]*[：:][ \t]*(.*)$", text, re.M)
    return match.group(1).strip().strip("`") if match else ""


def identifiers(value, prefix):
    return set(re.findall(rf"\b{prefix}-(?!ID\b)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\b", value))


def tables(text, errors, name):
    header = None
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line.startswith("|") or not line.endswith("|"):
            header = None
            continue
        cells = [c.strip().strip("`") for c in re.split(r"(?<!\\)\|", line[1:-1])]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        if header is None:
            header = cells
        elif len(cells) != len(header):
            errors.append(f"{name}: 表格列数不一致（正文第 {number} 行）")
        else:
            rows.append(dict(zip(header, cells)))
    return rows


def platforms(value, errors, context):
    result = {v for v in re.split(r"[、,，/;；\s]+", value) if v}
    if not result or not result <= PLATFORMS:
        errors.append(f"{context}: 端别需明确列出 Android、iOS、HarmonyOS，实际为 {value!r}")
    return result & PLATFORMS


def stage_gate(root, state, state_rows, through, entering=False):
    """Validate recorded gates, never infer that a human actually approved them."""
    if field(state, "阶段门禁") != "严格":
        return []  # Legacy workpacks retain their structural-check behavior.
    errors = []
    current = field(state, "当前步骤")
    match = re.match(r"([1-7])(?:\D|$)", current)
    if entering:
        previous = through - 1
        allowed = {through, previous}
        if through == 4 and field(state, "UI/交互") == "不适用":
            allowed.add(2)
        if not match or int(match.group(1)) not in allowed:
            errors.append("阶段门禁: --enter 只能检查当前步骤或紧接的下一步骤")
    elif current != "已完成" and (not match or int(match.group(1)) != through):
        errors.append("阶段门禁: --through 必须与当前步骤一致，不能调大编号解锁后续产物")
    progress = {}
    for row in state_rows:
        match = re.match(r"([1-7])(?:\D|$)", row.get("步骤", ""))
        if match:
            progress[int(match.group(1))] = row
    # Step 7 can process partial feedback or defects found before a test round ends.
    for number in range(1, min(through, 6)):
        row = progress.get(number, {})
        skipped_ui = number == 3 and field(state, "UI/交互") == "不适用"
        expected = "不适用" if skipped_ui else "已完成"
        if row.get("状态") != expected or not row.get("完成依据或阻塞原因"):
            errors.append(f"阶段门禁: 第 {number} 步须为{expected}并记录完成依据")

    artifacts = {
        "executable-prd.md": 2, "design/index.md": 2,
        "style-brief.md": 3, "technical-design.md": 4,
        "manual-test-cases.md": 4, "implementation-report.md": 5,
    }
    artifacts.update({str(p.relative_to(root)): 5 if p.name == "round-01.md" else 7
                      for p in (root / "test-runs").glob("round-*.md")})
    for name, stage in artifacts.items():
        if stage > through and (root / name).exists() and progress.get(stage, {}).get("状态") != "已完成":
            errors.append(f"阶段门禁: 提前生成未解锁的第 {stage} 步产物：{name}（草稿也不允许）")

    required = []
    if through >= 3:
        required.append("executable-prd.md")
    if through >= 4 and field(state, "UI/交互") == "适用":
        required.append("style-brief.md")
    if through >= 5:
        required.append("technical-design.md")
        if field(state, "手动测试") != "跳过":
            required.append("manual-test-cases.md")
    records = [row for row in state_rows if "文档" in row and "确认来源/日期" in row]
    for name in required:
        candidates = [row for row in records if name in row["文档"]]
        if len(candidates) != 1:
            errors.append(f"阶段门禁: {name} 缺少唯一的版本确认记录")
            continue
        record = candidates[0]
        path = root / name
        if not path.is_file():
            errors.append(f"阶段门禁: 已确认文档不存在：{name}")
            continue
        try:
            content = prose(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            errors.append(f"阶段门禁: 无法读取确认文档 {name}：{exc}")
            continue
        allowed = {"已确认"}
        if name == "executable-prd.md" and (through == 3 or field(state, "UI/交互") == "不适用"):
            allowed |= {"业务已确认", "业务已确认，待样式补齐"}
        document_version = re.match(r"v\d+(?:\.\d+)*\b", field(content, "版本/更新时间"))
        record_version = re.fullmatch(r"v\d+(?:\.\d+)*", record.get("版本", ""))
        source = record.get("确认来源/日期", "")
        confirmation = field(content, "确认记录")
        if not document_version or not record_version or document_version.group() != record_version.group():
            errors.append(f"阶段门禁: {name} 确认版本与当前文档不一致或版本缺失")
        if (record.get("状态") not in allowed or field(content, "状态") not in allowed
                or not record.get("确认范围") or not source or not confirmation
                or re.match(r"待|无|未|暂无", source) or re.match(r"待|无|未|暂无", confirmation)):
            errors.append(f"阶段门禁: {name} 尚无有效确认状态、范围或来源，不能进入下一步")
    return errors


def coverage_enabled(state, errors, notices):
    version = field(state, "覆盖检查版本")
    created = re.match(r"v?(\d+)\.(\d+)", field(state, "创建时 Skill 版本"))
    modern = created and tuple(map(int, created.groups())) >= (1, 8)
    if version == "1":
        return True
    if modern or version or re.search(r"(?m)^[ \t]*-[ \t]*覆盖检查版本[：:]", state):
        errors.append("workflow-state.md: 覆盖检查版本须为 1")
    else:
        notices.append("旧工作包未启用 AC 分端覆盖检查，需人工核对")
    return False


def check_coverage(through, acceptance, rows, errors, notices):
    tech = "technical-design.md"
    report = "implementation-report.md"
    expected = {(ac, end) for ac, ends in acceptance.items() for end in ends}

    def filled(value):
        return value.strip() not in {"", "无", "-", "—", "不适用", "待填写", "待补充", "待定", "暂无"}

    def pairs(row, name, key):
        ids = identifiers(row.get(key, ""), "AC")
        if not ids:
            errors.append(f"{name}: {key} 缺少 AC 标识")
        for ac in sorted(ids):
            for end in sorted(platforms(row.get("目标端", ""), errors, name)):
                if (ac, end) not in expected:
                    errors.append(f"{name}: {ac} / {end} 不在 PRD 适用范围")
                else:
                    yield ac, end

    def missing(name, needed, seen, label):
        for ac, end in sorted(needed - seen):
            errors.append(f"{name}: {ac} / {end} 缺少{label}")

    scopes = {}
    for row in rows.get(tech, []):
        if "改动模块/文件" not in row:
            continue
        scope = row.get("实施范围")
        for pair in pairs(row, tech, "REQ/AC"):
            context = f"{tech}: {pair[0]} / {pair[1]}"
            if scope not in {"本次实施", "待依赖", "部分先行"}:
                errors.append(f"{context} 实施范围无效")
                continue
            if scopes.setdefault(pair, scope) != scope:
                errors.append(f"{context} 实施范围冲突")
            if scope != "本次实施":
                reason = row.get("依赖原因与恢复条件", "")
                if not filled(reason):
                    errors.append(f"{context} 需填写依赖原因与恢复条件")
                notices.append(f"{context} {scope}，{reason}")
    missing(tech, expected, scopes.keys(), "技术方案")
    if through < 5:
        return

    active = {pair for pair, scope in scopes.items() if scope != "待依赖"}
    implemented, verified = {}, set()
    for row in rows.get(report, []):
        if "完成情况" in row:
            status = row["完成情况"]
            for pair in pairs(row, report, "REQ/AC"):
                context = f"{report}: {pair[0]} / {pair[1]}"
                if status not in {"已实现", "部分实现", "未实现", "受阻"}:
                    errors.append(f"{context} 完成情况无效")
                if implemented.setdefault(pair, status) != status:
                    errors.append(f"{context} 完成情况冲突")
                if pair not in active and status not in {"未实现", "受阻"}:
                    errors.append(f"{context} 超出本次实施范围")
                if scopes.get(pair) == "部分先行" and status == "已实现":
                    errors.append(f"{context} 部分先行不能标为已实现")
                if status != "已实现":
                    if not filled(row.get("已知问题或未覆盖内容", "")):
                        errors.append(f"{context} 未完成需说明原因")
                    notices.append(f"{context} {status}")
        if "验证层次" not in row:
            continue
        level, outcome = row["验证层次"], row.get("结果")
        context = f"{report}: {row.get('AC-ID', '')} / {row.get('目标端', '')}"
        if not platforms(row.get("目标端", ""), errors, context):
            continue
        if level not in {"构建", "单测", "模拟数据", "真实联调", "设备交互"}:
            errors.append(f"{context} 验证层次无效")
            continue
        if not filled(row.get("实际命令或检查方式", "")):
            errors.append(f"{context} 缺少检查方式")
        if outcome in {"通过", "不通过"}:
            if not filled(row.get("证据", "")):
                errors.append(f"{context} 缺少执行证据")
        elif outcome in {"受阻", "未执行"}:
            if not filled(row.get("未执行原因/限制", "")):
                errors.append(f"{context} 缺少未执行原因")
        else:
            errors.append(f"{context} 验证结果无效")
        if outcome != "通过" or level == "模拟数据":
            notices.append(f"{context} {level} {outcome}")
        if level == "构建" and row.get("AC-ID") == "公共":
            continue
        for pair in pairs(row, report, "AC-ID"):
            if pair not in active and outcome == "通过":
                errors.append(f"{context} 待依赖不能标为通过")
            if level != "构建":
                verified.add(pair)
    missing(report, active, implemented.keys(), "实现记录")
    missing(report, active, verified, "行为自检记录")


def check(root, through, round_path="test-runs/round-01.md", notices=None):
    if notices is None:
        notices = []
    root = Path(root).resolve()
    errors, docs, rows = [], {}, {}

    def read(name):
        path = root / name
        if not path.is_file():
            errors.append(f"缺少必需文档：{name}")
            return ""
        try:
            content = prose(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            errors.append(f"{name}: 无法读取：{exc}")
            return ""
        docs[name] = content
        if not content.strip():
            errors.append(f"{name}: 文档为空或只有代码块")
        if re.search(r"<[^<>\n]*[\u4e00-\u9fff][^<>\n]*>|\[(?:待填写|TODO)\]", content):
            errors.append(f"{name}: 存在未替换的模板占位符")
        # Check Markdown document links, not external URLs or code paths with line suffixes.
        for match in re.finditer(r"\]\((<[^>]+>|[^\s)]+)(?:\s+\"[^\"]*\")?\)", content):
            target = match.group(1).strip("<>")
            try:
                url = urlsplit(target)
            except ValueError:
                errors.append(f"{name}: 链接格式无效：{target}")
                continue
            if url.scheme or url.netloc or not url.path:
                continue
            local = unquote(url.path)
            if local.endswith(".md") and not (path.parent / local).is_file():
                errors.append(f"{name}: 本地文档链接不存在：{target}")
        rows[name] = tables(content, errors, name)
        return content

    def require_rows(name, columns):
        selected = [row for row in rows.get(name, []) if set(columns) <= row.keys()]
        if not selected:
            errors.append(f"{name}: 缺少数据行或必需列：{'、'.join(columns)}")
        for row in selected:
            if any(not row[column].strip() for column in columns):
                errors.append(f"{name}: 必需表格单元格为空：{row}")
        return selected

    state = read("workflow-state.md")
    for label in ("当前步骤", "当前状态", "目标端", "当前等待", "下一步"):
        if not field(state, label):
            errors.append(f"workflow-state.md: 缺少或未填写字段 {label}")
    errors.extend(stage_gate(root, state, rows.get("workflow-state.md", []), through))
    use_pair_checks = coverage_enabled(state, errors, notices)
    targets = platforms(field(state, "目标端"), errors, "workflow-state.md")
    ui = field(state, "UI/交互")
    if through >= 3 and ui not in {"适用", "不适用"}:
        errors.append("workflow-state.md: 第 3 步起 UI/交互 必须为适用或不适用")

    manual_value = field(state, "手动测试")
    manual = manual_value != "跳过"
    if manual_value not in {"", "启用", "跳过"}:
        errors.append("workflow-state.md: 手动测试 必须为启用或跳过")
    if not manual and not field(state, "手动测试选择依据"):
        errors.append("workflow-state.md: 跳过手动测试需记录选择依据")

    names = []
    if through >= 2:
        names.append("executable-prd.md")
    if through >= 3 and ui == "适用":
        names.append("style-brief.md")
    if through >= 4:
        names.append("technical-design.md")
        if manual:
            names.append("manual-test-cases.md")
    if through >= 5:
        names.append("implementation-report.md")
    if through >= 5 and manual:
        candidate = (root / round_path).resolve()
        if candidate.parent != root / "test-runs" or not re.fullmatch(r"round-\d{2,}\.md", candidate.name):
            errors.append("--round 必须指向工作包 test-runs/round-NN.md")
        else:
            names.append(round_path)
    for name in names:
        read(name)

    def row_targets(row, key, context):
        selected = platforms(row[key], errors, context)
        if not selected <= targets:
            errors.append(f"{context}: 包含本次范围外端 {sorted(selected - targets)}")
        return selected

    requirements, acceptance, cases = {}, {}, {}
    if through >= 2:
        for row in require_rows("executable-prd.md", ["REQ-ID", "需求点", "端别"]):
            ids = identifiers(row["REQ-ID"], "REQ")
            if len(ids) != 1 or ids & requirements.keys():
                errors.append(f"PRD: REQ-ID 缺失、重复或不是单个标识：{row['REQ-ID']}")
            for item in ids:
                requirements[item] = row_targets(row, "端别", item)
        for row in require_rows("executable-prd.md", ["AC-ID", "REQ-ID", "端别", "给定条件", "操作/事件", "可观察结果"]):
            ids = identifiers(row["AC-ID"], "AC")
            refs = identifiers(row["REQ-ID"], "REQ")
            if len(ids) != 1 or ids & acceptance.keys():
                errors.append(f"PRD: AC-ID 缺失、重复或不是单个标识：{row['AC-ID']}")
            if not refs or not refs <= requirements.keys():
                errors.append(f"PRD: AC 引用了未定义的需求：{row['REQ-ID']}")
            ends = row_targets(row, "端别", row["AC-ID"])
            for ref in refs & requirements.keys():
                if not ends <= requirements[ref]:
                    errors.append(f"{row['AC-ID']}: 端别超出 {ref} 的适用范围")
            for item in ids:
                acceptance[item] = ends
        for req, ends in requirements.items():
            covered = set()
            for row in rows.get("executable-prd.md", []):
                if "AC-ID" in row and req in identifiers(row.get("REQ-ID", ""), "REQ"):
                    for ac in identifiers(row["AC-ID"], "AC"):
                        covered |= acceptance.get(ac, set())
            if ends - covered:
                errors.append(f"{req}: 以下端缺少验收标准 {sorted(ends - covered)}")

    if through >= 3 and ui == "适用":
        require_rows("style-brief.md", ["AC-ID", "目标端", "页面/状态", "STYLE-ID"])
    if through >= 4:
        require_rows("technical-design.md", ["目标端", "REQ/AC", "改动模块/文件"])
    if through >= 4 and manual:
        coverage = set()
        test_rows = require_rows("manual-test-cases.md", ["TC-ID", "AC-ID", "端别", "必测"])
        for row in test_rows:
            ids = identifiers(row["TC-ID"], "TC")
            refs = identifiers(row["AC-ID"], "AC")
            if len(ids) != 1 or ids & cases.keys():
                errors.append(f"测试用例: TC-ID 缺失、重复或不是单个标识：{row['TC-ID']}")
            ends = row_targets(row, "端别", row["TC-ID"])
            if not refs or not refs <= acceptance.keys():
                errors.append(f"{row['TC-ID']}: 引用了未定义的 AC：{row['AC-ID']}")
            for ref in refs & acceptance.keys():
                if not ends <= acceptance[ref]:
                    errors.append(f"{row['TC-ID']}: 端别超出 {ref} 的适用范围")
            if not (row.get("操作步骤") or row.get("核对步骤")) or not (row.get("预期结果") or row.get("视觉/交互预期")):
                errors.append(f"{row['TC-ID']}: 缺少操作步骤或预期结果")
            if row["必测"] not in {"是", "否"}:
                errors.append(f"{row['TC-ID']}: 必测列使用是或否")
            required = row["必测"] == "是"
            if required:
                coverage |= {(ac, end) for ac in refs for end in ends}
            for item in ids:
                cases[item] = (refs, ends, required)
        for ac, ends in acceptance.items():
            for end in ends:
                if (ac, end) not in coverage:
                    errors.append(f"{ac}: {end} 缺少必测用例")

    if through >= 5:
        require_rows("implementation-report.md", ["目标端", "REQ/AC", "完成情况"])
    if through >= 5 and manual:
        executed = set()
        for row in require_rows(round_path, ["TC-ID", "AC-ID", "端别", "前置条件", "操作步骤", "预期结果", "状态"]):
            ids = identifiers(row["TC-ID"], "TC")
            ends = row_targets(row, "端别", "轮次报告")
            if len(ids) != 1 or not ids <= cases.keys() or len(ends) != 1:
                errors.append(f"轮次报告: 每行应是一个已定义 TC 和一个适用端：{row['TC-ID']} / {row['端别']}")
            for tc in ids & cases.keys():
                refs, allowed, _ = cases[tc]
                if not ends <= allowed or identifiers(row["AC-ID"], "AC") != refs:
                    errors.append(f"轮次报告: {tc} 的 AC 或端别与用例不一致")
                pairs = {(tc, end) for end in ends}
                if pairs & executed:
                    errors.append(f"轮次报告: 重复的 TC/端别：{tc}")
                executed |= pairs
            if row["状态"] not in STATUSES:
                errors.append(f"轮次报告: 非法测试状态 {row['状态']}")
            if row["状态"] in {"通过", "不通过"} and (not row.get("实际结果") or row.get("实际结果") == "待用户填写"):
                errors.append(f"轮次报告: {row['TC-ID']} 已报告结果但缺少实际结果说明")
        if Path(round_path).name == "round-01.md":
            expected = {(tc, end) for tc, (_, ends, required) in cases.items() if required for end in ends}
            for tc, end in sorted(expected - executed):
                errors.append(f"首轮报告缺少必测行：{tc} / {end}")

    if use_pair_checks and through >= 4:
        check_coverage(through, acceptance, rows, errors, notices)

    # Catch dangling IDs in supporting tables without treating column labels as IDs.
    for name, content_rows in rows.items():
        for row in content_rows:
            for key, value in row.items():
                if key in {"REQ/AC", "TC/AC", "REQ-ID", "AC-ID", "TC-ID"}:
                    for prefix, known in (("REQ", requirements), ("AC", acceptance), ("TC", cases)):
                        if prefix == "TC" and (through < 4 or not manual):
                            continue
                        missing = identifiers(value, prefix) - known.keys()
                        if missing:
                            errors.append(f"{name}: 引用未定义标识 {sorted(missing)}")
                if key in {"目标端", "端别"}:
                    row_targets(row, key, name)
    return list(dict.fromkeys(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workpack", type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--through", type=int, choices=range(1, 8))
    phase.add_argument("--enter", type=int, choices=range(1, 8), help="只读核对进入本步的门禁，不要求本步尚未生成的产物")
    parser.add_argument("--round", default="test-runs/round-01.md")
    args = parser.parse_args()
    notices = []
    if args.enter is not None:
        root = args.workpack.resolve()
        try:
            state = prose((root / "workflow-state.md").read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            print(f"阶段门禁未通过：无法读取 workflow-state.md：{exc}")
            return 1
        errors = []
        coverage_enabled(state, errors, notices)
        state_rows = tables(state, errors, "workflow-state.md")
        if field(state, "阶段门禁") != "严格":
            errors.append("阶段门禁: 先核对旧工作包历史并补记 阶段门禁：严格")
        else:
            errors.extend(stage_gate(root, state, state_rows, args.enter, entering=True))
    else:
        errors = check(args.workpack, args.through, args.round, notices)
    for notice in dict.fromkeys(notices):
        print(f"提示：{notice}")
    if errors:
        print("结构检查未通过：\n" + "\n".join(f"- {error}" for error in errors))
        return 1
    print("结构检查通过；仍需审阅内容、核实用户确认和实际测试结果，不代表阶段已完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
