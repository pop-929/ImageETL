# 发现与决策

## 需求
- `docs/需求规格说明书 (SRS).md` 提供产品范围、运行约束、功能需求与数据字典。
- `docs/00_Global_Architecture.md` 提供顶层结构、核心 ADR 和推荐开发顺序。
- 当前实施不直接照搬原 Phase 1-6 顺排，而是按依赖关系重排。

## 研究发现
- 当前代码已覆盖 bootstrap/runtime/core engine 的一部分，但尚未实现 ingest、queue、inference、pipelines 和 maintain 流程。
- Task 1 开始前，仓库缺少根级 `pyproject.toml`、根级 `requirements*.txt` 和 `tests/` 目录。
- 当前环境仍未安装 `rich`、`typer`、`PyYAML`、`pydantic`、`SQLAlchemy`，但 help 路径已改为在依赖缺失时输出最小 bootstrap help，不再在导入阶段直接失败。
- Task 2 完成后，Workspace 契约已被收敛到 `src/core/workspace_contract.py`，`init` 与 `run/info` 共享同一套目录/文件边界定义。
- `init` 不再自动创建工作区根目录，而是要求用户提供一个已存在且为空的目录；`run` / `info` 会在加载 YAML 前先拒绝缺少必备目录或 `metadata.db` 的工作区。
- 当前实现已经采用 `assets + asset_vectors` 分表；原 SRS 的单表 `vector_blob` / `model_version` 描述与代码真相不一致，必须收敛到分表模型。
- Task 3 完成后，`src/domain/models.py` 已显式表达 `AssetRecord` / `AssetVectorRecord` 的 DB 合同，并通过回归测试锁定了主表拒绝向量字段混入、attribute-source 额外字段拒绝、以及相对 POSIX 路径约束。
- Task 4 完成后，配置语法/extra 字段、锁冲突、损坏锁元数据回退、shadow 指纹冲突、direct/shadow 生命周期都已有最小回归测试覆盖。
- 当前命令面真实存在 `init` / `run` / `info`，其中 `run` 仍是 bootstrap 就绪态入口而非完整整理主流程；`maintain` 仍属于后续里程碑能力。
- `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 仍有历史性示例签名，只能作为参考设计，不应再被视为当前接口合同。
- 当前文档体系可以直接支撑 M1-M3 落地，但 M4 及以后仍需要在 `task_plan.md` 中显式裁剪，不能把目标架构直接当实施合同。
- Task 7 完成后，`run` 已具备“扫描 -> 坏图隔离 -> xxHash64 基础去重”的最小非 AI 闭环前半段；当前去重严格遵循 `Disk is Truth`：只有当 DB 命中的 `Library/...` 实体在磁盘上真实存在时，才删除 `Inbox` 冗余副本，stale 索引命中则继续保留为 pending，等待未来 `maintain --repair` 收敛。
- Task 8 完成后，`run` 已具备“扫描 -> 坏图隔离 -> 基础去重 -> 最小归档写索引”的无 AI 最小主线；当前归档严格遵循“先移动、后写库”，并把冲突文件名收敛到 `Library/Uncategorized/` 下的稳定后缀命名，避免覆盖已有实体。
- 在 Phase 2 最小修正后，低概率但可接受的边界没有再被升级为阻断错误：坏图隔离遇到同日同名目标时仍按 `Path.replace()` 覆盖，但会输出 warning；同批次若出现相同 xxHash64，归档阶段会用 `file_size` 区分“重复候选”与“疑似碰撞”，并通过 warning 明确告知用户，同时把后续文件保留在 `Inbox`。
- `run` 的 `pending_inbox_files` 语义已收敛为“当前运行结束后，`Inbox` 中仍残留的受支持图片文件数量”，不再使用归档前后数量差值推断，从而避免同批次 defer 场景下的统计失真。

## 技术决策
| 决策 | 理由 |
|------|------|
| 保留 `assets + asset_vectors` 分表 | 与当前代码和 `docs/00_Global_Architecture.md`、`docs/02_Core_Engine_and_Persistence.md` 一致，冷热分离更合理。 |
| 模型身份与更新时间位于 `asset_vectors` | `reindex` 必须按模型维度增量工作，信息不应挤入 `assets` 热路径。 |
| 将 `maintain --repair` 前置到完整 write-behind 之前 | write-behind 会主动接受 DB 滞后，必须先提供恢复能力。 |
| `docs/00_Global_Architecture.md` 不再维护详细 roadmap | 稳定架构与实施计划应分层，当前顺序只在 `task_plan.md` 维护。 |
| 测试与验证前置到 M1-M3 | 锁、shadow、路径约束与 repair 都是基础契约，必须同步验收。 |
| M4 先做最小 AI runtime + Anime | 先跑通单场景主线，再扩展到 Coser/Agency，避免过早抽象。 |
| 使用项目根目录的计划文件追踪执行 | 比散落在 docs 中更适合作为会话工作记忆。 |
| 保留 `docs/01` 与 `docs/02`，但降级为参考文档 | 任务清单负责“做什么、做到哪”，phase 文档负责“为什么这样设计”。 |
| Task 1 使用根级 `pyproject.toml` 声明运行依赖 | 与 `task_plan.md` 的优先方向一致，也为后续安装与验证提供单一真相来源。 |
| help 路径采用延迟导入 + 最小帮助回退 | 当前环境没有包管理工具也没有运行依赖，先保证两个 help 入口可启动，比继续保留导入期崩溃更符合 Task 1 目标。 |
| Task 2 将 Workspace 契约抽到 `workspace_contract.py` | 工作区结构校验属于稳定边界，应该集中定义，避免 CLI 与 context 各自维护不同版本。 |
| `init` 改为“目录必须已存在且为空” | 比自动创建根目录更符合 Fail-Fast；也避免在错误路径下留下半初始化或误写入内容。 |
| Task 3 为 `AssetRecord` 增加 attribute-source 前置校验 | 仅靠 `extra="forbid"` 不足以拦住 `from_attributes=True` 的额外字段输入，必须在模型层补一道显式防线。 |
| Task 4 以“先补测试、若失败再改代码”的方式落地 | 当前代码已具备大部分边界行为，本轮更需要把它们冻结成回归测试，而不是无目的继续改生产实现。 |
| Task 7 的基础去重只读查库、不写 DB | 当前阶段只需要 xxHash64 + 基础去重判定；索引修复与入库写入分别属于未来的 `maintain --repair` 与 Task 8，不应在 Task 7 提前耦合。 |
| Task 8 采用“move 后 upsert”最小归档边界 | 这同时满足 `Disk is Truth`、`assets.file_hash` 唯一键约束与当前无 queue 的阶段目标；若写库失败，不回滚文件移动，后续由 `repair` 收敛。 |
| Phase 2 的低概率覆盖/碰撞边界采用“warning + 保留现有最小行为” | 用户明确接受极低概率坏图覆盖与同批次 hash 异常不做重型保护；当前目标是把风险显式暴露给用户，而不是提前引入更复杂的冲突管理。 |

## 遇到的问题
| 问题 | 解决方案 |
|------|---------|
| 原始 Phase 顺序与推荐开发顺序不完全一致 | 在 `docs/00_Global_Architecture.md` 中显式增加当前推荐里程碑和映射表。 |
| SRS 与 schema 形态存在轻微不一致 | 直接把 SRS 的数据字典改为 `assets + asset_vectors`，并把模型身份/更新时间统一到向量表。 |
| 当前环境缺少 `rich` | 在 Task 1 中补齐依赖声明并重新验证。 |
| 架构文档、参考设计与实施计划曾出现混层 | 重新划清边界：SRS 管需求，`00` 管稳定架构，`task_plan.md` 管唯一 roadmap，`01/02` 只保留参考设计价值。 |
| 当前环境没有 `uv` / `pip` / `basedpyright-langserver` | 本轮不额外修复环境，只记录为验证边界；Task 1 通过 unittest 与命令级验证验收。 |
| Task 2 测试起步时缺少 `workspace_contract` 模块 | 说明集中化契约 helper 的抽取是必要改动，而不是多余重构。 |
| Task 3 初次审查指出 `AssetRecord` 对 attribute-source 漏防 | 先用最小脚本复现，再补失败测试和模型前置校验，避免只修 mapping 输入而留下对象输入后门。 |
| Task 4 新增测试首次全部通过 | 说明最小验证骨架的工作重点是“把现有边界显式冻结为测试”，不是强行制造生产代码改动。 |

## 资源
- `docs/需求规格说明书 (SRS).md`
- `docs/00_Global_Architecture.md`
- `docs/01_Bootstrap_and_Config.md`
- `docs/02_Core_Engine_and_Persistence.md`
- `task_plan.md`
- `progress.md`

## 视觉/浏览器发现
- 本轮未使用浏览器或多模态资料。

---
*每执行2次查看/浏览器/搜索操作后更新此文件*
*防止视觉信息丢失*
