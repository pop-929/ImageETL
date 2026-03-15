---
name: validate-design-implementation
description: 'Generate an independent final validation prompt or validation document for an ImageETL design doc. Use when you need to judge whether current code fully and correctly implements a docs/*.md design document based only on the design doc, SRS, global architecture, and current codebase. Outputs validation files under docs/generated/ without reading any plan or step-prompts documents.'
---

# Validate Design Implementation

这是一个独立的最终验收 skill。它的职责不是拆步骤，也不是复盘实施过程，而是直接依据设计文档、SRS、全局架构以及当前代码实现，生成独立的最终验收文档或最终验收 Prompt。

本 Skill 必须与任何分步实施文档解耦：
- 不读取计划主文档
- 不读取 Step Prompts 文档
- 不按 Step 1 到 Step N 复盘
- 不把每一步 Verify 拼接后充当整体验收

## When to Use This Skill

- 你已经有一个子模块设计文档，例如 docs/01_Bootstrap_and_Config.md 或 docs/02_Core_Engine_and_Persistence.md
- 你希望直接判断当前代码是否已经完整落地该设计
- 你需要一个与分步实施过程隔离的最终验收 Prompt 或验收文档
- 你希望从设计目标、接口契约、流程一致性与硬约束角度审查代码，而不是看步骤有没有做完

## Prerequisites

- 你提供“输入设计文档路径”（一个 Markdown 文件）
- Agent 必须同时阅读以下文档：
  - 输入设计文档 docs/*.md
  - docs/需求规格说明书 (SRS).md
  - docs/00_Global_Architecture.md
- Agent 必须检查当前仓库代码现状

## Hard Boundary

本 Skill 的独立性是硬约束：

- 禁止读取 docs/generated/<same-name>.md 一类计划主文档
- 禁止读取 docs/generated/<same-name>.prompts.md 一类分步 Prompt 文档
- 禁止从计划表、步骤文本或历史执行结果中反推“应该算通过”
- 验收依据只能来自：
  - 输入设计文档
  - SRS
  - 全局架构
  - 当前代码实现

如果用户同时提供了计划主文档或 prompts 文档，必须显式忽略这些文件，把它们视为潜在污染源，而不是真相来源。

## Truth Sources & Validation Principles

1) 输入设计文档（最高优先级）
- 设计目标、接口契约、模块落位、流程顺序、命令面与行为语义，以输入设计文档为准。

2) SRS（背景与边界）
- 用于统一术语、工作区结构、需求范围与硬约束语义。

3) 全局架构（全局护栏）
- 用于校验 Fail-Fast、双主权、配置分层、路径规范、并发与持久化边界等全局一致性。

4) 当前代码实现（验收对象）
- 当前代码是被审查对象，不是验收依据本身。
- 验收要回答的是：代码是否符合设计，而不是代码当前自称做了什么。

## Output Contract

- 输入：一个子模块设计文档 Markdown，例如 docs/02_Core_Engine_and_Persistence.md
- 输出：在 docs/generated/ 下生成一个独立的验收文档：
  - docs/generated/<same-name>.validation.md

该验收文档必须包含：
- 标题与元信息
- Source
- Validation Scope
- 约束与真相来源
- Final Validation Prompt
- 审查维度说明
- 输出格式要求

禁止事项：
- 不得把最终验收 Prompt 写回任何 .prompts.md 文档。
- 不得要求执行者阅读计划主文档或 Step Prompts 文档。
- 不得将实施步骤表重新包装成验收文档。

## Step-by-Step Workflow

### 1) 读取验收真相来源
- 读取输入设计文档，提取：
  - 设计愿景与阶段目标
  - 核心接口契约
  - 模块落位
  - 关键业务流程与生命周期顺序
  - ADR 与硬约束
- 读取 SRS 与全局架构，提取与该模块相关的边界和全局护栏。

### 2) 读取当前代码实现
- 检查当前仓库中与该设计直接相关的代码文件。
- 必须从代码现状判断实现是否存在、是否完整、是否偏离设计。
- 不读取任何计划类或步骤类生成文档。

### 3) 建立独立审查维度
- 审查维度至少包括：
  - 设计目标与阶段范围是否一致
  - 核心接口、模块落位、命令面、关键流程是否落地
  - Fail-Fast、配置分层、路径规范、并发与持久化边界等硬约束是否成立
  - 资源生命周期与清理顺序是否正确
  - 是否出现超出本阶段范围的实现偏移
  - 是否遗漏设计文档中明确要求的关键能力

### 4) 生成最终验收文档
- 生成 docs/generated/<same-name>.validation.md。
- Final Validation Prompt 必须直接面向“整体验收”，而不是面向“步骤复盘”。

### 5) 结束条件
- 输出的验收文档必须能够被单独使用。
- 即使执行者完全没有看过任何 Step Prompt，也应该能仅凭该验收文档完成独立审查。

## Output Document Template

验收文档输出到 docs/generated/<same-name>.validation.md 的推荐结构：

1. 标题与元信息（建议沿用输入文档标题，并标注 Validation）
2. Source
- Source: <输入文档路径>
- Generated-At: <ISO8601>

3. Validation Scope
- 当前阶段：<Phase 或子模块名>
- 审查对象：当前仓库代码实现
- 明确忽略：任何计划主文档、Step Prompts 文档、历史执行记录

4. 约束与真相来源
- <输入设计文档、SRS、全局架构的优先级说明>

5. Final Validation Prompt
- Prompt: |
  <在此放置独立的最终验收 prompt，多段落>

6. 审查维度说明
- <列出设计审查维度，而不是步骤表>

7. 输出格式要求
- <要求输出通过项、问题项、风险项、缺失项、修复方向>

## Final Validation Prompt Template

最终验收 Prompt 建议使用如下模板：

- 执行前必读
  - 输入文档：<路径>
  - 背景：需求规格说明书 (SRS) + 全局架构
  - 审查对象：当前仓库代码实现
  - 明确忽略：任何计划主文档、Step Prompts 文档、历史实施记录
- 任务
  - 直接依据输入设计文档，对当前代码实现做整体验收。
  - 验收目标是“设计是否被正确且完整地实现”，不是“实施步骤是否执行过”。
- 审查维度
  - 设计愿景与阶段范围是否一致
  - 核心接口、模块落位、命令面与关键流程是否与设计文档一致
  - Fail-Fast、配置分层、路径规范、并发与持久化边界等硬约束是否成立
  - 资源初始化、清理、锁释放、回写或生命周期顺序是否正确
  - 是否遗漏设计文档中明确要求的关键能力
  - 是否引入超出本阶段范围的实现，或以临时兜底、静默降级、自动修复破坏设计原则
- 输出要求
  - 给出通过项、问题项、风险项、缺失项
  - 对每个问题项给出定位建议与修复方向
  - 必要时给出最小验证矩阵，但不得退化成步骤清单
- 禁止事项
  - 不得按 Step 1 到 Step N 复述任何实施表
  - 不得引用或概括任何 Step Prompt 正文
  - 不得把各步 Verify 或 Done Definition 拼接后冒充整体验收

## Troubleshooting

- 若输出文档要求阅读计划主文档：必须回退并删除该依赖，因为计划主文档会污染验收独立性。
- 若输出文档要求阅读 Step Prompts 文档：必须回退并重生，因为这是违反硬边界的错误。
- 若最终验收退化为步骤复盘：必须回退并按设计文档重新组织审查维度。
- 若最终验收只检查功能存在，不检查 Fail-Fast、路径规范、生命周期顺序等硬约束：必须补齐审查维度。
- 若验收结果把当前代码实现当成真相来源，而不是被审查对象：必须回退并重写。

## References

- docs/需求规格说明书 (SRS).md
- docs/00_Global_Architecture.md
- 输入子模块设计文档 docs/*.md