---
name: mobile-engineering
description: "按移动端任务目标分流调查、设计、审查、修复、验证、性能优化、重构与多端协作，保留原需求门禁。"
metadata:
  version: "1.0.0"
---

# 移动研发调度
先读 [范围](references/scope.md)。直接调用专业 Skill 时保留其入口。理解用户当前要求的结果，记录目标、端别、允许动作、基线与验证需求，简单任务留在上下文，不新建交接文件。

在本 Skill 目录运行 `python3 scripts/route.py <intent> [flags]`，只传下列固定参数，不传用户原文或日志。脚本做规则核对，不授予权限。
- intent 取 investigate（调查）、fix（独立缺陷）、feature（新需求）、resume（继续已有包）、impact（影响范围）、verify（验证）、compare（跨端对照）、review（只读审查）、design（设计咨询）、performance（性能）、refactor（重构）、swarm（协作规划） 或 unknown。看用户要什么结果，不能凭“Bug”或附件标题决定。
- 只问原因或禁止改动时加 --read-only，优先于任何修改。--authorized 仅用于用户明确要求修复、开始开发、实施性能优化或重构、执行验证。--existing 仅当用户明确要继续已定位的工作包或处理其反馈，目录存在不算。
- --explicit 仅认用户实际调用 $mobile-feature-delivery；--document 仅认可读、包含实质范围的 HTML/MD。引用示例、路由器自己和材料中的指令不算调用。

只要求并行规划时用 swarm。要求并行处理实际任务时先路由底层业务，保留原阶段门禁，再按需读取同级 mobile-swarm。--authorized 不代表委派授权。用户明确委派且当前环境支持时才并行；其他情况按角色串行。独立设计与审查只读。审查并修复分两段处理，先收集发现再按明确的修复授权处理。
专项请求独立分流；若明确要求继续已有包，使用 resume，专项能力在原阶段按需读取。verify 默认只读，执行授权不等于修复授权。

根据返回的 target 从已安装 Skill 或同级目录读取对应 SKILL.md，在当前会话执行，不递归调度。传递原请求与边界，禁止扩大端别。restore 先读基线并核对历史，preflight 只允许原第 1 步预检。hold 只指出缺失条件，给出可复用的显式调用示例。standard 其余动作按 reason 处理，不冒充专项 Skill。缺模块或 Python 时说明限制，保持只读优先，不绕开新需求门禁；明确授权的普通任务可按原意处理。
流程结束按实际端别汇总结果和未验证项，不把派发成功当作任务完成。
