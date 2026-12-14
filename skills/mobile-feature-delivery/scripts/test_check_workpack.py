"""Regression tests for structural checks; all fixtures live in temporary folders."""

import tempfile
import unittest
from pathlib import Path

from check_workpack import check, prose, stage_gate, tables


STATE = """# 工作流状态：收藏
- 当前步骤：5. 开发与自检
- 当前状态：进行中
- 目标端：Android、iOS
- UI/交互：不适用
- 当前等待：Agent 准备测试交接
- 下一步：用户人工测试
"""

PRD = """# 可执行 PRD：收藏
| REQ-ID | 需求点 | 端别 |
| --- | --- | --- |
| REQ-001 | 保留收藏状态 | Android、iOS |

| AC-ID | REQ-ID | 端别 | 给定条件 | 操作/事件 | 可观察结果 |
| --- | --- | --- | --- | --- | --- |
| AC-001 | REQ-001 | Android、iOS | 已收藏 | 重新进入 | 仍为收藏状态 |
"""

TECH = """# 技术方案
| 目标端 | REQ/AC | 改动模块/文件 |
| --- | --- | --- |
| Android、iOS | REQ-001、AC-001 | 各端收藏状态模块 |
"""

CASES = """# 手动测试用例
| TC-ID | AC-ID | 端别 | 前置条件 | 操作步骤 | 预期结果 | 必测 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-001 | AC-001 | Android、iOS | 已收藏 | 关闭并重新打开详情 | 显示已收藏 | 是 |
"""

IMPLEMENTATION = """# 开发与验证报告
| 目标端 | REQ/AC | 完成情况 |
| --- | --- | --- |
| Android、iOS | REQ-001、AC-001 | 实现完成，等待用户测试 |
"""

ROUND = """# 测试报告
| TC-ID | AC-ID | 端别 | 前置条件 | 操作步骤 | 预期结果 | 实际结果 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TC-001 | AC-001 | Android | 已收藏 | 关闭并重新打开详情 | 显示已收藏 | 待用户填写 | 未测 |
| TC-001 | AC-001 | iOS | 已收藏 | 关闭并重新打开详情 | 显示已收藏 | 待用户填写 | 未测 |
"""


class WorkpackChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name, text in {
            "workflow-state.md": STATE,
            "executable-prd.md": PRD,
            "technical-design.md": TECH,
            "manual-test-cases.md": CASES,
            "implementation-report.md": IMPLEMENTATION,
            "test-runs/round-01.md": ROUND,
        }.items():
            self.put(name, text)

    def put(self, name, text):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def assert_error(self, fragment, through=5, round_path="test-runs/round-01.md"):
        errors = check(self.root, through, round_path)
        self.assertTrue(any(fragment in error for error in errors), errors)

    def skip_manual(self):
        self.put("workflow-state.md", STATE + "\n- 手动测试：跳过\n- 手动测试选择依据：用户明确选择跳过人工测试\n")
        (self.root / "manual-test-cases.md").unlink()
        (self.root / "test-runs/round-01.md").unlink()

    def test_skipped_manual_requires_no_cases_or_round(self):
        self.skip_manual()
        self.assertEqual(check(self.root, 7), [])

    def test_skipped_manual_still_requires_implementation(self):
        self.skip_manual()
        (self.root / "implementation-report.md").unlink()
        self.assert_error("缺少必需文档：implementation-report.md")

    def test_invalid_manual_option_is_not_silent_opt_out(self):
        self.put("workflow-state.md", STATE + "\n- 手动测试：否\n")
        self.assert_error("手动测试 必须为启用或跳过")

    def test_skipped_manual_requires_decision_record(self):
        self.put("workflow-state.md", STATE + "\n- 手动测试：跳过\n")
        self.assert_error("跳过手动测试需记录选择依据")

    def test_reenable_manual_requires_cases_again(self):
        self.skip_manual()
        self.put("workflow-state.md", STATE + "\n- 手动测试：启用\n")
        self.assert_error("缺少必需文档：manual-test-cases.md")

    def test_opt_out_preserves_historical_manual_references(self):
        self.skip_manual()
        self.put("implementation-report.md", IMPLEMENTATION + "\n| REQ/AC | TC-ID |\n| --- | --- |\n| AC-001 | TC-001 |\n")
        self.assertEqual(check(self.root, 5), [])

    def strict_state(self, stage, ui="不适用", confirmed=True, historical=False):
        state = STATE.replace("5. 开发与自检", f"{stage}. 当前阶段").replace("UI/交互：不适用", f"UI/交互：{ui}")
        state += "\n- 阶段门禁：严格\n\n| 步骤 | 状态 | 完成依据或阻塞原因 |\n| --- | --- | --- |\n"
        for step in range(1, 8):
            status = "已完成" if step < stage else "未开始"
            if step == 3 and ui == "不适用":
                status = "不适用"
            if historical and step == 4:
                status = "已完成"
            state += f"| {step}. 阶段 | {status} | 已核对基线与真实记录 |\n"
        if confirmed:
            state += "\n| 文档 | 版本 | 状态 | 确认范围 | 确认来源/日期 |\n| --- | --- | --- | --- | --- |\n| executable-prd.md | v1 | 已确认 | 业务范围和 AC | 用户回复 / 2026-12-04 |\n"
        self.put("workflow-state.md", state)
        self.put("executable-prd.md", PRD + "\n- 版本/更新时间：v1 / 2026-12-04\n- 状态：已确认\n- 确认记录：用户确认 v1，2026-12-04\n")
        for name in ["implementation-report.md", "test-runs/round-01.md"]:
            (self.root / name).unlink(missing_ok=True)

    def test_gate_rejects_early_technical_draft(self):
        self.strict_state(2)
        self.assert_error("提前生成未解锁的第 4 步产物", through=2)

    def test_gate_rejects_artificially_larger_through(self):
        self.strict_state(2)
        self.assert_error("--through 必须与当前步骤一致", through=4)

    def test_gate_requires_business_confirmation_before_style(self):
        self.strict_state(3, ui="适用", confirmed=False)
        self.assert_error("executable-prd.md 缺少唯一的版本确认记录", through=3)

    def test_gate_accepts_no_ui_record_and_confirmed_prd(self):
        self.strict_state(4)
        self.assertEqual(check(self.root, 4), [])

    def test_gate_rejects_changed_prd_version(self):
        self.strict_state(4)
        p = self.root / "executable-prd.md"
        p.write_text(p.read_text().replace("v1 /", "v2 /"))
        self.assert_error("确认版本与当前文档不一致", through=4)

    def test_gate_rejects_pending_confirmation_source(self):
        self.strict_state(4)
        p = self.root / "workflow-state.md"
        p.write_text(p.read_text().replace("用户回复 / 2026-12-04", "待用户确认"))
        self.assert_error("尚无有效确认状态", through=4)

    def test_gate_requires_design_confirmation_before_technical(self):
        self.strict_state(4, ui="适用")
        self.assert_error("style-brief.md 缺少唯一的版本确认记录", through=4)

    def test_gate_requires_technical_confirmation_before_coding(self):
        self.strict_state(5)
        self.assert_error("technical-design.md 缺少唯一的版本确认记录", through=5)

    def test_gate_preserves_historical_downstream_documents_on_rollback(self):
        self.strict_state(2, historical=True)
        self.assertEqual(check(self.root, 2), [])

    def test_gate_cannot_skip_an_applicable_style_step(self):
        self.strict_state(4, ui="适用")
        p = self.root / "workflow-state.md"
        p.write_text(p.read_text().replace("| 3. 阶段 | 已完成 |", "| 3. 阶段 | 不适用 |"))
        self.assert_error("第 3 步须为已完成", through=4)

    def test_gate_preflight_does_not_require_unwritten_target_artifacts(self):
        self.strict_state(3)
        (self.root / "technical-design.md").unlink()
        (self.root / "manual-test-cases.md").unlink()
        state = prose((self.root / "workflow-state.md").read_text())
        errors = []
        rows = tables(state, errors, "workflow-state.md")
        self.assertEqual(stage_gate(self.root, state, rows, 4, entering=True), [])

    def test_gate_preflight_rejects_nonadjacent_jump(self):
        self.strict_state(2)
        state = prose((self.root / "workflow-state.md").read_text())
        errors = []
        rows = tables(state, errors, "workflow-state.md")
        self.assertTrue(any("紧接的下一步骤" in e for e in stage_gate(self.root, state, rows, 5, entering=True)))

    def test_gate_allows_coding_with_confirmed_technical_and_cases(self):
        self.strict_state(5)
        self.put("technical-design.md", TECH + "\n- 版本/更新时间：v1 / 2026-12-04\n- 状态：已确认\n- 确认记录：用户确认 v1，2026-12-04\n")
        self.put("manual-test-cases.md", CASES + "\n- 版本/更新时间：v1 / 2026-12-04\n- 状态：已确认\n- 确认记录：用户确认 v1，2026-12-04\n")
        p = self.root / "workflow-state.md"
        p.write_text(p.read_text() + "| technical-design.md | v1 | 已确认 | 当前实施范围 | 用户回复 / 2026-12-04 |\n| manual-test-cases.md | v1 | 已确认 | 测试覆盖 | 用户回复 / 2026-12-04 |\n")
        self.put("implementation-report.md", IMPLEMENTATION)
        self.put("test-runs/round-01.md", ROUND)
        self.assertEqual(check(self.root, 5), [])

    def test_gate_rejects_future_regression_round(self):
        self.strict_state(5)
        self.put("test-runs/round-02.md", ROUND)
        self.assert_error("提前生成未解锁的第 7 步产物", through=5)

    def test_start_requires_only_state(self):
        for name in ("executable-prd.md", "technical-design.md", "manual-test-cases.md"):
            (self.root / name).unlink()
        self.assertEqual(check(self.root, 1), [])

    def test_no_ui_does_not_require_style_document(self):
        self.assertEqual(check(self.root, 4), [])

    def test_empty_state_field_is_not_filled_by_next_line(self):
        self.put("workflow-state.md", STATE.replace("当前等待：Agent 准备测试交接", "当前等待："))
        self.assert_error("缺少或未填写字段 当前等待", through=1)

    def test_ui_requires_style_document(self):
        self.put("workflow-state.md", STATE.replace("不适用", "适用"))
        self.assert_error("缺少必需文档：style-brief.md", through=3)

    def test_ui_requires_visual_baseline_rows(self):
        self.put("workflow-state.md", STATE.replace("不适用", "适用"))
        self.put("style-brief.md", "# 样式简报\n")
        self.assert_error("缺少数据行或必需列", through=3)
        self.put("style-brief.md", """# 样式简报
| AC-ID | 目标端 | 页面/状态 | STYLE-ID |
| --- | --- | --- | --- |
| AC-001 | Android、iOS | 详情/已收藏 | STYLE-001 |
""")
        self.assertEqual(check(self.root, 3), [])

    def test_resume_does_not_trust_completed_state(self):
        self.put("workflow-state.md", STATE.replace("进行中", "已完成"))
        (self.root / "manual-test-cases.md").unlink()
        self.assert_error("缺少必需文档：manual-test-cases.md")

    def test_dangling_local_document_link(self):
        self.put("workflow-state.md", STATE + "\n[确认记录](missing.md)\n")
        self.assert_error("本地文档链接不存在")

    def test_external_and_valid_local_links(self):
        self.put("workflow-state.md", STATE + "\n[PRD](executable-prd.md#范围)\n[外部](https://example.com/prd.md)\n")
        self.assertEqual(check(self.root, 5), [])

    def test_malformed_link_reports_error_without_crash(self):
        self.put("workflow-state.md", STATE + "\n[链接](http://[bad)\n")
        self.assert_error("链接格式无效")

    def test_duplicate_requirement_id(self):
        duplicate = "| REQ-001 | 保留收藏状态 | Android、iOS |"
        self.put("executable-prd.md", PRD.replace(duplicate, duplicate + "\n" + duplicate))
        self.assert_error("REQ-ID 缺失、重复或不是单个标识", through=2)

    def test_unfilled_template(self):
        self.put("executable-prd.md", PRD + "\n- 来源：<文件/版本>\n")
        self.assert_error("未替换的模板占位符")

    def test_empty_core_table(self):
        self.put("manual-test-cases.md", "\n".join(CASES.splitlines()[:3]))
        self.assert_error("缺少数据行或必需列")

    def test_missing_platform_coverage(self):
        self.put("manual-test-cases.md", CASES.replace("Android、iOS", "Android"))
        self.assert_error("AC-001: iOS 缺少必测用例", through=4)

    def test_unknown_acceptance(self):
        self.put("manual-test-cases.md", CASES.replace("AC-001", "AC-999"))
        self.assert_error("未定义的 AC", through=4)

    def test_scope_expansion(self):
        self.put("technical-design.md", TECH.replace("Android、iOS", "Android、HarmonyOS"))
        self.assert_error("包含本次范围外端", through=4)

    def test_untested_handoff_is_valid_structure(self):
        self.assertEqual(check(self.root, 5), [])

    def test_first_round_must_cover_both_platforms(self):
        self.put("test-runs/round-01.md", "\n".join(ROUND.splitlines()[:-1]))
        self.assert_error("首轮报告缺少必测行：TC-001 / iOS")

    def test_unknown_test_case_in_report(self):
        self.put("test-runs/round-01.md", ROUND.replace("TC-001", "TC-999"))
        self.assert_error("每行应是一个已定义 TC")

    def test_pass_requires_actual_result(self):
        self.put("test-runs/round-01.md", ROUND.replace("未测", "通过"))
        self.assert_error("缺少实际结果说明")

    def test_illegal_test_status(self):
        self.put("test-runs/round-01.md", ROUND.replace("未测", "应该通过"))
        self.assert_error("非法测试状态")

    def test_duplicate_test_platform_pair(self):
        self.put("test-runs/round-01.md", ROUND + ROUND.splitlines()[-1] + "\n")
        self.assert_error("重复的 TC/端别")

    def test_regression_round_can_be_targeted(self):
        original = (self.root / "test-runs/round-01.md").read_bytes()
        self.put("test-runs/round-02.md", "\n".join(ROUND.splitlines()[:-1]))
        self.assertEqual(check(self.root, 7, "test-runs/round-02.md"), [])
        self.assertEqual((self.root / "test-runs/round-01.md").read_bytes(), original)

    def test_round_cannot_escape_workpack(self):
        self.assert_error("--round 必须指向", round_path="../round-02.md")

    def test_code_samples_do_not_trigger_template_check(self):
        self.put("technical-design.md", TECH + "\n```text\n<文件/版本>\n```\n")
        self.assertEqual(check(self.root, 4), [])



    def covered(self, manual=True):
        if not manual:
            self.skip_manual()
        state = self.root / "workflow-state.md"
        state.write_text(state.read_text() + "- 创建时 Skill 版本：1.8.0\n- 覆盖检查版本：1\n")
        self.tech = """| 目标端 | REQ/AC | 改动模块/文件 | 实施范围 | 依赖原因与恢复条件 |
| --- | --- | --- | --- | --- |
| Android | AC-001 | 收藏 | 本次实施 | 无 |
| iOS | AC-001 | 收藏 | 本次实施 | 无 |
"""
        self.impl = """| 目标端 | REQ/AC | 完成情况 | 已知问题或未覆盖内容 |
| --- | --- | --- | --- |
| Android | AC-001 | 已实现 | 无 |
| iOS | AC-001 | 已实现 | 无 |
"""
        self.verify = """
| 目标端 | AC-ID | 验证层次 | 实际命令或检查方式 | 结果 | 证据 | 未执行原因/限制 |
| --- | --- | --- | --- | --- | --- | --- |
| Android | AC-001 | 单测 | 收藏测试 | 通过 | 测试输出 | 无 |
| iOS | AC-001 | 设备交互 | 重开页面 | 通过 | 设备录像 | 无 |
"""
        self.put("technical-design.md", self.tech)
        self.put("implementation-report.md", self.impl + self.verify)

    def test_coverage_missing_implementation_both_modes(self):
        for manual in (True, False):
            self.covered(manual)
            self.assertEqual(check(self.root, 5), [])
            self.put("implementation-report.md", self.impl.split("| iOS")[0] + self.verify)
            self.assert_error("AC-001 / iOS 缺少实现记录")

    def test_coverage_missing_design(self):
        self.covered()
        self.put("technical-design.md", self.tech.split("| iOS")[0])
        self.assert_error("AC-001 / iOS 缺少技术方案", 4)

    def test_coverage_build_is_not_behavior(self):
        self.covered()
        self.put("implementation-report.md", self.impl + self.verify.replace("设备交互", "构建"))
        self.assert_error("AC-001 / iOS 缺少行为自检记录")

    def test_coverage_evidence_required(self):
        self.covered()
        self.put("implementation-report.md", self.impl + self.verify.replace("设备录像", "无"))
        self.assert_error("iOS 缺少执行证据")

    def test_coverage_not_run_must_explain(self):
        self.covered(False)
        skipped = self.verify.replace("通过 | 设备录像", "未执行 | 无")
        self.put("implementation-report.md", self.impl + skipped)
        self.assert_error("iOS 缺少未执行原因")
        self.put("implementation-report.md", self.impl + skipped.replace("未执行 | 无 | 无", "未执行 | 无 | 缺设备"))
        notes = []
        self.assertEqual(check(self.root, 5, notices=notes), [])
        self.assertTrue(any("未执行" in n for n in notes))

    def test_coverage_deferred_requires_explanation(self):
        self.covered()
        self.put("technical-design.md", self.tech.replace("本次实施", "待依赖"))
        self.assert_error("需填写依赖原因", 4)

    def test_coverage_deferred_platform(self):
        self.covered()
        tech = self.tech.replace("iOS | AC-001 | 收藏 | 本次实施 | 无", "iOS | AC-001 | 收藏 | 待依赖 | 等接口发布")
        self.put("technical-design.md", tech)
        self.assert_error("超出本次实施范围")
        self.put("implementation-report.md", self.impl.split("| iOS")[0] + self.verify.split("| iOS")[0])
        self.assertEqual(check(self.root, 5), [])

    def test_coverage_partial(self):
        self.covered()
        self.put("technical-design.md", self.tech.replace("本次实施 | 无", "部分先行 | 等接口发布"))
        self.assert_error("部分先行不能标为已实现")
        self.put("implementation-report.md", self.impl.replace("已实现 | 无", "部分实现 | 仅页面") + self.verify)
        self.assertEqual(check(self.root, 5), [])

    def test_coverage_multiple_checks(self):
        self.covered()
        self.put("implementation-report.md", self.impl + self.verify +
                 "| Android | AC-001 | 设备交互 | 重开页面 | 通过 | 实机日志 | 无 |\n")
        self.assertEqual(check(self.root, 5), [])

    def test_coverage_wrong_platform_for_ac(self):
        self.covered(False)
        self.put("executable-prd.md", PRD.replace("Android、iOS | 已收藏", "Android | 已收藏") +
                 "| AC-002 | REQ-001 | iOS | 已收藏 | 重开 | 仍收藏 |\n")
        self.assert_error("AC-001 / iOS 不在 PRD 适用范围")

    def test_coverage_wrong_or_missing_version(self):
        for marker in ("", "- 覆盖检查版本：2"):
            self.put("workflow-state.md", STATE + "- 创建时 Skill 版本：v1.8.0\n" + marker)
            self.assert_error("覆盖检查版本须为 1")

    def test_coverage_legacy_execution_version(self):
        self.put("workflow-state.md", STATE + "- 创建时 Skill 版本：1.7.1\n- 本次执行 Skill 版本与路径：1.8.0\n")
        notes = []
        self.assertEqual(check(self.root, 5, notices=notes), [])
        self.assertTrue(any("旧工作包" in n for n in notes))

    def test_coverage_strict_step_four_without_report(self):
        self.covered()
        self.strict_state(4)
        state = self.root / "workflow-state.md"
        state.write_text(state.read_text() + "\n- 覆盖检查版本：1\n")
        self.assertEqual(check(self.root, 4), [])


if __name__ == "__main__":
    unittest.main()
