# ImageETL Non-Negotiables (Hard Constraints Summary)

本文件用于被 prompts 引用的“硬约束摘要”。它是护栏，不是实现细节来源；实现细节优先以“输入子模块文档”为准。

## Core Principles

- Dual Sovereignty
  - Disk is Truth
  - DB is Index/Cache
  - FS/DB 冲突以 FS 为准；通过 `maintain --repair` 修复索引

- Fail-Fast
  - 锁冲突、影子库冲突、硬件后端不可用：立即抛异常/退出并打印 Traceback
  - 禁止静默降级或自动覆盖用户数据

- Configuration Segregation
  - 业务静态规则：写入 `.image_etl/config.yaml`
  - 运行时/硬件参数：只能来自 CLI（如 `--device`、`--shadow-mode`、`--ai-concurrency`），禁止写回 YAML

## Concurrency & Persistence

- asyncio 仅用于 TUI 事件循环；核心业务逻辑用线程池 + semaphore 控制 AI 并发
- SQLite 写入采用 Single Writer Actor + write-behind queue，避免 `database is locked`
- 允许最终一致性：文件移动需同步（`os.rename`/`os.replace`），DB 更新可滞后；异常退出导致 DB 滞后是预期，通过维护命令修复

## Path & Data Rules

- DB 中路径一律存 POSIX 风格 `/` 分隔的相对路径
- 仅在 FS 边界将路径转换为当前 OS 分隔符
- `Library/Model` 等硬链接视图属于易失派生视图：禁止作为真相实体入库
