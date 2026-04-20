# 02_Core_Engine_and_Persistence

- **Version**: 1.5
- **Status**: Reference
- ​**Ref**: ImageETL SRS v2.2, Global Arch v2.3.0
- ​**Author**: AI Architectural Strategist

## 0. 文档定位 (Document Role)

本文档保留 Phase 2 的设计意图、接口契约与 ADR，供后续实现和回溯设计时参考。

- 当前仓库的任务顺序、阶段状态与会话进度不在此处维护，统一以项目根目录的 `task_plan.md`、`progress.md`、`findings.md` 为准。
- 若本文与当前可执行代码冲突，以代码为准。
- 若本文仅与当前实施先后顺序冲突，以 `task_plan.md` 为准。
- 当前实施顺序中，`maintain --repair` 会在完整的 queue/write-behind 落地前先实现；这是执行策略调整，不改变本文对 shadow/db/schema 的设计约束。
- 本文中的 ER 图、接口签名与流程示意只表达 Phase 2 的设计意图；当前字段命名、异常行为和资源生命周期若与 `src/infrastructure/*`、`src/core/context.py` 不一致，一律以代码为准。

## 1. 设计愿景 (Design Vision)

本模块 (Phase 2) 的核心使命是构建一个“不仅持久，且能根据物理环境变形”的状态容器。

在 Power User 的海量资产场景下，单一的存储策略无法兼顾“高吞吐写入”与“复杂特征检索”。因此，核心引擎必须实现​**双速存储 (Dual-Speed Storage)与影子主权 (Shadow Sovereignty)** 。

### 核心哲学

1. ​**分层存储 (Stratified Persistence)** ：

   - ​**Metadata (Hot)** ：路径、Hash、状态。存入主表，极度轻量，追求毫秒级全表扫描。
   - ​**Embeddings (Cold)** ：AI 特征向量。存入附表 (Sidecar Table)，仅在特定分析场景加载，避免污染数据库的 Page Cache。
2. ​**影子主权 (Shadow Sovereignty)** ：

   - 当启用 `--shadow-mode`​ 时，位于 `%TEMP%`​ 的数据库副本是​**运行时真理**。
   - ​**不可合并原则 (Immutable Conflict)** ​：启动时若发现影子库与源库指纹不一致，视为“脑裂”风险，必须**熔断**而非尝试智能合并。
3. ​**连接即配置 (Connection as Configuration)** ：

   - SQLite 的高性能参数 (`WAL`​, `Synchronous=NORMAL`​) 必须在每次建立连接时​**显式注入**，绝不依赖操作系统的默认行为。

## 2. 架构视图 (Architecture View)

### 2.1 实体关系图 (ER Diagram)

通过物理分表实现冷热分离。

```mermaid
erDiagram
    ASSETS ||--o| ASSET_VECTORS : "1:N (Partitioned)"
    
    ASSETS {
        int id PK "Auto Increment"
        string file_hash UK "xxHash64, Core Index"
        string file_path "Relative POSIX Path (from Root)"
        int status "1:Normal, 2:Trash, 3:Deleted"
        json meta_json "Ext: Size, MTime, Rating"
    }

    ASSET_VECTORS {
        int asset_id FK "On Delete CASCADE"
        string model_name "Composite PK (e.g., 'clip-vit-b32')"
        blob vector_blob "Float16 Bytes"
        string update_timestamp "For Versioning"
    }
```

### 2.2 影子模式生命周期 (Shadow Lifecycle)

```mermaid
sequenceDiagram
    participant CLI as CLI/Context
    participant SC as ShadowController
    participant WS as Workspace (NAS/HDD)
    participant TMP as Temp/RAM Disk
    participant DB as DatabaseManager

    Note over CLI, TMP: 启动阶段 (Bootstrap)
    CLI->>SC: stage(source, target)
    SC->>WS: Read Fingerprint (Size + Header Hash)
    SC->>TMP: Check Existence
    alt Conflict Detected
        TMP-->>SC: Mismatch!
        SC-->>CLI: RAISE ShadowConflictError (CRASH)
    else Clean or Sync
        SC->>TMP: Copy2 (Safe Duplicate)
    end

    Note over CLI, DB: 运行时 (Runtime)
    CLI->>DB: connect(shadow_path)
    DB->>DB: PRAGMA journal_mode=WAL
    DB->>DB: PRAGMA synchronous=NORMAL
    DB->>DB: Check & Create Schema (Idempotent)
    
    Note over CLI, WS: 退出阶段 (Teardown)
    CLI->>DB: close()
    DB->>TMP: Checkpoint & VACUUM
    CLI->>SC: commit(target, source)
    SC->>WS: Atomic Write-Back (Copy -> Rename)
```

## 3. 核心接口契约 (Core Interface Contracts)

### 3.1 领域模型 (`src/domain/models.py`)

定义业务层流转的纯 Python 对象，作为系统内部的数据交换标准。

```python
from enum import IntEnum
from typing import Optional, Any
from pydantic import BaseModel, Field, ConfigDict

class AssetStatus(IntEnum):
    """Finite State Machine for Asset Lifecycle."""
    NORMAL = 1          # In Library/Inbox
    TRASH = 2           # In _Trash (Soft Delete)
    DELETED = 3         # Physically Removed (Tombstone)

class AssetRecord(BaseModel):
    """
    The pure python representation of an asset metadata.
    Does NOT contain the heavy vector data.
    """
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None  # None for new records
    file_hash: str = Field(..., min_length=16, max_length=16)
    
    # CRITICAL: Must be relative to Workspace Root (e.g., 'Library/A.jpg')
    # NEVER store absolute paths like 'C:/Users/.../Library/A.jpg'
    file_path: str = Field(..., description="POSIX style relative path from Workspace Root")
    
    status: AssetStatus = AssetStatus.NORMAL
    meta_json: dict[str, Any] = Field(default_factory=dict)

```

### 3.2 领域异常 (`src/core/exceptions.py`)

在此处增量定义 Phase 2 所需的特定异常。

```python
class ImageETLError(Exception):
    """Base exception for the application (Defined in Phase 1)."""
    pass

class ShadowConflictError(ImageETLError):
    """
    Raised when the Shadow DB in %TEMP% does not match the signature of the Source DB.
    
    Action:
        Critical Stop. User must manually resolve the conflict by deleting
        the temp file (discard progress) or the source file (overwrite).
    """
    pass

class DatabaseConnectionError(ImageETLError):
    """Raised when SQLite connection fails or PRAGMA injection fails."""
    pass

```

### 3.3 数据库 Schema (`src/infrastructure/db_schema.py`)

使用 SQLAlchemy Core 定义物理表结构。​**Schema 即架构**，必须在此明确定义；但当前仓库的精确字段与约束应以 `src/infrastructure/db_schema.py` 为最终执行真相。

```python
import sqlalchemy as sa
from sqlalchemy import MetaData, Table, Column, Integer, String, JSON, LargeBinary, ForeignKey

# Global Metadata Registry
metadata_obj = MetaData()

# Main Table: Hot Data
t_assets = Table(
    "assets",
    metadata_obj,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("file_hash", String(16), unique=True, nullable=False, index=True),
    
    # CRITICAL: Store ONLY relative paths (e.g. "Inbox/img01.jpg")
    # This allows the entire workspace to be moved to a different drive/OS without breaking the DB.
    Column("file_path", String(1024), nullable=False), 
    
    Column("status", Integer, default=1, nullable=False, index=True),
    Column("meta_json", JSON, nullable=False, server_default="{}"),
    sqlite_autoincrement=True,
)

# Sidecar Table: Cold Data (AI Vectors)
t_vectors = Table(
    "asset_vectors",
    metadata_obj,
    Column("asset_id", Integer, ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True),
    Column("model_name", String(64), primary_key=True),
    Column("vector_blob", LargeBinary, nullable=False), # Stores numpy bytes
    Column("update_timestamp", String(32), nullable=False),
)

def init_schema(engine: sa.Engine) -> None:
    """
    Idempotent schema initialization.

    Args:
        engine: The active SQLAlchemy engine connection.

    Logic:
        1. Calls metadata_obj.create_all(engine) to create tables if they don't exist.
        2. Does not alter existing tables (migrations are out of scope for Phase 2).
    """
    ...

```

### 3.4 数据库引擎 (`src/infrastructure/db.py`)

负责连接生命周期管理、路径适配与高性能配置注入。

```python
from pathlib import Path
import sqlalchemy as sa
from typing import Generator
from contextlib import contextmanager

class DatabaseManager:
    """
    Manages the SQLite connection pool and transaction scope.
    Enforces Single-Writer constraint via architecture usage patterns.
    """

    def __init__(self, db_path: Path):
        """
        Initializes the engine and ensures schema exists.
        
        Args:
            db_path: The absolute path to the SQLite file (Workspace or Temp).

        Raises:
            DatabaseConnectionError: If the file is not writable or path is invalid.
            
        Logic:
            1. Store db_path.
            2. Call _create_engine() to initialize self.engine.
            3. Call init_schema(self.engine) to bootstrap tables.
        """
        ...

    def _create_engine(self) -> sa.Engine:
        """
        Creates SQLAlchemy engine with specific PRAGMAs for performance.
        
        Returns:
            sa.Engine: A configured SQLAlchemy engine instance.
            
        Logic:
            1. Create engine with 'sqlite:///{db_path}'.
            2. Attach a listener to the 'connect' event.
            3. On connect, execute:
               - PRAGMA journal_mode=WAL;  (Enable concurrency)
               - PRAGMA synchronous=NORMAL; (Speed up writes)
               - PRAGMA foreign_keys=ON;   (Enforce constraints)
        """
        ...

    @contextmanager
    def transaction(self) -> Generator[sa.Connection, None, None]:
        """
        Yields a connection within a transaction scope.
        Use this for INSERT/UPDATE/DELETE operations.
        
        Yields:
            sa.Connection: An active connection inside a transaction.
            
        Raises:
            SQLAlchemyError: Propagates DB errors after rolling back.
            
        Logic:
            1. with self.engine.begin() as conn:
            2.     yield conn
            3. Context manager automatically commits on exit or rolls back on error.
        """
        ...

    @contextmanager
    def reader(self) -> Generator[sa.Connection, None, None]:
        """
        Yields a connection strictly for read operations.
        Use this for SELECT queries.
        
        Yields:
            sa.Connection: A connection from the pool.
            
        Logic:
            1. with self.engine.connect() as conn:
            2.     yield conn
            3. No explicit transaction is started (autocommit mode usually applies for reads).
        """
        ...

    def dispose(self) -> None:
        """
        Closes all connections in the pool.
        
        Logic:
            1. Calls self.engine.dispose().
            2. Ensures no file handles are left open (critical for Shadow Mode teardown).
        """
        ...

```

### 3.5 影子文件系统 (`src/infrastructure/fs_shadow.py`)

负责“搬运”数据库文件，并处理冲突熔断。

```python
from pathlib import Path
from dataclasses import dataclass
from ..core.exceptions import ShadowConflictError

@dataclass
class FileFingerprint:
    size: int
    mtime: float
    header_hash: str # Partial MD5 of first 4KB

class ShadowController:
    """
    Handles the lifecycle of the Shadow DB file in %TEMP%.
    """
    
    def __init__(self, workspace_uid: str):
        """
        Initialize the controller.
        
        Args:
            workspace_uid: The unique ID from AppConfig, used to namespace the temp file.
            
        Logic:
            Calculates self.temp_path = Path(tempfile.gettempdir()) / "ImageETL" / f"{uid}.db"
        """
        ...

    def stage(self, source_db: Path) -> Path:
        """
        Copies source_db to temp_dir with conflict check.
        
        Args:
            source_db: The authoritative DB path in the Workspace.
            
        Returns:
            Path: The path to the database to be used (either temp or source).
            
        Raises:
            ShadowConflictError: If the temp file exists but differs from source.
            
        Logic:
            1. If source absent -> Initialize empty at temp path -> Return temp path.
            2. If temp exists:
               - Calculate fingerprints for both source and temp.
               - If mismatch -> Raise ShadowConflictError (CRASH).
               - If match -> Return temp path (Reuse).
            3. If temp absent -> shutil.copy2(source, temp) -> Return temp path.
        """
        ...

    def commit(self, source_db: Path) -> None:
        """
        Atomically writes back temp DB to source.
        
        Args:
            source_db: The target path in the Workspace.
            
        Logic:
            1. Execute VACUUM on temp DB to compact size.
            2. Copy temp -> source_db.new (Sidecar file).
            3. os.replace(source_db.new, source_db) (Atomic swap).
        """
        ...

```

## 4. 集成逻辑 (Integration Logic)

描述如何将上述组件注入到全局上下文中。

### `src/core/context.py` (增量说明)

在此阶段，`WorkspaceContext`​ 的 `bootstrap` 方法需要被扩充以支持 DB 的生命周期：

1. ​**Bootstrap 顺序**：

   - Phase 1: 硬件检查 -\> 配置加载 -\> 锁获取。
   - ​**Phase 2 (新增)** :

     - 实例化 `ShadowController`​ (若 `shadow_mode=True`)。
     - 执行 `ShadowController.stage()` 获取目标 DB 路径（Temp 或 原地）。
     - 实例化 `DatabaseManager` 并挂载至 Context。
2. ​**Teardown 顺序 (finally块)** :

   - ​`DatabaseManager.dispose()` (释放文件句柄)。
   - ​`ShadowController.commit()` (原子回写，若启用)。
   - ​`LockManager.release()` (Phase 1)。

## 5. 架构决策记录 (ADR - Phase 2)

|**ID**|**决策项**|**结果**|**核心理由 (The "Why")**|
| --| --| --| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|**ADR-2.1**|**分表策略**|**Split Assets/Vectors**|SQLite 的 B-Tree 页面大小通常为 4KB。若将 2KB+ 的向量数据存入主表，会导致单次 I/O 能够加载的 Metadata 记录数骤降（Cache Miss 升高）。分表存储确保了核心流程（扫描、Hash比对）能最大化利用 Page Cache。|
|**ADR-2.2**|**影子熔断**|**Crash on Conflict**|自动合并 SQLite 文件是极其危险的（可能导致索引损坏）。在“双主权”冲突时，必须由人来决定保留哪一份数据（通过手动删除 Temp 文件或覆盖 Source 文件），程序绝不猜测用户意图。|
|**ADR-2.3**|**显式 WAL**|**Force via Pragma**|SQLite 默认 Journal Mode 为 DELETE，并发性极差。显式开启 WAL (Write-Ahead Logging) 允许读写并发，显著提升 TUI 在写入时的刷新流畅度。`Synchronous=NORMAL`​在保证几乎不坏库的前提下，相比`FULL`提升了 3-5 倍写入性能。|
|**ADR-2.4**|**路径规范**|**Relative POSIX Only**| DB 层仅存储**相对于工作区根目录**的 POSIX 路径（如`Library/img.jpg`​），严禁存储绝对路径或包含盘符的路径。这确保了整个工作区文件夹可以被移动到任何系统的任何位置（如从`D:\Photos`​到`/mnt/nas/photos`），而无需修改数据库记录，实现彻底的“数据便携性”。|
