# 发现与决策

## 需求
- `docs/需求规格说明书 (SRS).md` 提供产品范围、运行约束、功能需求与数据字典。
- `docs/00_Global_Architecture.md` 提供顶层结构、核心 ADR 和推荐开发顺序。
- 当前实施不直接照搬原 Phase 1-6 顺排，而是按依赖关系重排。

## 研究发现
- Task 10/11 完成后，`maintain` 已成为一等 CLI 命令，复用与 `run/info` 相同的 bootstrap、锁管理及 shadow 生命周期。
- `maintain --repair` 实现了基于 `Library` 磁盘真相的完整对账逻辑，使用 xxHash64 判定一致性。
- 对账细节：
  - 更新已有记录时保留 `meta_json`；新插入记录使用空 `{}`。
  - 磁盘不存在的 hash 被标记为 `DELETED`；重新出现的 hash 恢复为 `NORMAL`。
  - `agency` 约束落地：`Library/Model` 被排除在真相扫描之外；孤立的模型行不会继续保留为有效索引，而是标记为 `DELETED`；若有真实同 hash 资产则 rehome 到真实路径。
  - `scanned_files` 计数反映的是物理文件总数，而非去重后的 hash 总数。
  - `reindex` 与 `hardlink` 参数目前仅作为 CLI 占位，等待后续里程碑实现。
- 问题解决：CLI 测试 helper 在开启 `ResourceWarning` 严格模式时暴露了 SQLite 连接未及时关闭的问题，已通过在 CLI 测试基类中显式关闭连接修复。

## 技术决策
| 决策 | 理由 |
|------|------|
| 保留 `assets + asset_vectors` 分表 | 与当前代码和 `docs/00_Global_Architecture.md`、`docs/02_Core_Engine_and_Persistence.md` 一致，冷热分离更合理。 |
| 模型身份与更新时间位于 `asset_vectors` | `reindex` 必须按模型维度增量工作，信息不应挤入 `assets` 热路径。 |
| 将 `maintain --repair` 前置到完整 write-behind 之前 | write-behind 会主动接受 DB 滞后，必须先提供恢复能力。 |
| 同 hash 规范路径选择规则：优先保留现有 DB 合法路径 | 减少不必要的数据库更新动作；若 DB 无记录，则退而求其次使用词典序最小路径。 |
| `maintain --repair` 排除 `Library/Model` 扫描 | 该目录属于派生硬链接视图，不属于 `Disk is Truth` 的源头，应由专有的 `maintain --hardlink` 处理。 |
| 将 `maintain --repair` 产生的新记录 `meta_json` 设为空对象 | repair 旨在恢复索引，不具备补充业务元数据的能力。 |
| 测试基类显式清理 SQLite 连接 | 避免在大规模测试套件中因连接泄露导致的 FD 耗尽与资源警告报错。 |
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
| Task 11 新增的 CLI 测试 helper 在 strict `ResourceWarning` 套件下暴露 SQLite 连接未关闭 | 用系统化调试先缩小到 `tests.test_maintain_cli`，再改为显式关闭连接，确保严格验证干净通过。 |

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
