# 01_Bootstrap_and_Config

- **Version**: 1.3
- **Status**: Reference
- ​**Ref**: ImageETL SRS v2.2, Global Arch v2.3.0
- ​**Author**: AI Architectural Strategist

## 0. 文档定位 (Document Role)

本文档保留 Phase 1 的设计意图、接口契约与 ADR，供后续实现和回溯设计时参考。

- 当前仓库的任务顺序、阶段状态与会话进度不在此处维护，统一以项目根目录的 `task_plan.md`、`progress.md`、`findings.md` 为准。
- 若本文与当前可执行代码冲突，以代码为准。
- 若本文仅与当前实施先后顺序冲突，以 `task_plan.md` 为准。
- 本文不替代任务清单；它负责保存“为什么这样设计”，而不是“现在做到哪一步”。
- 本文中的接口签名、示例代码与流程图用于表达 **design intent**；若与 `src/core/config.py`、`src/core/context.py`、`src/ui/cli.py` 的现状不一致，一律以代码为准。

## 1. 设计愿景 (Design Vision)

本模块 (Phase 1) 旨在构建系统的  **“免疫系统”**  与 ​ **“神经中枢”** 。

在加载任何重型 AI 模型或触碰用户文件之前，系统必须确立一个 **确定性 (Deterministic)**  且 **类型安全 (Type-Safe)**  的运行时环境。我们拒绝模棱两可的默认值，坚持 **Fail-Fast** 原则——如果环境不满足要求（如驱动缺失、锁冲突、配置非法），系统应在 0.1 秒内崩溃并打印清晰的诊断信息，而不是尝试静默运行。

### 核心原则

1. ​**配置分层 (Configuration Segregation)** :

   - ​**业务逻辑 (Static)** : 存入 YAML。随数据移动，定义“要处理什么”。
   - ​**运行时环境 (Dynamic)** : 存入 CLI 参数。随机器改变，定义“用什么算力处理”。
2. ​**强类型契约 (Strict Typing)** :

   - 从 CLI 参数解析到 YAML 读取，全程使用 `Pydantic v2` 进行校验。任何非法字段都会被立即拦截。
3. ​**可观测性 (Observability)** :

   - 利用 `Rich`​ 接管 `sys.excepthook`​ 和 `logging`，确保即使是致命错误也能以人类可读的格式呈现。
4. ​**竞态条件零容忍 (Zero Race Conditions)** :

   - 采用操作系统级的原子文件创建 (`open(..., "x")`) 替代“先检查后创建”的逻辑，彻底根除 TOCTOU (Time-of-Check-Time-of-Use) 隐患。

## 2. 架构视图 (Architecture View)

### 2.1 启动与配置流 (Startup & Config Flow)

```mermaid
graph TD
    User((User)) -->|CLI Args| Entry["cli.py: main()"]
    
    subgraph Bootstrap Phase
        Entry -->|Args| RuntimeCfg(RuntimeConfig, In-Memory)
        
        Entry -->|Load| YAML(config.yaml)
        YAML -->|Validate| AppCfg(AppConfig, Pydantic Model)
        
        RuntimeCfg --> HwCheck{Hardware Check}
        HwCheck -- Fail --> Exit[Exit with Traceback]
        HwCheck -- Pass --> Lock{Acquire Lock, Atomic Create 'x'}
        
        Lock -- FileExistsError --> ReadLock[Read JSON Metadata]
        ReadLock --> Error[Raise WorkspaceLockedError, With PID/Host/Time]
        Lock -- Success --> WriteMeta[Write PID/Host/Time]
        WriteMeta --> Context(WorkspaceContext\nGlobal Singleton)
    end
    
    Context -->|Inject| Pipeline[Core Pipeline]
```

### 2.2 目录结构投影 (Directory Structure Projection)

```Plaintext
src/
├── __main__.py             # Entrypoint stub
├── core/
│   ├── config.py           # [CORE] Pydantic Models (AppConfig + RuntimeConfig)
│   ├── context.py          # [CORE] WorkspaceContext Manager
│   ├── exceptions.py       # Domain Exceptions
│   └── logging.py          # Loguru + Rich Config
├── infrastructure/
│   └── system.py           # [INFRA] Hardware Detection & Atomic LockManager
└── ui/
    └── cli.py              # [UI] Typer Commands (init, run, info)
```

## 3. 核心接口契约 (Core Interface Contracts)

> ​**注意**: 本部分代码仅为设计参考签名，帮助表达边界与约束；它不是当前仓库的可执行合同。

### 3.1 配置模型 (`src/core/config.py`)

利用 Pydantic V2 建立严格的数据契约。

```Python
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal
from pydantic import BaseModel, Field, PositiveInt, PositiveFloat

class ScenarioEnum(StrEnum):
    """Supported business scenarios."""
    ANIME = "anime"
    COSER = "coser"
    AGENCY = "agency"

class LogicGates(BaseModel):
    """Business rules from config.yaml."""
    deduplication_algo: Literal["minhash"] = "minhash"
    num_perm: int = Field(128, ge=64, le=256)
    min_jaccard_threshold: float = Field(0.85, ge=0.5, le=1.0)
    # Quality control
    min_resolution_ratio: float = 0.9
    upscale_ratio: float = 1.2
    count_tolerance: int = 5

class AppConfig(BaseModel):
    """Static configuration loaded from YAML."""
    model_config = {"extra": "forbid"}  # Strict schema

    version: str
    name: str
    uid: str
    scenario: ScenarioEnum
    created_at: str
	ai_models: dict[str, str] = Field(
        default_factory=lambda: {
            "clip": "ViT-B-32/openai", 
            "arcface": "buffalo_l"
        }
    )
    logic_gates: LogicGates

class RuntimeConfig(BaseModel):
    """Dynamic configuration from CLI args (Transient)."""
    workspace_root: Path
    device: Literal["cpu", "cuda", "openvino"]
    shadow_mode: bool
    ai_concurrency: PositiveInt
    
    @property
    def metadata_db_path(self) -> Path:
        """Returns path to metadata.db (handles shadow mode logic internally)."""
        ...

    @property
    def lock_file_path(self) -> Path:
		"""Returns path to .image_etl/.lock"""
        ...
```

### 3.2 运行时上下文 (`src/core/context.py`)

上下文管理器负责持有全局状态，并管理资源的生命周期（如锁）。

```Python
from contextlib import contextmanager
from typing import Generator, Self
from .config import AppConfig, RuntimeConfig

class WorkspaceContext:
    """
    Global singleton holding the state of the current execution.
    Should be initialized via a context manager to ensure lock release.
    """
    
    def __init__(self, runtime_cfg: RuntimeConfig, app_cfg: AppConfig):
        self.runtime = runtime_cfg
        self.app = app_cfg
        self._lock_handle = None

    @classmethod
    @contextmanager
    def bootstrap(cls, runtime_cfg: RuntimeConfig) -> Generator[Self, None, None]:
        """
        The main entry point for the application context.
        1. Validates Hardware
        2. Loads AppConfig from YAML
        3. Acquires Atomic File Lock (Write JSON metadata)
        4. Initializes Logging
        5. Yields Context
        6. Releases Lock on exit
        """
        ...
    
    def get_db_connection_string(self) -> str:
        ...
```

### 3.3 系统基础设施 (`src/infrastructure/system.py`)

```Python
from pathlib import Path

class HardwareCheck:
    """Fail-fast hardware validation."""
    
    @staticmethod
    def validate_device(device_name: str) -> None:
        """
        Checks if the requested device is actually available via ONNX Runtime.
        Raises SystemExit if validation fails.
        """
        ...

class LockManager:
    #File-system level mutual exclusion with rich metadata.
    
    def __init__(self, lock_path: Path):
        self.lock_path = lock_path

    def acquire(self) -> None:
        """
        Atomically creates a lock file using 'x' mode.
        Writes JSON metadata: {pid, hostname, timestamp}.
        
        Implementation Logic:
        1. Attempt to open file in 'x' (exclusive creation) mode.
        2. If successful:
           - Gather metadata: current PID, Hostname, ISO8601 Timestamp.
           - Write metadata as JSON.
           - Force flush to disk (os.fsync).
        3. If FileExistsError:
           - Call _raise_lock_conflict() to handle the error.
        
        Raises:
            WorkspaceLockedError: If lock exists, with detailed info from the existing lock file.
        """
        ...

    def release(self) -> None:
        """Unlinks the lock file."""
        ...

    def _raise_lock_conflict(self) -> None:
        """
        Reads the existing lock file to generate a helpful error message.
        
        Implementation Logic:
        1. Open existing lock file in read mode.
        2. Parse JSON content.
           - Handle JSONDecodeError or empty file: Default to "Unknown/Corrupted".
        3. Raise WorkspaceLockedError containing the read PID, Host, and Time.
        4. Message must instruct user to manually delete the file if stale.
        """
        ...
```

### 3.4 CLI 入口 (`src/ui/cli.py`)

使用 `Typer` 定义命令结构。

```python
import typer
from pathlib import Path
from typing import Annotated
from ..core.config import ScenarioEnum

app = typer.Typer(
    help="ImageETL: Local Gallery Governance System",
    add_completion=False,
    no_args_is_help=True
)

@app.command()
def init(
    target: Annotated[Path, typer.Argument(help="Directory to initialize")],
    name: Annotated[str, typer.Option(help="Friendly name for the library")],
    scenario: Annotated[ScenarioEnum, typer.Option(help="Target scenario mode")],
) -> None:
    """
    Scaffolds a new workspace. 
    Fails if .image_etl already exists.
    """
    ...

@app.command()
def run(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[str, typer.Option(help="Inference backend")] = "cpu",
    ai_concurrency: int = 1,
    shadow_mode: bool = False,
) -> None:
    """
    Main execution loop.
    Bootstraps the context and hands off to the Pipeline (Phase 2+).
    """
    ...

@app.command()
def info(target: Annotated[Path, typer.Argument()]) -> None:
    """
    Diagnostics tool. Prints resolved config and environment status.
    """
    ...

def main():
    """Entrypoint wrapper to setup Rich tracebacks."""
    ...
```

## 4. 关键业务流程 (Key Logic Flows)

### 4.1 初始化流程 (`init` command)

1. ​**路径解析**​: 将 input `target`​ 解析为绝对路径 (`resolve()`).
2. ​**存在性检查**:

   - 如果 `.image_etl`​ 存在 -\> `raise FileExistsError` (红色报错).
3. ​**骨架生成**:

   - 创建目录: `.image_etl`​, `Inbox`​, `Library`​, `Review`​, `_Trash`.
   - 创建 `_Trash/Corrupted`​, `_Trash/Review_Duplicates`.
4. ​**配置生成**:

   - **生成元数据**: 计算 `uid`​ (取 `uuid4().hex[:8]`​) 与 `created_at` (当前 ISO8601 时间戳)。

   - **实例化模型**: 构建 `AppConfig`​ (传入 `name`​, `scenario`​, `uid`​, `created_at` 及默认模型配置)。
   - **持久化**: 序列化为 YAML 写入 `.image_etl/config.yaml`.
5. ​**反馈**: 打印绿色成功信息及后续操作建议。

### 4.2 启动引导流程 (`WorkspaceContext.bootstrap`)

1. ​**硬件预检 (**​**​`HardwareCheck`​**​ **)** :

   - 若 `device="cuda"`​: 尝试 `import onnxruntime`​ 并检查 `get_available_providers()`.
   - 若失败: 打印 "CUDA requested but not found" -\> `sys.exit(1)`.
2. ​**配置加载**:

   - 读取 `target/.image_etl/config.yaml`.
   - 解析为 `AppConfig` 对象 (Pydantic 校验).
   - 若失败: 打印 "Config Corrupted" 及详细 ValidationError.
3. **原子锁获取 (**​**​`LockManager`​**​ **)** :

   - ​**尝试**​: 使用 `open(path, "x")` 创建文件。
   - ​**成功分支**:

     - 获取 `os.getpid()`​, `socket.gethostname()`​, `datetime.now()`.
     - 将 Metadata 字典 `json.dump` 写入文件.
     - 执行 `f.flush()`​ 和 `os.fsync(f.fileno())` 确保落盘.
   - ​**失败分支 (FileExistsError)** :

     - 打开现有锁文件进行读取。
     - 尝试 `json.load`.

       - 若成功: 提取 PID/Hostname/Timestamp.
       - 若失败 (JSONDecodeError): 标记为 "Corrupted/Unknown".
     - 抛出 `WorkspaceLockedError`​，显示上述提取的信息，并明确告知用户需手动删除锁文件 (`If this is a stale lock, manually delete: ...`​). ​**严禁自动删除**。
4. ​**影子模式处理 (Phase 2 Stub)** :

   - (在此阶段仅记录 flag, 暂不执行 DB 复制).
5. ​**Yield Context**:

   - 将 `RuntimeConfig`​ 和 `AppConfig`​ 封装进 `Context` 返回给调用者.
6. ​**清理**:

   - ​`finally`​ 块中调用 `lock_manager.release()`​ 删除 `.lock` 文件.

## 5. 架构决策记录 (ADR - Phase 1)

|**ID**|**决策项**|**结果**|**理由**|
| --| --| --| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|**ADR-1.1**|**配置库**|**Pydantic V2**|V2 提供了基于 Rust 的高性能校验，且`Strict`​模式能防止 YAML 中的拼写错误（如`threshhold`​vs`threshold`）被静默忽略。|
|**ADR-1.2**|**锁机制**|**Atomic Create + JSON Meta**|使用 `open(mode='x')` 从 OS 层面根除 TOCTOU 竞态条件。写入 Hostname 和 Timestamp 是为了在网络驱动器 (NAS/SMB) 场景下，让用户能区分是“本机死锁”还是“其他机器正在运行”，增强排错能力。|
|**ADR-1.3**|**路径处理**|**Pathlib ONLY**|严禁在代码中传递`str`​类型的路径。所有路径在入口处必须立即转换为`pathlib.Path`，以利用 OOP 的路径操作并在 Windows/Linux 间保持一致性。|
|**ADR-1.4**|**环境隔离**|**CLI Injection**|硬件配置（CUDA/线程数）**绝对禁止**写入`config.yaml`。这确保了包含大量数据的移动硬盘可以在高性能台式机（CUDA）和低功耗笔记本（CPU）之间无缝插拔运行。|
