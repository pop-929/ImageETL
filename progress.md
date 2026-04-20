# 进度日志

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
