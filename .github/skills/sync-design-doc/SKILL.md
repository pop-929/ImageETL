---
name: sync-design-doc
description: 'Generate implementation-ready synchronized markdowns from an ImageETL submodule design doc. Use when given a docs/*.md design document (e.g., Bootstrap/Config, Persistence, Pipelines) and asked to produce a global breakdown plan plus a separate prompts document, aligned with the submodule doc details, guided by 00_Global_Architecture, and scoped by the SRS. Outputs paired files under docs/generated/.'
---

# Sync Design Doc

将“子模块设计文档（输入 Markdown）”同步为“可落地实现拆解版 Markdown”。输出包含：
1) 拆解后的分步表格主文档（用于统筹全局实施计划）
2) 单独的 Step Prompts 文档（用于逐步执行）
3) 一个直接参考设计文档的最终验收 Prompt（放在 Step Prompts 文档中）

## When to Use This Skill

- 你有一个子模块设计文档（例如 docs/01_Bootstrap_and_Config.md / docs/02_Core_Engine_and_Persistence.md）
- 你希望把文档内容拆成可逐步落地的工程步骤
- 你希望把“全局计划”和“当前步骤 Prompt”分开，避免单次执行时上下文失焦
- 你希望每一步都有“可直接执行”的 Copilot Prompt（包含约束、落位、验收）
- 你希望在全部步骤完成后，还有一个直接依据设计文档的最终验收 Prompt

## Prerequisites

- 你提供“输入文档路径”（一个 Markdown 文件）
- Agent 必须同时阅读以下背景文档（用于边界与一致性检查）：
  - docs/需求规格说明书 (SRS).md（背景与边界）
  - docs/00_Global_Architecture.md（全局约束与一致性护栏）

## Truth Sources & Conflict Handling

本 Skill 的默认冲突处理与优先级（必须写入计划主文档的“约束/说明”区域，并在 Prompt 文档中显式提醒引用）：

1) **输入子模块文档（最高优先级：实现细节）**
- 接口签名、模块落位、流程步骤、行为细节：以输入子模块文档为准。

2) **SRS（背景与边界）**
- 用于统一术语、工作区结构、需求范围与硬约束语义；不强行覆盖子模块文档的具体实现细节。

3) **全局架构（全局一致性与硬约束护栏）**
- 用于跨模块一致性与“不可违背的工程约束”（例如：Fail-Fast、双主权、配置分层、路径规范、并发与持久化策略）。
- 当全局架构与子模块文档在“细节做法”上冲突时：**按子模块文档**。

**Conflict Note 规则**
- 若子模块文档的细节方案疑似触犯全局硬约束：仍按子模块文档拆解与落地，但输出必须显式写 `Conflict Note`：
  - 冲突点是什么
  - 为什么仍按子模块文档
  - 潜在风险
  - 需要用户确认的点
- Conflict Note 的主存放位置是“计划主文档”；每个 Step Prompt 与 Final Validation Prompt 如受其影响，必须显式提醒执行者同时参考对应的 Conflict Note。
- 严禁 agent 擅自“自动改写子模块设计”。

## Output Contract

- 输入：一个子模块设计文档 Markdown（例如 docs/01_Bootstrap_and_Config.md）
- 输出：在 docs/generated/ 下生成两个镜像关联 Markdown：
  - 输入：docs/01_Bootstrap_and_Config.md
  - 计划主文档：docs/generated/01_Bootstrap_and_Config.md
  - Prompt 文档：docs/generated/01_Bootstrap_and_Config.prompts.md

计划主文档必须包含：
- 标题与元信息
- Source
- 约束与说明
- Implementation Breakdown Table（固定列：Step / Deliverable / Files / Verify）
- Conflict Notes（如有）

Prompt 文档必须包含：
- 标题与元信息
- Source
- 使用说明（明确要求执行任一步前先阅读输入设计文档与计划主文档）
- Step Prompts（逐步编号，和计划主文档中的 Step 对齐）
- Final Validation Prompt（直接参考设计文档进行整体验收）

## Step-by-Step Workflow

### 1) 读取与归纳
- 读取输入子模块文档，提取：
  - 模块目标（Design Vision）
  - 架构视图（流程图、目录结构投影）
  - 核心接口契约（类/方法签名、关键约束）
  - 关键业务流程（init/run/bootstrap 等）
  - ADR/约束（Fail-Fast、锁、shadow 等）
- 同时阅读 SRS 与全局架构：仅用于“边界与护栏检查”。

### 2) Phase/模块边界对齐
- 将实现步骤按既定模块边界落位（若输入文档已有落位，以输入文档为准）：
  - src/ui/
  - src/core/
  - src/domain/
  - src/infrastructure/
  - src/pipelines/

### 3) 拆分为“最小可验收增量”步骤
- 每一步必须满足：
  - 产物明确（Deliverable）
  - 触及文件明确（Files）
  - 验收方式明确（Verify：例如运行命令、预期输出、错误分支）
  - 不引入与该步无关的额外功能（避免 scope creep）

### 4) 生成计划主文档
- 将“约束与说明”、Implementation Breakdown Table、Conflict Notes 汇总到计划主文档。
- 计划主文档负责提供全局实施视图，不放置任何 Step Prompt 正文。

### 5) 为每一步生成独立 Prompt
- Prompt 必须“可直接执行”，并强制包含：
  - 本步的目标与范围
  - 需要读取的文档（最少：输入子模块文档 + SRS + 全局架构 + 生成后的计划主文档）
  - 需要创建/修改的文件路径（按模块边界落位）
  - 关键硬约束检查清单（只列与本步相关者）
  - 验收方式与完成定义（Done Definition）
  - 若存在冲突：按 Conflict Note 规则补充
  - 使用中文

### 6) 生成最终验收 Prompt
- 在 Prompt 文档末尾新增 Final Validation Prompt。
- 该 Prompt 必须直接依据输入设计文档、SRS 与全局架构中的相关约束进行整体验收。
- 严禁把各步骤的 Verify 简单拼接后充当最终验收。
- 最终验收 Prompt 应优先检查：设计目标是否实现、关键接口/命令/流程是否落地、Fail-Fast 与边界约束是否成立、是否出现超出本阶段范围的实现偏移。

## Output Document Template

计划主文档输出到 docs/generated/<same-name>.md 的推荐结构（必须遵守表格列约束）：

1. 标题与元信息（可复制输入文档的标题/Version/Status/Ref/Author）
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

Prompt 文档输出到 docs/generated/<same-name>.prompts.md 的推荐结构：

1. 标题与元信息（建议沿用输入文档标题，并标注 Prompts）
2. Source
- Source: <输入文档路径>
- Plan-Doc: <计划主文档路径>
- Generated-At: <ISO8601>

3. 使用说明
- 执行任一步之前，必须同时阅读：输入设计文档、SRS、全局架构、计划主文档。
- 将计划主文档整体提供给 AI，以保留全局实施视图。
- 仅复制当前正在执行的 Step Prompt 给 AI，避免其他步骤 Prompt 分散注意力。

4. Step Prompts

### Step 1 Prompt
- Prompt: |
  <在此放置可直接执行的 prompt，多段落>

5. Final Validation Prompt
- Prompt: |
  <在此放置直接依据设计文档的最终验收 prompt，多段落>

## Prompt Template (Per Step)

每一步建议使用如下 Prompt 模板（可复制后填空）：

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
  - 并发/持久性：...
- 需要修改的文件
  - <列表>
- 验收
  - 运行：<命令>
  - 预期结果：<输出/行为>
- 完成定义
  - <要点>
- 冲突说明（如有需要）
  - <引用计划主文档中的 Conflict Note，并说明本步如何受其影响>

## Final Validation Prompt Template

最终验收 Prompt 建议使用如下模板：

- 执行前必读
  - 输入文档：<路径>
  - 背景：需求规格说明书 (SRS) + 全局架构
  - 计划主文档：docs/generated/<same-name>.md
  - Prompt 文档：docs/generated/<same-name>.prompts.md
- 任务
  - 直接依据输入设计文档，对当前代码实现做整体验收。
  - 验收目标是“设计是否被正确实现”，不是“步骤是否逐条执行过”。
- 验收维度
  - 设计目标与阶段范围是否一致
  - 核心接口、模块落位、命令面与关键流程是否与设计文档一致
  - Fail-Fast、配置分层、路径规范、并发/持久化边界等硬约束是否成立
  - 是否引入了超出当前阶段的实现，或遗漏了设计文档中明确要求的关键能力
  - 如存在 Conflict Note，确认实现是否遵循既定冲突处理决策，并指出风险
- 输出要求
  - 给出通过项、问题项、风险项、缺失项
  - 对问题项提供定位建议与修复方向
  - 必要时给出最小验证矩阵，而不是复述步骤表
- 禁止事项
  - 不得简单按 Step 1 到 Step N 复述实施表
  - 不得把每步 Verify 拼接后冒充整体验收

## Troubleshooting

- 输出缺少表格列或列名变更：必须回退并恢复为 `Step / Deliverable / Files / Verify`。
- 计划主文档中出现 Step Prompts：必须移除，计划主文档只保留全局计划与冲突说明。
- Prompt 文档重复实现拆解表：必须移除，Prompt 文档只保留使用说明、Step Prompts 与 Final Validation Prompt。
- 只把单个 Step Prompt 给 AI，没有同时提供计划主文档：必须补上计划主文档，否则 AI 容易丢失全局上下文。
- Prompt 过大、不可执行：拆分为更多“最小可验收增量”步骤，但不要把多个步骤再次塞回同一个执行 Prompt。
- 最终验收 Prompt 退化为步骤验收清单：必须回退并改为直接依据设计文档重新生成。
- 计划主文档与 Prompt 文档信息不一致：以输入设计文档为真相来源，重新同时生成这两个文件，避免只修其中一份。
- 发现子模块文档与全局架构冲突：按子模块文档执行，但必须写 Conflict Note；不要自作主张改设计。

## References

- docs/需求规格说明书 (SRS).md
- docs/00_Global_Architecture.md
- 输入子模块文档（你提供的 docs/*.md）
