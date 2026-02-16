# 00_Global_Architecture

- **Version**: 2.2.3 (Power User Edition)
- ​**Status**: Final
- **Ref**: ImageETL SRS v2.2
- ​**Author**: AI Architectural Strategist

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

采用  **“六边形架构” (Hexagonal)**  的变体，核心在于将“具体的业务场景”与“通用的基础设施”彻底分离。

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

## 5. 演进路线图 (Detailed Evolution Roadmap)

基于“先骨架，后血肉，再大脑”的原则，我们将项目拆分为 6 个可独立验收的阶段。

### Phase 1: The Bootstrap (骨架与配置)

- ​**目标**: 跑通 CLI 入口，验证环境约束，建立配置系统。
- ​**功能**:

  - ​`init`​: 创建 `.image_etl`​ 目录结构和 `config.yaml`。
  - ​`run`: 加载配置，检测硬件 (CUDA/OpenVINO)，检测 Lock 文件。
  - ​**TUI**​: 引入 `Rich`，打印彩色的启动 Banner 和配置摘要。
- ​**验收**​: 执行 `python main.py run` 能正确读取配置并打印 "System Ready"，若硬件不匹配则红字报错退出。

### Phase 2: The Core Engine (数据与持久化)

- ​**目标**: 建立 DB 连接管理与 Shadow Mode 逻辑。
- ​**功能**:

  - 实现 `WorkspaceContext` 单例。
  - 实现 `db.py`​: SQLite 连接池，Schema 初始化 (`assets` 表)。
  - 实现 Shadow Mode 的启动复制与退出回写逻辑。
- ​**验收**​: 开启 `--shadow-mode` 后，能在 Temp 目录看到 DB 副本；程序退出后，Workspace 中的 DB 被正确更新。

### Phase 3: The Mover (物理引擎)

- ​**目标**: 实现高吞吐的文件摄入与去重（无 AI）。
- ​**功能**:

  - ​`IngestBuffer`: 扫描 Inbox，生成文件列表。
  - ​`Hashing`: 多线程计算 xxHash64。
  - ​`fs.py`: 实现原子移动和重命名。
  - ​`Queue`: 实现 Write-Behind 写入队列。
- ​**验收**​: 能够将 Inbox 中的 1000 张图片移动到 `Library/Uncategorized`（临时目录），并在 DB 中建立索引，且去重逻辑生效。

### Phase 4: The Brain (AI 集成)

- ​**目标**: 赋予系统视觉理解能力。
- ​**功能**:

  - 集成 `ONNX Runtime`。
  - 封装 CLIP (ViT-B-32) 和 ArcFace 模型。
  - 实现 `inference.py` 的 Factory 模式，根据 Config 加载模型。
- ​**验收**: 能够对图片输出 Vector Embedding 和 Tags 列表。

### Phase 5: The Scenarios (业务落地)

- ​**目标**: 实现三大核心场景的特化逻辑。
- ​**分步**:

  - ​**5.1 Anime Pipeline**: 实现基于 Tag 的层级分类规则 (Tier 1/2/3)。
  - ​**5.2 Coser Pipeline**: 实现 MinHash 套图比对与“优胜劣汰”逻辑。
  - ​**5.3 Agency Pipeline**: 实现目录解析与软链接生成。
- ​**验收**: 针对三个测试数据集，文件被正确归档到对应的文件夹结构中。

### Phase 6: Reliability (运维与修复)

- ​**目标**: 闭环“最终一致性”模型。
- ​**功能**:

  - ​`maintain --repair`: 扫描 Library，修补 DB 缺失记录，清理“幽灵”记录。
  - ​`maintain --reindex`: 触发 AI 模型版本升级后的重算。
  - ​`maintain --hardlink`: 解决 SRS 3.3 Mode C 中使用硬链接 (Hard Links) 导致的文件删除不同步问题
- ​**验收**​: 手动删除 DB 后，运行 `repair` 能完全根据磁盘文件重建 DB。

## 6. 架构决策记录 (ADR Matrix)

|**ID**|**决策项**|**选型/结果**|**核心理由 (The "Why")**|
| --| --| --| --------------------------------------------------------------------------------------------------------------------------|
|**ADR-01**|**TUI 框架**|**Rich**|​`curses`​太底层，`tqdm`交互性弱。Rich 提供了现代化的 Live Table 和 Layout 能力，能极好地展示并发任务状态，符合“高透明性”要求。|
|**ADR-02**|**故障恢复**|**No Auto Recovery**|当检测到 Shadow DB 冲突或环境异常时，直接退出。Power User 需要明确的控制权，自动覆盖可能导致灾难性的数据丢失。|
|**ADR-03**|**DB 写模式**|**Single-Thread Actor**|SQLite 对并发写支持有限。通过内存队列 + 单例写线程，将随机并发写转化为串行流，消除`database is locked`错误。|
|**ADR-04**|**配置策略**|**Environment Segregation**|硬件后端、线程数等运行时参数必须通过 CLI 注入，严禁 写入 config.yaml。确保工作区配置仅包含业务规则，实现跨设备便携运行。|
|**ADR-05**|**路径处理**|**POSIX Normalized**|数据库中一律存储`/`​分隔的相对路径。仅在`fs.py`​最终调用 OS API 时转换为`\\`(Windows)。确保 DB 可在不同 OS 间无缝迁移。|
|**ADR-06**|**场景路由**|**Static Strategy**|一个工作区在`init`时即绑定一种 Scenario。避免运行时动态判断场景带来的逻辑复杂度与误判风险。|
