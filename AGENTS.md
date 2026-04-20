# AGENTS

## 真相来源
- 以可执行代码为准，不以文档描述为准。当前已实现的代码主要覆盖 bootstrap/runtime/core engine 子集；任何签名、异常行为、资源生命周期都应直接以 `src/` 为最终判断依据。
- `docs/需求规格说明书 (SRS).md` 负责需求边界与数据不变量，`docs/00_Global_Architecture.md` 负责稳定架构与 ADR，`task_plan.md` 才是唯一的当前 roadmap。
- `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 只保留参考设计价值，不能当作当前接口合同直接照抄。
- 保留 `.github/copilot-instructions.md` 中已有约束：注释和 docstring 必须使用中文；Python API 使用类型注解与 Google 风格 docstring。
- 默认使用中文进行交流、说明、注释和新增文档；仅在外部协议、库接口或现有文件内容明确要求英文时例外。

## 入口点
- CLI 入口有两个：`python main.py ...` 和 `python -m src ...`；二者最终都会进入 `src/__main__.py`，先初始化 Rich logging/traceback，再调用 Typer 应用。
- 当前命令定义位于 `src/ui/cli.py`：`init`、`run`、`info`；`maintain` 仍是目标能力，尚未实现。
- `rich` 在启动阶段即被导入，因此在依赖未安装前，任何 CLI 命令都无法运行；即使是 `--help` 也会因缺少 `rich` 而失败。

## 当前实现布局
- `src/ui/cli.py`：命令定义与工作区脚手架创建。
- `src/core/config.py`：Pydantic 配置模型与运行时路径辅助逻辑。
- `src/core/context.py`：真实的 bootstrap 流程与资源生命周期管理。
- `src/infrastructure/system.py`：Fail-Fast 设备校验与原子锁处理。
- `src/infrastructure/fs_shadow.py`：shadow DB 的挂载、冲突检测与回写。
- `src/infrastructure/db.py` 和 `src/infrastructure/db_schema.py`：SQLite 引擎初始化与 schema 建表。
- `src/domain/models.py`：资产记录当前的路径/数据约束。
- 尚未实现：`maintain` 命令组、ingest/mover、queue、inference、pipelines、TUI renderer、测试套件与根级依赖清单。

## 工作区契约
- `init` 会创建 `.image_etl/`、`Inbox/`、`Library/`、`Review/`、`_Trash/`、`_Trash/Corrupted/`、`_Trash/Review_Duplicates/`，同时创建 `.image_etl/metadata.db` 并写入 `.image_etl/config.yaml`。
- `run` 和 `info` 都要求工作区中存在合法的 `.image_etl/config.yaml`；缺失或格式错误时应直接失败，不要自动修复。
- 运行时参数只保留在 CLI flag 中，如 `--device`、`--shadow-mode`、`--ai-concurrency`；不要把它们写回 YAML。

## Bootstrap 顺序
- `WorkspaceContext.bootstrap()` 的顺序是：硬件校验 -> 加载/校验 YAML -> 获取 `.image_etl/.lock` -> 初始化日志 -> 解析活动 DB 路径（shadow 或 direct）-> 初始化 DB manager/schema。
- 修改启动行为时保持这个顺序；代码刻意要求在触碰工作区前先完成硬件校验。

## Fail-Fast 规则
- 锁冲突只能人工处理。`LockManager` 使用 `open(..., "x")` 向 `.image_etl/.lock` 写入 JSON 元数据；不要自动删除陈旧锁。
- shadow mode 冲突只能人工处理。`ShadowController.stage()` 会比较源库和临时库指纹，不会自动选边，而是直接抛出 `ShadowConflictError`。
- 设备校验绝不自动降级。`cuda`/`openvino` 必须要求对应的 ONNX Runtime provider 可用；只有 `cpu` 是无条件可走的路径。

## 数据库规则
- `DatabaseManager` 创建 SQLite engine 时会强制设置 `PRAGMA journal_mode=WAL`、`synchronous=NORMAL`、`foreign_keys=ON`。
- Schema 从 `src/infrastructure/db_schema.py` 初始化；除非仓库方向发生变化，否则不要引入 ORM session 模式。
- 当前 schema 采用 `assets + asset_vectors` 分表；向量相关的模型身份与更新时间应围绕 `asset_vectors.model_name` / `update_timestamp` 设计，不要再把 `vector_blob` 或 `model_version` 塞回 `assets` 主表。
- 文件系统边界上的 DB 路径必须是绝对路径，但数据库里保存的资产路径必须保持为相对 POSIX 路径。`src/domain/models.py` 会拒绝绝对路径、反斜杠、盘符和 `..` 段。

## 常用命令
- 初始化工作区：`python main.py init /path/to/workspace --name demo --scenario anime`
- 运行 bootstrap 路径：`python main.py run /path/to/workspace --device cpu --ai-concurrency 1`
- 诊断工作区/运行时状态：`python main.py info /path/to/workspace --device cpu --ai-concurrency 1`
- 给 `run` 或 `info` 增加 `--shadow-mode` 可走 shadow DB 流程。
- 详细实施顺序、阶段裁剪与待实现命令一律查看项目根目录的 `task_plan.md`。

## 验证边界
- 仓库中没有提交根级 manifest、lockfile、测试套件、linter 配置、pre-commit 配置或 CI workflow。
- 不要猜测仓库标准命令，如 `pytest`、`ruff`、`mypy`；只记录或执行能从当前代码库中直接验证出来的检查方式。
