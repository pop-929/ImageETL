# 进度日志

## 会话：2026-04-24（Task 10 / Task 11）

### 阶段 3：Task 10 新增 maintain 命令组
- **状态：** complete
- **执行的操作：**
  - 打通 `maintain` 命令入口，复用 `WorkspaceContext` 提供的 bootstrap、锁管理与 shadow 生命周期。
  - 更新 `src/__main__.py` 与 `tests/test_cli_help.py`，确保根入口与包入口的 help 都能稳定暴露 `maintain`。
  - 新增 `src/pipelines/maintenance.py` 与 `src/core/exceptions.py`，把 `repair`、`reindex`、`hardlink` 收敛到统一维护动作分发，并为未实现动作提供明确占位异常。
  - 新增 `tests/test_maintain_cli.py`，冻结维护动作 flag 互斥、统一 bootstrap 复用、占位失败信息和锁释放行为。
- **创建/修改的文件：**
  - `src/__main__.py`
  - `src/core/exceptions.py`
  - `src/pipelines/maintenance.py`
  - `src/ui/cli.py`
  - `tests/test_cli_help.py`
  - `tests/test_maintain_cli.py`
  - `docs/superpowers/plans/2026-04-23-task-10-maintain-entry.md`

### 阶段 3：Task 11 实现 maintain --repair
- **状态：** complete
- **执行的操作：**
  - 新增 `src/infrastructure/library_repair.py`，实现从 `Library` 磁盘真相同步到 DB 的核心逻辑。
  - `maintain --repair` 现在会扫描 `Library` 真相，并在 `agency` 场景下排除 `Library/Model` 视图目录，按 xxHash64 匹配资产。
  - 修复规则：
    - 路径漂移：若 hash 命中但路径不同，更新 DB 路径。
    - 恢复正常：若 hash 命中且状态非 `NORMAL`，恢复为 `NORMAL`。
    - 标记删除：若磁盘无匹配 hash，将 DB 记录标记为 `DELETED`。
    - 缺失入库：若磁盘存在新文件但 DB 无记录，按空 `meta_json` 插入新行。
    - 保持元数据：更新已有记录时，完整保留原有的 `meta_json`。
    - Agency 排除：`Library/Model` 目录不参与真相扫描；预存的模型行若无真实非 Model 资产承接则标记为 `DELETED`，若有真实同 hash 资产则重定向到真实资产路径。
    - 规范路径抉择：同 hash 对应多个物理文件时，优先保留 DB 已存在的合法路径，否则按词典序最小者为准。
  - 任务不触碰 `asset_vectors` 表，仅维护 `assets` 主索引一致性。
  - `src/pipelines/maintenance.py` 中的 `REPAIR` 已接入真实 repair 引擎；`reindex` 与 `hardlink` 仍保持明确占位失败。
  - `src/ui/cli.py` 为成功的 `maintain --repair` 增加单行 repair 摘要输出，报告 `scanned_files`、`new_assets`、`restored_assets`、`updated_paths`、`marked_deleted`。
  - 修复 CLI 测试 helper 中的 SQLite 连接泄露：将测试查询改为显式关闭连接，消除 strict `ResourceWarning` 报错。
- **验证证据：**
  - 执行：`python3 -m unittest tests.test_library_repair tests.test_maintain_cli -v`
    - 结果：20/20 passed（覆盖了路径修复、状态恢复、DELETED 标记、新文件入库、Agency 排除、规范路径选择等场景）。
  - 执行：`python3 -m unittest tests.test_cli_help tests.test_workspace_contract tests.test_workspace_context tests.test_db_contract tests.test_deduplication tests.test_archive_indexer tests.test_end_to_end_no_ai_loop -v`
    - 结果：23/23 passed（全量回归验证）。
  - 执行：`python3 -W error::ResourceWarning -m unittest tests.test_library_repair tests.test_maintain_cli tests.test_workspace_context tests.test_db_contract tests.test_deduplication tests.test_archive_indexer tests.test_end_to_end_no_ai_loop`
    - 结果：36/36 passed（确认无连接泄露与资源警告）。
- **创建/修改的文件：**
  - `src/infrastructure/library_repair.py`
  - `src/pipelines/maintenance.py`
  - `src/ui/cli.py`
  - `tests/test_library_repair.py`
  - `tests/test_maintain_cli.py`
  - `task_plan.md`
  - `progress.md`
  - `findings.md`

## 会话：2026-04-21（Task 9）

### 阶段 2：Phase 2 最小 warning 策略收敛
- **状态：** complete
- **执行的操作：**
  - 使用 TDD 先补失败测试，再对 Phase 2 的低概率边界做最小修正：`tests/test_corruption_isolator.py` 新增同日同名坏图覆盖 warning 用例，`tests/test_archive_indexer.py` 新增同批次相同 hash / 疑似碰撞 warning 与 `pending_inbox_files` 统计用例。
  - 更新 `src/infrastructure/corruption_isolator.py`：当 `_Trash/Corrupted/[Date]/<basename>` 已存在时，不改变当前 `Path.replace()` 覆盖语义，但会记录包含 source/target 的 warning，显式提醒用户坏图隔离发生覆盖。
  - 更新 `src/infrastructure/deduplication.py`：为 `HashedInboxFile` 补充 `file_size`，供归档阶段区分同批次重复候选与疑似 hash 碰撞。
  - 更新 `src/infrastructure/archive_indexer.py`：对同批次后续命中的相同 hash 文件不再静默跳过，而是按 `file_size` 分别记录“同批次重复候选”或“疑似 xxHash64 碰撞” warning，并把后续文件保留在 `Inbox`；当前运行只归档首个文件。
  - 更新 `src/ui/cli.py`：`pending_inbox_files` 改为显式扫描当前 `Inbox` 中仍残留的受支持图片数，避免 defer 场景下的统计失真。
  - 重新执行 `python3 -m unittest tests.test_corruption_isolator tests.test_archive_indexer`，确认新增 warning/统计测试通过；再执行 `python3 -W error::ResourceWarning -m unittest tests.test_end_to_end_no_ai_loop tests.test_archive_indexer tests.test_deduplication tests.test_corruption_isolator tests.test_inbox_scanner`，确认 Phase 2 相关 15/15 用例通过。
- **创建/修改的文件：**
  - `tests/test_corruption_isolator.py`
  - `tests/test_archive_indexer.py`
  - `src/infrastructure/corruption_isolator.py`
  - `src/infrastructure/deduplication.py`
  - `src/infrastructure/archive_indexer.py`
  - `src/ui/cli.py`
  - `findings.md`
  - `progress.md`

### 阶段 2：Task 9 验证无 AI 最小闭环
- **状态：** complete
- **执行的操作：**
  - 使用 TDD 新增 `tests/test_end_to_end_no_ai_loop.py`，把当前阶段已落地的 Task 5-8 串成一个真实端到端场景：扫描 `Inbox`、隔离坏图、按 DB+磁盘真相去重、归档有效文件、并校验 `assets` 表最终状态。
  - 首次执行 `python3 -m unittest tests.test_end_to_end_no_ai_loop` 时，只暴露出端到端测试对 SQLite 排序结果的错误假设，而非生产代码缺口；修正断言顺序后再次验证通过。
  - 端到端场景覆盖了四类输入：应归档的新文件、应移入 `_Trash/Corrupted/[Date]/` 的坏图、应直接删除的重复副本、以及应被静默忽略并留在 `Inbox` 的不支持格式。
  - 更新 `task_plan.md`：勾选 Task 9，并将阶段 2 状态从 `in_progress` 改为 `complete`。
- **创建/修改的文件：**
  - `tests/test_end_to_end_no_ai_loop.py`
  - `task_plan.md`
  - `progress.md`

## 会话：2026-04-21（Task 8）

### 阶段 2：Task 8 实现最小归档动作
- **状态：** complete
- **执行的操作：**
  - 使用 TDD 新增 `tests/test_archive_indexer.py`，先锁定有效文件归档到 `Library/Uncategorized/`、move 后写入最小资产索引、目标重名时使用稳定后缀改名、以及 `run` 输出归档汇总的行为。
  - 首次执行 `python3 -m unittest tests.test_archive_indexer` 时，因缺少 `src.infrastructure.archive_indexer` 且 `run` 未接入归档逻辑而失败，确认测试覆盖到待实现能力。
  - 新增 `src/infrastructure/archive_indexer.py`，实现最小归档动作：对 Task 7 留下的 `HashedInboxFile` 先确定目标路径，再同步移动到 `Library/Uncategorized/`，成功后构造 `AssetRecord` 并按 `file_hash` 执行最小 upsert。
  - 更新 `src/ui/cli.py`：`run` 现在串联 Task 5 扫描、Task 6 坏图隔离、Task 7 基础去重、Task 8 最小归档，并输出 `archived_inbox_files` 汇总。
  - 目标重名时采用 `stem__{hash[:8]}.ext` 的稳定后缀策略，避免覆盖已有 `Library` 实体；若仍冲突，再追加递增序号。
  - 更新 `task_plan.md` 勾选 Task 8；阶段 2 仍保持 `in_progress`，因为 Task 9 端到端验证尚未完成。
- **创建/修改的文件：**
  - `tests/test_archive_indexer.py`
  - `src/infrastructure/archive_indexer.py`
  - `src/ui/cli.py`
  - `task_plan.md`
  - `progress.md`

## 会话：2026-04-21（Task 7）

### 阶段 2：Task 7 实现 xxHash64 与基础去重
- **状态：** complete
- **执行的操作：**
  - 使用 TDD 新增 `tests/test_deduplication.py`，先锁定真实 xxHash64 计算、命中存活 `Library/...` 实体时删除 `Inbox` 冗余副本、命中 stale 索引时继续 pending、以及 `run` 输出重复文件汇总的行为。
  - 首次执行 `python3 -m unittest tests.test_deduplication` 时，因缺少 `src.infrastructure.deduplication` 且 `run` 未接入去重逻辑而失败，确认测试覆盖到待实现能力。
  - 新增 `src/infrastructure/deduplication.py`，实现 `compute_xxhash64()` 与 `isolate_duplicates()`：对 Task 6 留下的有效文件按块计算 xxHash64，只读查询 `assets.file_hash`，并仅在 `status == NORMAL` 且 `Library/...` 物理文件真实存在时判定为重复并删除 `Inbox` 副本。
  - 更新 `src/ui/cli.py`：`run` 现在串联 Task 5 扫描、Task 6 坏图隔离、Task 7 基础去重，并输出 `duplicate_inbox_files` 汇总。
  - 更新 `pyproject.toml`，补充 `xxhash` 运行依赖声明。
  - 修正新测试中的 schema 初始化与 sqlite 连接关闭方式：插入测试资产前先用 `DatabaseManager` 初始化 schema，并改为 `contextlib.closing(sqlite3.connect(...))` 显式关闭连接，清除 `ResourceWarning`。
  - 更新 `task_plan.md` 勾选 Task 7；阶段 2 仍保持 `in_progress`，因为 Task 8/9 尚未完成。
- **创建/修改的文件：**
  - `tests/test_deduplication.py`
  - `src/infrastructure/deduplication.py`
  - `src/ui/cli.py`
  - `pyproject.toml`
  - `task_plan.md`
  - `progress.md`

## 会话：2026-04-21

### 阶段 2：Task 6 实现损坏文件隔离
- **状态：** complete
- **执行的操作：**
  - 使用 TDD 新增 `tests/test_corruption_isolator.py`，先锁定真实 Pillow `Image.verify()` 校验、坏图移动到 `_Trash/Corrupted/YYYY-MM-DD/`、以及 `run` 输出坏图汇总的行为。
  - 首次执行 `python3 -m unittest tests.test_corruption_isolator` 时，因 `src.infrastructure.corruption_isolator` 尚不存在且 `run` 未接入坏图隔离而失败，确认测试覆盖了待实现能力。
  - 新增 `src/infrastructure/corruption_isolator.py`，实现基于 Pillow 的坏图校验与日期目录隔离，并把有效候选文件与坏图结果分开返回。
  - 更新 `src/ui/cli.py`：`run` 现在先执行 Task 5 扫描，再隔离坏图，输出 `pending_inbox_files` 与 `corrupted_inbox_files` 汇总。
  - 更新 `pyproject.toml`，补充 `Pillow` 运行依赖声明，并同步 `task_plan.md`：勾选 Task 5 / Task 6，阶段 2 状态改为 `in_progress`。
  - 清理 `src/infrastructure/corruption_isolator.py` 的 `lsp_diagnostics` 告警，补齐 `_ = ...` 接收 `Path.replace()` 返回值。
  - 重新执行 `python3 -m unittest tests.test_corruption_isolator tests.test_inbox_scanner tests.test_cli_help tests.test_workspace_contract tests.test_db_contract tests.test_config_validation tests.test_lock_manager tests.test_shadow_controller tests.test_workspace_context`，确认相关回归验证全部通过。
- **创建/修改的文件：**
  - `tests/test_corruption_isolator.py`
  - `src/infrastructure/corruption_isolator.py`
  - `src/ui/cli.py`
  - `pyproject.toml`
  - `task_plan.md`
  - `progress.md`

## 会话：2026-04-20

### 阶段 1：Task 4 建立最小验证骨架
- **状态：** complete
- **执行的操作：**
  - 新增 `tests/test_config_validation.py`，冻结 `WorkspaceContext.load_app_config()` 对 YAML 语法错误与 workspace extra 字段的 Fail-Fast 校验。
  - 新增 `tests/test_lock_manager.py`，覆盖锁文件已存在时的 `WorkspaceLockedError` 元数据解析，以及损坏锁文件回退到 `Unknown/Corrupted` 的行为。
  - 新增 `tests/test_shadow_controller.py`，冻结 `ShadowController.stage()` 在源库/影子库指纹不一致时抛出 `ShadowConflictError` 的冲突路径。
  - 新增 `tests/test_workspace_context.py`，覆盖 `WorkspaceContext.bootstrap()` 在 direct/shadow 模式下的生命周期边界：活动 DB 路径选择、锁文件存在/释放、shadow 模式退出后回写源库并保留可读 schema。
  - 新增测试首次运行即通过，说明 Task 4 的核心边界行为已存在于代码中；本轮的主要产出是把这些边界显式冻结为最小验证骨架，而不是继续修改生产代码。
  - 清理 4 个新测试文件的 `lsp_diagnostics` 告警，补齐 `_ = ...`、显式字符串拼接与 sqlite 查询结果类型收窄。
  - 重新执行 `python3 -m unittest tests.test_cli_help tests.test_workspace_contract tests.test_db_contract tests.test_config_validation tests.test_lock_manager tests.test_shadow_controller tests.test_workspace_context`，确认 19/19 用例通过。
- **创建/修改的文件：**
  - `tests/test_config_validation.py`
  - `tests/test_lock_manager.py`
  - `tests/test_shadow_controller.py`
  - `tests/test_workspace_context.py`

### 阶段 1：Task 3 冻结 DB 合同
- **状态：** complete
- **执行的操作：**
  - 新增 `tests/test_db_contract.py`，锁定 `assets + asset_vectors` 两表 schema、`asset_vectors` 复合主键与 `asset_id -> assets.id ON DELETE CASCADE` 外键合同。
  - 更新 `src/domain/models.py`：将 `AssetRecord` 收紧为 `extra="forbid"`，新增 `AssetVectorRecord`，显式表达 `asset_id / model_name / vector_blob / update_timestamp`。
  - 在审查与怀疑式验证中发现 `AssetRecord.model_validate(..., from_attributes=True)` 仍会接受 attribute-source 上的额外向量字段，因此补充 attribute-source 回归测试与路径负例测试，进一步冻结 DB 合同。
  - 为 `AssetRecord` 增加 `@model_validator(mode="before")`，统一拒绝 attribute-source 上的额外字段混入，确保 mapping 输入与对象属性输入都遵守主表合同。
  - 重新执行 `python3 -m unittest tests.test_db_contract tests.test_workspace_contract tests.test_cli_help`，确认 12/12 用例通过，并将 `src/domain/models.py` 与 `tests/test_db_contract.py` 的 `lsp_diagnostics` 清理为无告警。
- **创建/修改的文件：**
  - `src/domain/models.py`
  - `tests/test_db_contract.py`

### 阶段 1：Task 2 固化 Workspace 契约
- **状态：** complete
- **执行的操作：**
  - 新增 `tests/test_workspace_contract.py`，先验证 `init` 对不存在目录/非空目录的拒绝行为，以及 `run` / `info` 对缺少必备目录、缺少 `metadata.db` 的 Fail-Fast 行为。
  - 首次运行 `python3 -m unittest tests.test_workspace_contract` 时，因 `src.core.workspace_contract` 尚不存在而失败，确认测试确实覆盖到待实现能力。
  - 新增 `src/core/workspace_contract.py`，集中定义 `ensure_init_target_ready()` 与 `validate_runtime_workspace()`，把 `init` 与 `run/info` 的工作区契约收敛到统一 helper。
  - 更新 `src/ui/cli.py`：`init` 现在只接受已存在且为空的目标目录，不再自动创建根目录。
  - 更新 `src/core/context.py`：运行态在加载 YAML 前统一校验完整工作区骨架、`metadata.db` 与 `config.yaml`。
  - 重新执行 `python3 -m unittest tests.test_workspace_contract tests.test_cli_help`，确认 7/7 用例通过。
- **创建/修改的文件：**
  - `tests/test_workspace_contract.py`
  - `src/core/workspace_contract.py`
  - `src/ui/cli.py`
  - `src/core/context.py`

### 阶段 1：Task 1 建立项目运行基线
- **状态：** complete
- **执行的操作：**
  - 新增根级 `pyproject.toml`，声明 `rich`、`typer`、`PyYAML`、`pydantic`、`SQLAlchemy` 五个最小运行依赖。
  - 使用 TDD 新增 `tests/test_cli_help.py`，先以 `python3 -m unittest tests.test_cli_help` 观察两个 help 入口因缺少 `rich` 失败。
  - 将 `main.py` 与 `src/__main__.py` 改为延迟导入完整 CLI；当仅请求 `--help` 且依赖缺失时，回退为最小 bootstrap help 输出，避免导入阶段直接失败。
  - 重新执行 `python3 -m unittest tests.test_cli_help`，并单独验证 `python3 main.py --help`、`python3 -m src --help`，确认两个入口都能启动。
- **创建/修改的文件：**
  - `pyproject.toml`
  - `main.py`
  - `src/__main__.py`
  - `tests/test_cli_help.py`

### 文档审视与规划重整
- **状态：** complete
- **执行的操作：**
  - 并行复核 SRS、顶层架构、phase 参考文档、任务规划文件与当前 `src/` 代码真相。
  - 结合专项评审结果，重新划清 SRS / `docs/00` / `docs/01` / `docs/02` / `task_plan.md` / `findings.md` / `progress.md` / `AGENTS.md` 的职责边界。
  - 将 SRS 的数据字典收敛为 `assets + asset_vectors` 分表，并统一 `reindex` 围绕向量表模型身份与更新时间设计。
  - 将详细里程碑从 `docs/00_Global_Architecture.md` 收敛回 `task_plan.md`，并重排 M4-M7 的范围。
  - 将测试与验证要求前置到 M1-M3，明确 Anime 先于 Coser/Agency 落地。
- **创建/修改的文件：**
  - `docs/需求规格说明书 (SRS).md`
  - `docs/00_Global_Architecture.md`
  - `docs/01_Bootstrap_and_Config.md`
  - `docs/02_Core_Engine_and_Persistence.md`
  - `task_plan.md`
  - `findings.md`
  - `progress.md`
  - `AGENTS.md`

## 会话：2026-04-19

### 阶段 0：计划与文档固化
- **状态：** complete
- **开始时间：** 2026-04-19
- 执行的操作：
  - 基于 SRS 与 `docs/00_Global_Architecture.md` 重排推荐开发顺序。
  - 创建 `task_plan.md`、`progress.md`、`findings.md` 作为持久化执行文件。
  - 更新 `docs/00_Global_Architecture.md` 的推荐开发顺序与文档分工。
  - 更新 `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 的定位说明。
- 创建/修改的文件：
  - `task_plan.md`
  - `progress.md`
  - `findings.md`
  - `docs/00_Global_Architecture.md`
  - `docs/01_Bootstrap_and_Config.md`
  - `docs/02_Core_Engine_and_Persistence.md`

### 阶段 1：运行基线与核心边界
- **状态：** pending
- 执行的操作：
  - 尚未开始代码实现。
- 创建/修改的文件：
  - 无

## 测试结果
| 测试 | 输入 | 预期结果 | 实际结果 | 状态 |
|------|------|---------|---------|------|
| 文档一致性复核 | 人工对照 `src/`、SRS、`docs/00/01/02`、`task_plan.md`、`findings.md`、`AGENTS.md` | 文档边界、schema、里程碑与代码真相一致 | 已完成调整，待后续实现继续按新边界推进 | 通过 |
| Root CLI 帮助 | `python3 main.py --help` | 进入 CLI 帮助输出 | 已输出最小 bootstrap help，并提示缺失依赖 | 通过 |
| Package CLI 帮助 | `python3 -m src --help` | 进入 CLI 帮助输出 | 已输出最小 bootstrap help，并提示缺失依赖 | 通过 |
| CLI help 冒烟测试 | `python3 -m unittest tests.test_cli_help` | 两个 help 入口返回码为 0 且输出命令列表 | 2/2 用例通过 | 通过 |
| Workspace 契约测试 | `python3 -m unittest tests.test_workspace_contract tests.test_cli_help` | `init/run/info` 契约收紧后仍保持 help 路径可用，且 workspace 边界测试通过 | 7/7 用例通过 | 通过 |
| DB 合同测试 | `python3 -m unittest tests.test_db_contract tests.test_workspace_contract tests.test_cli_help` | 冻结 `assets + asset_vectors` 分表、路径合同与主表/向量表边界 | 12/12 用例通过 | 通过 |
| M1 最小验证骨架 | `python3 -m unittest tests.test_cli_help tests.test_workspace_contract tests.test_db_contract tests.test_config_validation tests.test_lock_manager tests.test_shadow_controller tests.test_workspace_context` | 配置校验、相对路径、锁冲突、shadow 冲突与 direct/shadow 生命周期全部具备最小回归验证 | 19/19 用例通过 | 通过 |

## 错误日志
| 时间戳 | 错误 | 尝试次数 | 解决方案 |
|--------|------|---------|---------|
| 2026-04-19 | `ModuleNotFoundError: No module named 'rich'` | 1 | 在 Task 1 中补齐依赖声明并重新验证 CLI 启动。 |
| 2026-04-20 | `lsp_diagnostics` 无法运行 Python 文件检查 | 1 | 当前环境未安装 `basedpyright-langserver`，本轮以 unittest 和命令级验证作为证据。 |
| 2026-04-20 | `tests.test_workspace_contract` 首次运行失败：`ModuleNotFoundError: src.core.workspace_contract` | 1 | 按 TDD 补齐独立的 workspace 契约模块，再让 CLI/context 接入。 |
| 2026-04-20 | Task 3 初次自验发现 `AssetRecord.model_validate(..., from_attributes=True)` 接受额外向量字段 | 1 | 先补失败测试锁定 attribute-source 漏洞，再在 `AssetRecord` 增加前置模型校验统一拒绝额外属性输入。 |

## 五问重启检查
| 问题 | 答案 |
|------|------|
| 我在哪里？ | 阶段 1 正在推进，Task 1 与 Task 2 已完成。 |
| 我要去哪里？ | M1 已完成，下一步进入无 AI 最小整理闭环与恢复能力建设。 |
| 目标是什么？ | 以可恢复、可追踪的顺序推进 ImageETL 落地。 |
| 我学到了什么？ | 见 `findings.md`。 |
| 我做了什么？ | 已完成 Task 1-4：补齐运行依赖、收紧 Workspace 契约、冻结 DB 合同，并为配置/路径/锁/shadow/生命周期建立最小验证骨架。 |

---
*每个阶段完成后或遇到错误时更新此文件*
