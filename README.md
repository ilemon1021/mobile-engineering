# Mobile Engineering

v1.1.0 本地发行包，适用于 Codex。共 12 个 Skill。调度器 1.0.0、独立修复 0.2.0、需求交付 1.9.0、技术方案 0.2.0，其余模块 0.1.0。Python 3.9+，运行和自测只用标准库。

## 使用

- `$mobile-engineering 分析 Android 重连后出现重复消息的原因，先不要改代码` 进入只读调查。
- `$mobile-investigate 梳理首页启动路径` 可直接使用。
- `$mobile-bug-fix 修复 Android 重连后重复插入的问题` 只处理授权范围内的独立缺陷。
- `$mobile-feature-delivery 基于已提供的需求.md 开始 Android 开发` 按原七步流程核对输入与确认。明确继续已有工作包时保留历史状态。

## 专项能力

| 请求 | route.py 参数 | 默认行为 |
| --- | --- | --- |
| `$mobile-blast-radius 分析共享缓存改动影响` | impact | 只读，按调用路径列回归风险与排除依据 |
| `$mobile-verify 核对各端验证缺口` | verify | 默认只读，明确授权执行检查才加 --authorized |
| `$mobile-cross-platform 比较 Android 和 HarmonyOS 的分页行为` | compare | 只比较选定端，标出已批准差异和不可比项 |
| `$mobile-architect 设计离线同步方案` | design | 只读咨询，说明数据边界、兼容与验证计划 |
| `$mobile-code-review 审查当前分支变更` | review | 按证据和影响排序，不改文件 |
| `$mobile-swarm 规划 Android、iOS 分工` | swarm | 只生成分工，实际任务另核对委派权限 |
| `$mobile-performance 评估启动耗时` | performance | 默认只读，明确要求实施时才加 --authorized |
| `$mobile-refactor 拆分列表状态管理` | refactor | 授权实施后按不变量逐步迁移 |

需求交付 v1.9.0 在第 4 步门禁通过后直接读取 mobile-architect，独立咨询仍只读。按风险选择设计深度，简单改动不要求架构横评。主流程继续负责归档和确认。维护[设计评审指南](skills/mobile-architect/references/design-review.md)时同步更新 mobile-feature-delivery 下的同名副本，确保单独安装可用。管理脚本检查两份内容一致。

新工作包沿用 v1.8.0 的“覆盖检查版本：1”。第 4 步对照 PRD 检查 AC 与适用端在技术索引的去向。第 5 步检查本次实施及部分先行的实现与行为自检记录。待依赖需注明原因与恢复条件。构建不计入行为自检，受阻或未执行保留为风险。旧包无标记保留旧表格，详见 [交付物模板](skills/mobile-feature-delivery/references/deliverables.md)。

## 验证与安装

在项目根目录执行。已有 1.7.1 时默认安装会报告同名冲突；开发期间用下列临时目录验证，避免覆盖全局副本。前两条只读检查源文件，测试将临时安装到隔离目录，并在该副本运行原有工作包回归测试。

```sh
python3 -B scripts/manage.py check
python3 -B -m unittest discover -s tests -v
target=$(mktemp -d)
python3 -B scripts/manage.py plan --target "$target"
python3 -B scripts/manage.py install --target "$target"
python3 -B scripts/manage.py verify --target "$target"
```

plan 显示缺少的包。install 先检查所有目标，只补缺失目录；同名内容不一致或目标为符号链接时停止。verify 校验相对文件名与 SHA-256，忽略 .DS_Store 与 __pycache__。工具不删除、不升级已有副本。中断后可再次预检。安装后在能发现新 Skill 的会话中试用。

## 任务分流

Agent 从当前请求与材料判定语义，路由脚本只处理规范化参数。脚本不调用模型、修改 App 或授权行为。工作包恢复需人工核对实际状态；结构检查不能证明确认的真实性。

```sh
python3 skills/mobile-engineering/scripts/route.py fix --read-only
python3 skills/mobile-engineering/scripts/route.py fix --authorized
python3 skills/mobile-engineering/scripts/route.py resume --existing
python3 skills/mobile-engineering/scripts/route.py feature --document --authorized
```

依次预期 read-only、repair、restore、hold。最后一条缺少用户显式调用。调度脚本只选择流程，实际执行由当前 Agent 负责。

## 多端协作和性能对照

- [协作计划](skills/mobile-swarm/references/plan.md) 用 JSON 声明各端写入范围和主 Agent 独占路径。运行 `python3 skills/mobile-swarm/scripts/plan.py < plan.json`。只要求规划时使用 plan-only。实际协作按原业务流程核对门禁和写入授权，再检查委派授权与宿主能力。角色文件是任务说明，脚本不启动子进程或强制文件隔离。角色按需从 mobile-swarm/references 加载。
- [采样格式](skills/mobile-performance/references/samples.md) 提供合成示例。运行 `python3 skills/mobile-performance/scripts/compare.py < samples.json`。工具只对输入数据做描述性比较，不采集设备数据。两个 JSON 文件由调用方提供，不属于工作包必需产物。

## 本地发布和旧版升级

```sh
python3 -B scripts/release.py
(cd dist && shasum -a 256 -c mobile-engineering-1.1.0.zip.sha256)
```

ZIP 含源码、共享原则、安装器、测试和逐文件 SHA-256 清单。脚本在隔离目录解压并重跑测试后才输出成品，拒绝覆盖内容不同的同版本包。校验和用于核对内容，不能代替可信发布来源。发布脚本不会联网或修改已安装的 Skill。

解压到独立目录后，从解压根目录运行上节中的管理命令。全新安装可用 `python3 -B scripts/manage.py install --target ~/.codex/skills`。如已有原版 1.7.1，先核对路径与本地变更。明确要替换时使用 `python3 -B scripts/manage.py upgrade-legacy --target ~/.codex/skills`。仅支持与 scripts/legacy-1.7.1.json 完全匹配的历史文件及其他无冲突的包；先在同卷准备新版，再把旧目录移到目标父目录下的 mobile-backup-*。成功后显示备份位置，安装阶段校验错误时尝试恢复。不要并发运行安装器。人工恢复时先把新版移出发现路径，再将已核对的备份移回原处；其他新 Skill 独立管理。

## 维护

principles 为公共规则来源。随包分发清单见 scripts/manage.py 的 SKILLS。修改后把对应文件复制到引用包 references 目录并运行 check，避免独立安装时依赖仓库外路径。旧包来自已安装的 v1.7.1，升级须核对 Notion 主版本、入口策略和回归测试。

## 人工验收

在隔离样例项目中分别测试同一问题的只读、授权修复和工作包回归请求。对照前后文件差异，检查只读零写入、修复仅改目标端、恢复保留原 ID 和用户确认。双端只有一端可测时，交接应区分可测与受阻。自动测试验证路由参数及安装行为，无法证明模型意图识别或真实设备结果。
