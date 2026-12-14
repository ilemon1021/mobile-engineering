---
name: mobile-swarm
description: "规划或协调获授权的移动端多角色工作，分配平台写入范围、检查冲突并汇总结果。可串行执行。"
metadata:
  version: "0.1.0"
---

# 移动端多角色协作
先读 [范围](references/scope.md) 和 [证据](references/evidence.md)。继承上游只读、端别和阶段限制。直接使用时不创建需求工作包。

1. 保留原业务入口。只要求计划时只产出分工。仅在用户明确委派、宿主支持且平台写入范围不冲突时并行。工作包开发须满足第 5 步入口，恢复时先核对原状态。主 Agent 独占工作包、共享契约、公共文件和最终集成。只读任务不得转为实现。
2. 按 [计划格式](references/plan.md) 在内存组织任务，用 [计划检查器](scripts/plan.py) 的标准输入检查。传递统一目标、已确认版本、适用 AC、允许文件、禁止范围、验证方式与停止条件。只读分析可分角色串行。脚本不可用时串行，检查结果本身不授予权限。
3. 按选定端加载 [Android](references/android-agent.md)、[iOS](references/ios-agent.md)、[HarmonyOS](references/harmony-agent.md)。明确允许并行才由宿主实际分派，传入匹配的角色说明和任务边界。无子 Agent 时由主 Agent 按同一说明逐个执行，不能声称已分派。不得递归委派。
4. 发现共享接口变更、越界写入或同一文件冲突，暂停相关分支，由主 Agent 对照实际差异后重新划分。单端阻塞不等于其他端失败。按端收回改动、检查命令、结果、证据、未验证项，核对实际差异。等待依赖端完成后按 [审查角色](references/reviewer-agent.md) 只读复核，并按需读取 mobile-cross-platform 和 mobile-verify。仅主 Agent 写交付记录。
