---
name: sync-design-doc
description: 'Generate implementation-ready plan and step prompts from an ImageETL submodule design doc. Use when given a docs/*.md design document and asked to split it into a global implementation breakdown plus a separate step-prompts document for coding work. Outputs paired plan and prompts files under docs/generated/.'
---

# Sync Design Doc

将“子模块设计文档（输入 Markdown）”同步为“可落地实现拆解版 Markdown”。输出仅包含：
1) 拆解后的分步表格主文档（用于统筹全局实施计划）
2) 单独的 Step Prompts 文档（用于逐步执行）

本 Skill 不生成最终验收 Prompt，也不承担最终验收职责。整体验收必须交给独立 skill 处理。

## When to Use This Skill

- 你有一个子模块设计文档，例如 docs/01_Bootstrap_and_Config.md 或 docs/02_Core_Engine_and_Persistence.md
- 你希望把设计文档拆成可逐步落地的工程步骤
- 你希望把“全局计划”和“当前步骤 Prompt”分开，避免单次执行时上下文失焦
- 你希望每一步都有可直接执行的 Copilot Prompt，包含约束、落位、验收与完成定义
- 你明确需要的是“实现拆解”，而不是“最终验收”

## Prerequisites

- 你提供“输入文档路径”（一个 Markdown 文件）
- Agent 必须同时阅读以下背景文档，用于边界与一致性检查：
  - docs/需求规格说明书 (SRS).md
  - docs/00_Global_Architecture.md

## Truth Sources & Conflict Handling

本 Skill 的默认冲突处理与优先级必须写入计划主文档的“约束与说明”区域，并在 Step Prompt 中显式提醒引用：

1) 输入子模块文档（最高优先级：实现细节）
- 接口签名、模块落位、流程步骤、行为细节：以输入子模块文档为准。

2) SRS（背景与边界）
- 用于统一术语、工作区结构、需求范围与硬约束语义；不强行覆盖子模块文档的具体实现细节。

3) 全局架构（全局一致性与硬约束护栏）
- 用于跨模块一致性与不可违背的工程约束，例如 Fail-Fast、双主权、配置分层、路径规范、并发与持久化策略。
- 当全局架构与子模块文档在具体实现做法上冲突时：按子模块文档。

Conflict Note 规则：
- 若子模块文档的细节方案疑似触犯全局硬约束：仍按子模块文档拆解与落地，但输出必须显式写 Conflict Note。
- Conflict Note 必须说明：冲突点、为何仍按子模块文档、潜在风险、需要用户确认的点。
- Conflict Note 的主存放位置是计划主文档；每个受影响的 Step Prompt 必须显式提醒执行者同步阅读对应的 Conflict Note。
- 严禁 agent 擅自自动改写子模块设计。

## Output Contract

- 输入：一个子模块设计文档 Markdown，例如 docs/01_Bootstrap_and_Config.md
- 输出：在 docs/generated/ 下生成两个镜像关联 Markdown：
  - 计划主文档：docs/generated/<same-name>.md
  - Step Prompts 文档：docs/generated/<same-name>.prompts.md

计划主文档必须包含：
- 标题与元信息
- Source
- 约束与说明
- Implementation Breakdown Table（固定列：Step / Deliverable / Files / Verify）
- Conflict Notes（如有）

Step Prompts 文档必须包含：
- 标题与元信息
- Source
- 使用说明
- Step Prompts（逐步编号，和计划主文档中的 Step 对齐）

禁止事项：
- 计划主文档中不得包含任何 Step Prompt 正文。
- Step Prompts 文档中不得包含最终验收 Prompt。
- 本 Skill 不得生成任何 .validation.md、.audit.md、.final-check.md 一类验收产物。

## Step-by-Step Workflow

### 1) 读取与归纳
- 读取输入子模块文档，提取：
  - 模块目标（Design Vision）
  - 架构视图（流程图、目录结构投影）
  - 核心接口契约（类、方法签名、关键约束）
  - 关键业务流程（init、run、bootstrap 等）
  - ADR 与关键护栏（Fail-Fast、锁、shadow、配置分层等）
- 同时阅读 SRS 与全局架构，仅用于边界与护栏检查。

### 2) Phase 与模块边界对齐
- 将实现步骤按既定模块边界落位；若输入文档已有明确落位，以输入文档为准：
  - src/ui/
  - src/core/
  - src/domain/
  - src/infrastructure/
  - src/pipelines/

### 3) 拆分为“最小可验收增量”步骤
- 每一步必须满足：
  - 产物明确（Deliverable）
  - 触及文件明确（Files）
  - 验收方式明确（Verify）
  - 不引入与该步无关的额外功能（避免 scope creep）

### 4) 生成计划主文档
- 将“约束与说明”、Implementation Breakdown Table、Conflict Notes 汇总到计划主文档。
- 计划主文档负责提供全局实施视图，不放置任何 Step Prompt 正文。

### 5) 为每一步生成独立 Prompt
- Prompt 必须可直接执行，并强制包含：
  - 本步目标与范围
  - 需要读取的文档：输入子模块文档 + SRS + 全局架构 + 生成后的计划主文档
  - 需要创建或修改的文件路径
  - 与本步相关的关键硬约束检查清单
  - 验收方式与完成定义（Done Definition）
  - 若存在冲突：按 Conflict Note 规则补充
  - 使用中文

### 6) 结束条件
- 输出完成时，必须得到一份计划主文档和一份 Step Prompts 文档。
- 若用户还需要最终验收文档或最终验收 Prompt，必须显式切换到独立的验收 skill，而不是在本 Skill 中追加。

## Output Document Template

计划主文档输出到 docs/generated/<same-name>.md 的推荐结构：

1. 标题与元信息（可复制输入文档的标题、Version、Status、Ref、Author）
2. Source
- Source: <输入文档路径>
- Generated-At: <ISO8601>

3. 约束与说明
- <真相来源优先级、范围边界、模块落位、冲突处理说明>

4. Implementation Breakdown Table

| Step | Deliverable | Files | Verify |
|---:|---|---|---|
| 1 | ... | ... | ... |

5. Conflict Notes（如有）
- Conflict Note (Step N): ...

Step Prompts 文档输出到 docs/generated/<same-name>.prompts.md 的推荐结构：

1. 标题与元信息（建议沿用输入文档标题，并标注 Prompts）
2. Source
- Source: <输入文档路径>
- Plan-Doc: docs/generated/<same-name>.md
- Generated-At: <ISO8601>

3. 使用说明
- 执行任一步之前，必须同时阅读：输入设计文档、SRS、全局架构、计划主文档。
- 将计划主文档整体提供给 AI，以保留全局实施视图与 Conflict Notes。
- 每次只复制当前正在执行的 Step Prompt，不要把多个步骤合并给 AI。
- 本文档只用于实施步骤，不用于最终验收。

4. Step Prompts

### Step 1 Prompt
- Prompt: |
  <在此放置可直接执行的 prompt，多段落>

## Prompt Template (Per Step)

每一步建议使用如下 Prompt 模板：

- 执行前必读
  - 输入文档：<路径>
  - 计划主文档：docs/generated/<same-name>.md
  - 背景：需求规格说明书 (SRS) + 全局架构
  - 若该步存在冲突说明：同步阅读计划主文档中的对应 Conflict Note
- 上下文
  - 当前步骤：Step <N>
  - 当前步骤只聚焦本步实现，但不得违背计划主文档中的全局范围与后续步骤边界
- 任务
  - 实现：<可交付成果>
- 约束（仅相关的约束）
  - 快速失败：...
  - 配置隔离：...
  - 路径：数据库仅存储 POSIX 相对路径
  - 并发与持久性：...
- 需要修改的文件
  - <列表>
- 验收
  - 运行：<命令>
  - 预期结果：<输出或行为>
- 完成定义
  - <要点>
- 冲突说明（如有需要）
  - <引用计划主文档中的 Conflict Note，并说明本步如何受其影响>

## Troubleshooting

- 输出缺少表格列或列名变更：必须回退并恢复为 Step / Deliverable / Files / Verify。
- 计划主文档中出现 Step Prompts：必须移除，计划主文档只保留全局计划与冲突说明。
- Step Prompts 文档重复实现拆解表：必须移除，只保留使用说明与 Step Prompts。
- 只把单个 Step Prompt 给 AI，没有同时提供计划主文档：必须补上计划主文档，否则 AI 容易丢失全局上下文。
- Prompt 过大、不可执行：拆分为更多“最小可验收增量”步骤，但不要把多个步骤再次塞回同一个执行 Prompt。
- 发现子模块文档与全局架构冲突：按子模块文档执行，但必须写 Conflict Note；不要自作主张改设计。
- 如果用户要求最终验收：不要在本 Skill 中扩写 Prompt，改为调用独立的验收 skill。

## References

- docs/需求规格说明书 (SRS).md
- docs/00_Global_Architecture.md
- 输入子模块文档（你提供的 docs/*.md）
