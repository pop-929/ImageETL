<!--
 * @Description: 
 * @Author: pop
 * @E-mail: pop929@qq.com
 * @Date: 2026-02-16 18:19:03
 * @Version: 1.0.1
 * @LastEditTime: 2026-03-08 16:42:23
-->
# Copilot 指令（ImageETL）

## 现状与“真相来源”
- 当前仓库实现非常精简：`src/__main__.py` 为空；主要以设计文档为准。
- 编码前先阅读：`docs/00_Global_Architecture.md`、`docs/需求规格说明书 (SRS).md`。

## 核心架构原则（实现时必须遵守）
- **双主权**：文件系统是最终真相（Disk is Truth），数据库只是索引/缓存（DB is Index）。DB 与 FS 冲突时以 FS 为准，靠 `maintain --repair` 重建索引。
- **Fail-Fast**：环境/锁/影子库冲突等问题应立即抛异常退出并打印 Traceback；不要静默降级或自动覆盖。
- **配置分层**：
  - 业务静态规则进 `.image_etl/config.yaml`（可迁移、与机器无关）。
  - 运行时/硬件参数走 CLI（例如 `--device`、`--shadow-mode`、`--ai-concurrency`），禁止写回 YAML。

## 计划中的模块边界（新增代码请按此落位）
> 这些目录结构在文档中已定义（实现尚未落地时，新增文件请遵循该布局）。
- `src/ui/`：Typer CLI（命令：`init` / `run` / `maintain`），Rich 渲染组件。
- `src/core/`：配置与上下文（Pydantic v2 Settings/Models、WorkspaceContext、异常、日志桥接）。
- `src/domain/`：纯业务逻辑（无 I/O 副作用）。
- `src/infrastructure/`：FS/DB/推理后端等副作用网关。
- `src/pipelines/`：场景编排（anime/coser/agency + maintenance）。

## 并发与持久化约束
- **asyncio 仅用于 TUI 事件循环**；核心业务逻辑用线程池（I/O、hash、move）+ `Semaphore` 限制 AI 推理并发（`--ai-concurrency`）。
- SQLite 写入采用 **Single Writer Actor**（队列写后缓冲 / write-behind），避免 `database is locked`。
- 允许最终一致性：文件移动需同步（`os.rename`/`os.replace`），DB 更新可延迟入队；异常退出导致 DB 滞后是“预期行为”，通过维护命令修复。

## 路径与数据规范
- DB 中路径一律存 **POSIX 风格 `/` 分隔的相对路径**（与挂载点/盘符解耦）；仅在 FS 边界做 OS 分隔符转换。
- `Library/Model`（硬链接视图）等派生视图属于易失数据：禁止作为“真相实体”入库（参见全局架构文档）。

## 关键集成点（按文档选型实现）
- Python 版本目标：**3.12+**。
- CLI：Typer；TUI：Rich；Schema：Pydantic v2；DB：SQLAlchemy Core（禁用 ORM Session）。
- AI Runtime：ONNX / Torch（启动时按 `--device` 做可用性校验；不自动降级）。

## 对 AI 代理的工作方式要求
- 若需要新增命令/模块：先对齐 SRS 中的工作区结构（`.image_etl/metadata.db`、`.image_etl/.lock`、`Inbox/`、`Library/`、`Review/`、`_Trash/`）。
- 检测到“影子库冲突/锁冲突”时：**停止并输出清晰错误**，让用户手工决策（不要自动删除/覆盖）。

## 注释规范
- 关键函数和关键步骤必须使用注释简要的说明逻辑
- 所有注释必须使用中文
- Python函数类注释标准：使用 Google Style + Type Hints