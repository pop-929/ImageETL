# 00_Global_Architecture

- **Version**: 2.4.0 (Power User Edition)
- **Status**: Current
- **Ref**: ImageETL SRS v2.3
- ​**Author**: AI Architectural Strategist

## 0. 文档分工与执行真相 (Document Roles)

- `docs/需求规格说明书 (SRS).md`：定义产品范围、功能需求与约束边界。
- `docs/00_Global_Architecture.md`：定义稳定架构、核心数据流与跨阶段 ADR；**不再承担当前实施顺序维护**。
- `docs/01_Bootstrap_and_Config.md`：保留 Phase 1 的设计意图、接口契约与历史背景，不承担任务跟踪。
- `docs/02_Core_Engine_and_Persistence.md`：保留 Phase 2 的设计意图、接口契约与历史背景，不承担任务跟踪。
- 项目根目录的 `task_plan.md`、`progress.md`、`findings.md`：分别负责当前实施顺序、执行进度与关键发现。
- 判定规则：当前实现行为以可执行代码为准；当前里程碑顺序、任务状态与阶段裁剪以 `task_plan.md` 为准；phase 文档用于保存设计意图和细节参考。
- `docs/01_Bootstrap_and_Config.md` 与 `docs/02_Core_Engine_and_Persistence.md` 仅保留参考设计价值；其中的接口签名、示例代码和流程图若与 `src/` 不一致，一律以代码为准。

## 1. 架构愿景 (Architectural Vision)

本系统专为 **Power User (PU-01)**  设计，旨在解决 Python 应用在“本地海量资产治理”场景下的性能与便携性矛盾。架构设计的核心在于  **“透明性” (Transparency)**  与  **“吞吐量” (Throughput)**  。

### 1.1 核心哲学：双主权 (Dual Sovereignty)

1. **物理即真理 (Disk is Truth)**

   - 文件系统 (File System) 是资产的最终归宿。
   - 当数据库 (DB) 与文件系统 (FS) 状态冲突时（例如 DB 记录文件在 A，但 FS 中文件在 B），**以 FS 为准**。
   - **实体与视图分离**: 仅物理存储实体（Physical Entities）代表真理；通过硬链接生成的视图（Volatile Views）视为派生数据，**严禁**入库。
   - 系统不尝试“回滚”文件操作来迁就 DB，而是通过 `maintain --repair` 重建 DB 索引。
2. **逻辑即索引 (DB is Index)**

   - SQLite 数据库不仅是持久化存储，更是为了“快速检索”和“去重查询”而存在的**易失性缓存**。
   - 允许在极端情况下（如磁盘损坏）直接丢弃 `.db` 文件，并通过全量扫描重建。
3. **工具化而非保姆化 (Tooling over Nanny)**

   - ​**Fail-Fast**​: 遇到环境问题（如 Temp 目录权限不足、GPU 驱动不匹配、影子库 Hash 冲突），系统​**立即崩溃并打印 Traceback**，而不是尝试自动降级或静默修复。
   - ​**User Intervention**: 相信用户具备处理文件冲突和执行 CLI 修复指令的能力。

### 1.2 性能优先策略 (Throughput First)

1. **最终一致性 (Eventual Consistency)**

   - 为了极致的 I/O 吞吐，系统采用 **Write-Behind (写后缓冲)**  模式。
   - 文件物理移动 (`os.rename`) 必须同步执行，但 DB 元数据更新允许在内存队列中滞后。
   - ​**代价**​: 若进程在队列排空前被 `kill -9`​，会导致 DB 状态缺失。这是设计预期的行为，由 `repair` 指令修复。
2. **确定性环境 (Deterministic Environment)**

   - 拒绝隐式扫描。工作区路径、硬件后端必须通过 CLI 参数或 Config 显式指定。

## 2. 技术栈与工程约束 (Tech Stack & Constraints)

|**领域**|**选型**|**约束与决策 (ADR)**|
| --| --| --------------------------------------------------------------------------------------------------------------------------------------------------------------|
|**Runtime**|**Python 3.12+**|利用`typing.Self`​,`pathlib.Path`​。**asyncio 仅用于 TUI 事件循环，严禁用于核心业务逻辑**。|
|**CLI Framework**|**Typer**|基于 Type Hint 的强类型参数解析，构建`run`​,`maintain`等多级命令。|
|**TUI Renderer**|**Rich**|**关键决策**。负责进度条、实时日志表格 (Live Table)、异常 Traceback 的美化渲染，提供“高透明度”的运行时反馈。|
|**Data Schema**|**Pydantic v2**|**Schema is Law**. 核心实体与 Config 必须经过 Model 校验，确保脏数据被拒之门外。|
|**Database**|**SQLAlchemy (Core)**|**单线程写模式 (Single Writer)** 。仅使用 Core (Table API)，禁用 ORM Session 以避免对象状态追踪开销。使用 Connection Pool (Engine) 管理多线程读取，仅在 Actor 写入线程中持有独占 Connection。|
|**Concurrency**|**Thread Pool + Semaphore**|**General**: 线程池处理高并发 I/O (Hash/Move)。<br />**AI**: 使用 `Semaphore`​ 限制推理并发数（由 CLI `--ai-concurrency` 控制），避免资源过载。<br />DB 写入使用单例 Actor。<br />|
|**AI Runtime**|**ONNX / Torch**|**Fail-Fast**: 启动时校验 CLI 参数 (--device) 指定的后端。若环境不支持，抛出`EnvironmentError`并退出。|

## 3. 系统顶层结构 (Top-Level Structure)

采用  **“六边形架构” (Hexagonal)**  的变体，核心在于将“具体的业务场景”与“通用的基础设施”彻底分离。以下目录是**目标稳定架构**；当前代码只实现了其中的 bootstrap/runtime/core engine 子集，未落地模块的推进顺序由 `task_plan.md` 维护。

```
src/
├── __main__.py             # 极简入口 (Entrypoint): 全局异常捕获与 Rich Traceback 配置
├── core/                   # 核心原语 (无业务逻辑)
│   ├── config.py           # Pydantic Settings (加载 config.yaml)
│   ├── context.py          # WorkspaceContext (持有 DB引擎, 锁, 路径锚点)
│   ├── exceptions.py       # 领域异常 (Domain Exceptions)
│   └── logging.py          # 日志配置: Loguru -> RichHandler 桥接
├── domain/                 # 纯业务逻辑 (Pure Python)
│   ├── models.py           # 核心实体 (FileRecord, WorkModeEnum, AssetStatus)
│   ├── hashing.py          # xxHash64 计算封装
│   └── rules.py            # 通用规则 (逻辑删除判定, 路径长度校验)
├── infrastructure/         # 基础设施 (副作用层)
│   ├── fs.py               # 文件操作网关 (NFC 标准化, Atomic Move, Safe Delete)
│   ├── db.py               # SQLite 连接管理 & Shadow Mode 挂载逻辑
│   ├── inference.py        # ONNX/Torch 包装器 (工厂模式加载后端)
│   └── queue.py            # PersistenceQueue (高吞吐写入缓冲)
├── pipelines/              # 场景编排器 (Orchestrators)
│   ├── router.py           # 场景路由工厂 (Scenario Router)
│   ├── anime_flow.py       # [场景1] 二次元散图: Tagging -> 层级分类 (Char/Series)
│   ├── coser_flow.py       # [场景2] Coser: 人脸聚类 -> MinHash 套图去重/优选
│   ├── agency_flow.py      # [场景3] 机构: 目录解析 -> 软链接聚合
│   └── maintenance.py      # 运维流: Repair/Reindex
└── ui/                     # 交互层 (IO 边界)
    ├── cli.py              # Typer 命令定义
    └── renderer.py         # Rich TUI 组件 (Live Table, Progress Bar)

```

## 4. 关键数据流设计 (Critical Data Flows)

### 4.1 影子模式生命周期 (Shadow Mode Lifecycle)

针对 NAS/SMB 场景，将 DB 搬运至本地 Temp 目录运行。逻辑必须严谨，防止脑裂。

- **P0: 启动检查 (Startup Check)**

  1. 若未开启 `--shadow-mode`: 直接连接 Workspace DB，跳过后续步骤。
  2. 若开启: 计算 `Workspace/.image_etl/metadata.db` 的指纹 (Size + ModifiedTime 或 Head Hash)。
  3. 检查 `%TEMP%/ImageETL/{Workspace_Name}_{UID}.db` 是否存在:

     - ​**不存在**​: 执行 `copy2(WorkspaceDB, TempDB)`。启动通过。
     - ​**存在**: 对比指纹。

       - ​**指纹一致**: 说明上次正常退出或未修改。启动通过。
       - ​**指纹不一致 (冲突)** ​: ​**CRITICAL STOP**。

         - 说明：本地缓存是脏的（上次 Crash 未回写），或者远程 DB 被其他机器修改了。
         - 动作：打印错误 "Shadow DB Conflict"。
         - 建议：用户需手动删除 Temp 文件（丢弃本地进度）或 覆盖远程文件（强制推）。拒绝自动决策。
- **P1: 运行时 (Runtime)**

  - 所有 SQL `INSERT/SELECT`​ 操作均指向 `TempDB`。
  - Journal Mode 设为 `WAL` 以提升本地性能。
- **P2: 安全退出 (Safe Shutdown)**

  1. 停止接收新任务。
  2. 等待 `PersistenceQueue` 排空。
  3. 执行 `VACUUM`​ 压缩 `TempDB`。
  4. ​**原子回写 (Atomic Write-Back)** :

     - ​`copy2(TempDB, WorkspaceDB.new)` (上传副本)
     - ​`os.replace(WorkspaceDB.new, WorkspaceDB)` (原子替换)

### 4.2 高吞吐摄入流 (Write-Behind Pipeline)

```mermaid
graph LR
    subgraph Workers [ThreadPoolExecutor]
        A[File] -->|Read| B(xxHash)
        B -->|Inference| C(AI Model)
        C -->|Scenario Rules| D{Decision?}
        D -- Move/Delete --> E[OS Rename]
    end

    subgraph Memory [In-Memory Queue]
        E -->|Push Record| Q[PersistenceQueue]
    end

    subgraph DB_Actor [Single Thread]
        Q -->|Pop Batch| F[SQL Insert]
        F -->|Commit| G[(SQLite)]
    end

    subgraph TUI [Rich Live Render]
        E -.->|Update| H[Progress Bar]
        F -.->|Log| I[Live Log Table]
    end
```

## 5. 交付边界与分阶段原则 (Delivery Boundaries)

当前交付策略遵循“**先边界、后闭环、先恢复、再扩展场景与交互层**”的顺序，但**详细里程碑、任务拆解与当前状态一律由 `task_plan.md` 维护**。本节只保留不会频繁波动的交付原则。

### 5.1 固定交付原则

1. **M1-M3 优先于后续能力扩展**

   - 在 bootstrap / workspace / lock / shadow / schema / minimal ingest / repair 没有收敛前，不引入复杂场景与 UI 扩展。
   - 这保证了 `Disk is Truth`、Fail-Fast、workspace portability 这些基础契约不会在后期返工。

2. **恢复能力先于高吞吐能力**

   - `maintain --repair` 必须早于完整的 write-behind 队列落地。
   - 原因是最终一致性允许 DB 滞后于文件系统，必须先提供收敛路径，才能安全提高吞吐。

3. **验证随里程碑前移，而不是延后到收尾阶段**

   - 锁冲突、shadow 冲突、路径约束、配置校验、repair 基础行为等必须随对应里程碑同步验收。
   - 测试与验证不是单独的尾声阶段，而是每个关键边界冻结时的配套产物。

4. **场景按复杂度逐步扩展**

   - 先完成无 AI 最小闭环，再完成最小 AI runtime + 单场景落地。
   - Anime 是第一个落地主场景；Coser 与 Agency 作为后续能力递进，不应与第一条 AI 主线同时推进。

5. **运维命令分层落地**

   - `maintain --repair` 属于主线恢复能力。
   - `maintain --reindex`、`maintain --hardlink` 属于建立在向量与派生视图之上的后续运维能力。

### 5.2 当前适用范围说明

- 以当前代码真相来看，文档体系已经足以直接支撑 **M1-M3** 的推进。
- 从 **M4** 起，仍属于目标架构主导区，必须由 `task_plan.md` 显式裁剪范围后再实施，避免把“目标架构”误当成“当前实施合同”。

## 6. 架构决策记录 (ADR Matrix)

|**ID**|**决策项**|**选型/结果**|**核心理由 (The "Why")**|
| --| --| --| --------------------------------------------------------------------------------------------------------------------------|
|**ADR-01**|**TUI 框架**|**Rich**|​`curses`​太底层，`tqdm`交互性弱。Rich 提供了现代化的 Live Table 和 Layout 能力，能极好地展示并发任务状态，符合“高透明性”要求。|
|**ADR-02**|**故障恢复**|**No Auto Recovery**|当检测到 Shadow DB 冲突或环境异常时，直接退出。Power User 需要明确的控制权，自动覆盖可能导致灾难性的数据丢失。|
|**ADR-03**|**DB 写模式**|**Single-Thread Actor**|SQLite 对并发写支持有限。通过内存队列 + 单例写线程，将随机并发写转化为串行流，消除`database is locked`错误。|
|**ADR-04**|**配置策略**|**Environment Segregation**|硬件后端、线程数等运行时参数必须通过 CLI 注入，严禁 写入 config.yaml。确保工作区配置仅包含业务规则，实现跨设备便携运行。|
|**ADR-05**|**路径处理**|**POSIX Normalized**|数据库中一律存储`/`​分隔的相对路径。仅在`fs.py`​最终调用 OS API 时转换为`\\`(Windows)。确保 DB 可在不同 OS 间无缝迁移。|
|**ADR-06**|**场景路由**|**Static Strategy**|一个工作区在`init`时即绑定一种 Scenario。避免运行时动态判断场景带来的逻辑复杂度与误判风险。|
