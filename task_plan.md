# ImageETL 开发任务清单

## 目标
在不偏离 SRS 与顶层架构的前提下，按“先边界、后闭环、先恢复、再扩展场景与交互层”的顺序推进 ImageETL 落地，并用持久化文件持续追踪执行状态。

## 当前阶段
阶段 3：可恢复的高吞吐引擎

## 执行真相与文档分工
- 当前实现行为以可执行代码为准。
- 需求边界以 `docs/需求规格说明书 (SRS).md` 为准。
- 稳定架构与 ADR 以 `docs/00_Global_Architecture.md` 为准。
- **当前里程碑顺序、范围裁剪与任务状态仅以本文件为准。**
- `progress.md` 记录执行与验证，`findings.md` 记录偏差、风险与决策。
- `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 仅为参考设计，不是当前接口合同。

## 阶段总览
| 里程碑 | 范围 | 状态 |
| -- | -- | -- |
| M0 | 计划与文档固化 | complete |
| M1 | 运行基线与核心边界 | complete |
| M2 | 无 AI 最小整理闭环 | complete |
| M3 | 可恢复的高吞吐引擎 | in_progress |
| M4 | 最小 AI Runtime 与 Anime 主线 | pending |
| M5 | Coser 场景落地 | pending |
| M6 | Agency 场景与派生视图 | pending |
| M7 | 后续运维与可观测性 | pending |

## 各阶段

### 阶段 0：计划与文档固化
- [x] 基于 SRS 与 `docs/00_Global_Architecture.md` 梳理推荐开发顺序。
- [x] 创建 `task_plan.md`、`progress.md`、`findings.md`。
- [x] 更新 `docs/00_Global_Architecture.md` 的文档分工与推荐开发顺序。
- [x] 更新 `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 的定位说明。
- **状态：** complete

### 阶段 1：运行基线与核心边界
- [x] Task 1：建立项目运行基线。新增项目依赖声明，确保 `python3 main.py --help` 与 `python3 -m src --help` 可启动。
- [x] Task 2：固化 Workspace 契约。继续收紧 `init` / `run` / `info` 的工作区结构、配置加载、错误路径与运行时参数边界。
- [x] Task 3：冻结 DB 合同。以 `assets + asset_vectors` 分表作为唯一方案，并将模型身份/更新时间约束收敛到 `asset_vectors`。
- [x] Task 4：建立最小验证骨架。优先覆盖配置校验、相对路径约束、锁冲突、shadow 冲突与 direct/shadow 生命周期验收。
- **状态：** complete

### 阶段 2：无 AI 最小整理闭环
- [x] Task 5：建立通用扫描层。仅递归扫描 `Inbox`，对白名单格式生成待处理文件集。
- [x] Task 6：实现损坏文件隔离。使用 Pillow 校验坏图，并移动到 `_Trash/Corrupted/[Date]/`。
- [x] Task 7：实现 xxHash64 与基础去重。优先以文件系统真相判定 DB 命中是否仍有效。
- [x] Task 8：实现最小归档动作。将有效文件移动到 `Library/Uncategorized/` 并写入索引。
- [x] Task 9：验证无 AI 最小闭环。补齐针对扫描、坏图隔离、去重与归档入库的最小端到端验证。
- **状态：** complete

### 阶段 3：可恢复的高吞吐引擎
- [x] Task 10：新增 `maintain` 命令组，并打通维护模式入口。
- [x] Task 11：实现 `maintain --repair`。支持按磁盘真相修复路径漂移、重建索引和标记 `DELETED`。
- [ ] Task 12：引入 `PersistenceQueue` 与 single writer actor。
- [ ] Task 13：打通 shutdown 一致性流程。停止接收任务、排空队列、释放 DB、提交 shadow、释放锁。
- [ ] Task 14：验证恢复与异常路径。覆盖 `repair`、异常退出后的收敛、queue 排空与 teardown 顺序。
- **状态：** in_progress

### 阶段 4：最小 AI Runtime 与 Anime 主线
- [ ] Task 15：提炼统一文件系统动作层。抽象原子移动、重命名、Trash 路径生成与决策模型。
- [ ] Task 16：定义最小 AI Runtime 抽象。统一 backend 工厂、输出协议和 `ai_concurrency` 控制。
- [ ] Task 17：先落地 Anime pipeline，并将 `run` 打通为单场景最小 AI 闭环。
- **状态：** pending

### 阶段 5：Coser 场景落地
- [ ] Task 18：实现 Coser pipeline。完成图包身份锚定、MinHash 比对、质量门与优胜劣汰。
- **状态：** pending

### 阶段 6：Agency 场景与派生视图
- [ ] Task 19：实现 Agency pipeline。完成厂牌归档、模特索引、硬链接派生视图与“视图不入库”约束。
- [ ] Task 20：实现 `maintain --hardlink`。清理 Agency 派生视图中的孤儿硬链接。
- **状态：** pending

### 阶段 7：后续运维与可观测性
- [ ] Task 21：实现 `maintain --reindex`。基于 `asset_vectors` 的模型身份与更新时间执行增量重算。
- [ ] Task 22：实现 `ui/renderer.py`。补齐 Progress Bar、Live Table、日志滚动缓冲与刷新节流。
- [ ] Task 23：扩展验证矩阵。补齐 Anime/Coser/Agency、repair/reindex/hardlink、queue 与 TUI 边界验证。
- **状态：** pending

## 关键问题
1. 项目依赖声明方式优先采用 `pyproject.toml`，若仓库约束改变再评估替代方案。
2. `run` 从当前 bootstrap 就绪态演进到真正整理主流程时，要避免过早抽象成“多场景一次性通用 orchestrator”。

## 已做决策
| 决策 | 理由 |
|------|------|
| 保留 `assets + asset_vectors` 分表 | 与当前代码和顶层架构一致，避免向量污染主表热路径。 |
| 将模型身份/更新时间收敛到 `asset_vectors` | `reindex` 需要按模型维度增量处理，信息不应污染 `assets` 热路径。 |
| 将 `maintain --repair` 前置到完整 write-behind 之前 | 最终一致性必须先具备恢复路径，才能安全引入高吞吐队列。 |
| 将测试与验证前置到 M1-M3 | 锁、shadow、路径和 repair 都是基础契约，不能拖到最后再验证。 |
| 先落地 Anime，再推进 Coser/Agency | 先验证单场景 AI 主线，避免为尚未收敛的接口做过早抽象。 |
| 使用项目根目录的 `task_plan.md` / `progress.md` / `findings.md` | 便于在同一工作区内持续追踪任务、进度和设计偏差。 |
| 保留 `docs/01` 与 `docs/02` | 它们保存 phase 级设计意图与接口约束，不应被任务清单替代。 |
| Task 1 使用根级 `pyproject.toml` 声明最小运行依赖 | 与当前里程碑方向一致，且比零散 requirements 更适合作为项目运行基线。 |
| help 路径采用延迟导入与最小帮助回退 | 在环境尚未安装依赖时，先保证 `main.py --help` 与 `python -m src --help` 可启动，再由 `pyproject.toml` 指明完整依赖集合。 |
| Task 2 将 Workspace 契约收敛到独立 helper | `init` 与 `run/info` 的边界应集中表达，避免 CLI 与 context 各自散落校验导致契约漂移。 |
| `init` 仅允许在已存在且为空的目录初始化 | 避免自动创建根目录或覆盖已有内容，更符合 Fail-Fast 与工作区契约收紧目标。 |

## 遇到的错误
| 错误 | 尝试次数 | 解决方案 |
|------|---------|---------|
| `python3 main.py --help` 因缺少 `rich` 失败 | 1 | 在 Task 1 中补齐依赖声明并重新验证。 |
| `lsp_diagnostics` 无法检查 Python 文件 | 1 | 当前环境未安装 `basedpyright-langserver`，Task 1 先以 unittest 与命令级验证验收。 |
| Task 2 测试初次运行因缺少 `src.core.workspace_contract` 失败 | 1 | 按 TDD 新增独立的 workspace 契约模块并让 CLI/context 复用。 |

## 使用方式
- 每完成一个 Task，就在本文件中勾选对应条目，并同步更新阶段状态。
- 每次开新会话前，先读取 `task_plan.md`、`progress.md` 和 `findings.md`。
- 若阶段内的设计假设发生变化，先更新 `findings.md` 和对应文档，再继续实现。
