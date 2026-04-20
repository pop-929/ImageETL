# 需求规格说明书

# ImageETL 软件需求规格说明书 (SRS)

**Version**: 2.3

**Status**: Active Requirements Baseline

**Date**: 2026-02-13

---

## 1. 引言 (Introduction)

### 1.1 目的 (Purpose)

本文档旨在全面定义 **ImageETL** 系统的功能架构、性能指标及核心工程约束。ImageETL 是一款面向 **Python 3.12+**  现代生态深度定制的​**本地图库智能治理系统 (Local Gallery Governance System)** 。

本项目遵循现代软件工程标准（SOLID 原则），利用 Python 新版本的类型提示（Type Hinting）、异步 I/O 及跨平台路径处理（pathlib）优势，旨在为上万数量级的本地图片资产提供“工业级”的清洗与组织能力。

### 1.2 核心价值 (Core Value)

系统的核心哲学在于  **“逻辑治理优先于物理搬运”**  与 ​ **“工作区即状态 (Workspace is State)”** 。

- ​**便携运行 (Portable Execution)** :

  - ​**无状态运行时**: 系统摒弃“安装”概念。所有环境配置（如硬件加速、缓存策略）均通过 CLI 参数在启动时注入，不绑定于具体机器。
  - ​**确定性锚点**​: 工作区根目录由 CLI 参数决定。所有内部引用（数据库、配置文件）强制采用​**相对路径**，确保数据与物理挂载点（盘符）完全解耦。
- **单场景专精 (Single Scenario Focus)** :  
  每个工作区在初始化时即通过配置“固化”为特定场景（二次元/Coser/机构）。系统针对性加载专用模型（CLIP 用于语义，ArcFace 用于生物特征），消除通用分类器的“幻觉”并聚焦算力。
- ​**人机协同 (Human-in-the-Loop)** :

  - ​**纠错优先**: 优先采信用户的手动文件操作作为最高优先级的指令。
  - ​**不可逆操作熔断**: AI 绝不做不可逆的删除决定。对于“疑似重复”或“低质量”的版本，系统仅执行“隔离”。

### 1.3 适用范围与用户画像 (Scope & Persona)

- **输入对象**: 静态图像文件 (JPG, PNG, WEBP, HEIC)。不支持格式采取“静默忽略”策略。
- **平台限制**: 本系统为 **Windows** 与 **Linux** 环境构建，利用 NTFS 与 ext4 文件系统的特性确保存储底层编码的一致性，暂不考虑Mac OS。
- ​**用户画像 (User Persona)** :

  - **PU-01: 效能型整理者 (The Efficiency Archivist)**

    - **特征**: 拥有海量本地图片资产 (数万张) 的 Power User。
    - ​**技能**: 熟悉 CLI 操作，能编辑 YAML 配置文件，理解基本的文件系统概念。
    - **偏好**: 优先追求处理吞吐量 (Throughput) 与效率。理解并接受“最终一致性”模型，即能容忍极低概率的非正常退出导致的状态滞后，并具备使用 `--repair` 指令解决意外状况的能力。

### 1.4 核心实体与术语 (Core Entities & Terminology)

|**术语 (Term)**|**定义 (Definition)**|**约束 (Constraints)**|
| --| ----------------------------------------------| ----------------------------------------------------------------------|
|**Workspace (工作区)**|一个包含配置文件、数据库及媒体资源的根目录。|必须包含`.image_etl`隐藏目录。在任一时刻，一个进程只能独占锁定一个 Workspace。|
|**Anchor (锚点)**|工作区在当前操作系统中的物理绝对路径。|仅在运行时存在于内存中，**严禁**存入数据库。|
|**Shadow DB (影子库)**|位于本地高速存储上的 SQLite 数据库副本。|仅在 CLI 指定`--shadow-mode`时启用。生命周期仅限于单次运行会话。|
|**Inbox (混乱区)**|外部数据的唯一入口。|系统对 Inbox 拥有完全处置权。文件一旦归档，必须从 Inbox 移除。|
|**Library (秩序区)**|经过清洗、去重、重命名后的最终存储位置。|对用户呈现为“只读”建议。系统维护其内部结构的绝对秩序。|
|**Trash (回收站)**|存放被判定为重复、低质量或损坏的文件。|必须按日期隔离，系统仅负责放入，不执行删除。|
|**Standard Path**|遵循 POSIX 标准 (`/` 分隔) 的相对路径字符串。|数据库存储的唯一格式。系统底层文件系统使用 NFC 编码 (NTFS/ext4)。|

---

## 2. 运行环境与架构 (Environment & Architecture)

### 2.1 运行时策略 (Runtime Strategy - CLI Driven)

系统采用  **“配置即命令”**  原则，不在配置文件中硬编码硬件环境，而是通过启动参数动态控制。

- ​**启动命令结构**​:`python main.py [ACTION] [TARGET_PATH] [OPTIONS]`
- ​**核心动作 (Actions)** :

  - ​`init`​:  **(初始化模式)**  用于在空目录创建新工作区。
  - ​`run`​:  **(执行模式)**  用于对已有工作区执行整理任务。
  - ​`maintain`​:  **(维护模式)**  用于修复数据或更新模型。
  - `info`: **(诊断模式)** 用于输出工作区解析结果、运行时配置与环境状态；它不参与整理主流程，但属于一等诊断入口。

- ​**核心参数 (Options)** :

  - ​`--device [cpu|cuda|openvino]`​:  **(运行态命令参数, 默认: `cpu`)**  显式指定推理后端。

    - ​**Fail-Fast 机制**​: 系统启动时不进行模糊探测。若用户指定 `cuda`​ 但环境缺失驱动，直接抛出异常并退出，​**严禁自动降级**。默认值仅用于降低启动门槛，不改变“用户一旦显式选择后端就必须严格校验”的约束。
  - ​`--shadow-mode`​:  **(可选 Flag)**  启用影子数据库模式。

    - 仅当指定此 Flag 时，程序在本地临时目录操作 SQLite 副本。默认为直连模式。
  - ​`--ai-concurrency [INT]`​ :  **(可选, 默认: 1)**

    - **定义**: 限制并发执行 AI 推理的线程数量。
    - **作用**: 将高开销的 GPU/CPU 推理与高并发的文件 I/O 解耦，防止显存溢出 (OOM)。

### 2.2 存储与工作区结构 (Workspace Structure)

强制实施  **“自包含工作区”**  结构。

- **目录结构**:

  ```
  [Workspace_Root]/
  ├── .image_etl/              # 元数据核心 (隐藏属性)
  │   ├── metadata.db          # SQLite 索引 (单一事实来源)
  │   ├── config.yaml          # 场景定义 (无硬件配置)
  │   └── .lock                # 运行时排他锁
  ├── Inbox/                   # 待处理入口 (混乱区)
  ├── Library/                 # 结构化归档区 (秩序区)
  ├── Review/                  # 人工干预区 (AI 弃权区)
  └── _Trash/                  # 回收站
      ├── Corrupted/           # 物理损坏文件
      └── Review_Duplicates/   # AI 建议删除区
  ```

- **约束**: 用户自行保证`Inbox`​, `Library`​, `Review` 位于同一物理分区。
- **影子数据库逻辑 (Shadow Mode)** :

  - ​**启用**​: CLI 传入 `--shadow-mode`。
  - ​**Bootstrap**​: 启动时将 `[Workspace]/.image_etl/metadata.db` 复制到本地临时目录。
  - ​**Runtime**: 所有 SQL 查询与写入均在本地副本执行。
  - ​**Sync**​: 程序正常退出时，将本地副本回写至工作区。若异常退出，依赖下次启动时的 `maintain --repair` 修复。

### 2.3 并发控制 (Concurrency Control)

- ​**机制**​: ​**绝对悲观锁 (Absolute Pessimistic Lock)** 。
- ​**逻辑**​: 程序启动时检查 `PROJECT_ROOT/.image_etl/.lock` 文件。
- **策略**: 只要锁文件存在，**一律拒绝启动**。提示用户手动确认并删除锁文件，以防止多机并发写入导致的数据损坏。

### 2.4 物理兼容性 (Physical Compatibility)

- ​**文件系统编码假设**:

  - 本系统设定底层文件系统使用 **NFC (Normalization Form C)**  编码（如 Windows NTFS 或 Linux ext4）。所有文件操作均基于此假设进行，以确保跨环境的文件名哈希一致性。
- ​**数据库规范**:

  - ​**Storage**​: 数据库 (`assets`​ 表 `file_path`​ 字段) 强制转换并存储为 **POSIX 风格** (使用 `/` 分隔) 的相对路径。这确保了在 Windows 与 WSL/Linux 之间迁移时的数据库可用性。
  - ​**System Separator**​: 程序在读取数据库路径时，根据当前 OS (`os.sep`​) 自动转换为本地路径分隔符（Windows 转 `\`​，Linux 转 `/`）。

---

## 3. 功能需求 (Functional Requirements)

### 3.1 核心流程：初始化 (Initialization)

- ​**FR-00 (参数校验)** :

  - 校验 Python 3.12+ 环境。
  - 验证 CLI 传入的 `--device`​ 是否可用（如 `cuda`​ 是否能加载 `onnxruntime-gpu`）。验证失败直接熔断。
- ​**FR-01 (模式与锚点校验 - Mode & Anchor Validation)** :

  - ​**解析绝对路径**​: 将 CLI 传入的 `TARGET_PATH` 解析为绝对路径。
  - ​**分支逻辑**:

    - ​**Case A:**  **​`init`​**​ **模式**:

      - ​**校验**​: 检查路径下是否存在 `.image_etl` 目录。
      - ​**约束**​: 若目录**已存在** -\> **报错并退出** (Error: Workspace already exists)。
      - ​**成功**:

        1. 创建 `.image_etl` 隐藏目录及子目录结构。
        2. 写入包含默认参数的 `config.yaml`。
        3. 初始化空的 `metadata.db`。
        4. 打印提示信息："Workspace initialized. Please edit config.yaml before running."
        5. ​**立即终止进程 (Exit Process)** ​。  **(系统不执行后续的摄入与整理流程)**
    - ​**Case B:**  **​`run`​**​ **模式**:

      - ​**校验**​: 检查 `.image_etl/config.yaml` 是否存在且可读。
      - ​**约束**​: 若文件**缺失** -\> **报错并退出** (Error: Not a valid workspace, use 'init' first)。严禁自动进入向导。
      - ​**成功**: 仅当校验通过时，加载配置并实例化 Pipeline。

- ​**FR-02 (场景加载)** :

  - 读取 `config.yaml`​ 中的 `scenario`​ (Anime/Coser/Agency) 及 `ai_models` 版本定义。

### 3.2 核心流程：摄入与卫生 (Ingest & Hygiene)

- **FR-03 (扫描范围)** :

  - 仅递归扫描 `Inbox` 目录。
  - **严格忽略** `Review` 目录，防止 AI 反复处理人工干预区。

- **FR-04 (便携去重)** :

  - 计算 `Inbox` 文件 xxHash64。
  - 查询 DB：若 Hash 命中且 Library 中文件物理存在 -\> **立即删除 Inbox 副本** (视为冗余)。
- **FR-05 (损坏熔断)** :

  - 使用 Pillow 执行 `Image.verify()`​。若抛出异常，立即将文件移入 `_Trash/Corrupted/[Date]/`。

### 3.3 核心流程：单一场景流水线 (Single Scenario Pipeline)

#### 模式 A: 二次元散图 (Anime Scatter Mode)

- ​**适用场景**: Pixiv/Twitter 下载的来源混乱的二次元插画、壁纸。
- ​**逻辑**​: 采用 ​**三级降级策略 (Three-Tier Fallback Strategy)** ：

  1. ​**Tier 1 (角色)** ​: 优先识别 WD14 Tagger 的角色标签。如命中 `hatsune_miku`​，归档至 `Library/Characters/Hatsune_Miku/`。
  2. ​**Tier 2 (作品)** ​: 若无明确角色，识别作品标签。如命中 `genshin_impact`​，归档至 `Library/Series/Genshin_Impact/`。
  3. ​**Tier 3 (主题)** ​: 若均为原创，使用 CLIP 识别画面主题。如命中 `scenery`​，归档至 `Library/Themes/Scenery/`。
- ​**命名策略**​: 冲突时使用 **语义后缀** `[原名]_[主题]_[Hash前6位].[ext]`。

#### 模式 B: 福利姬/Coser (Coser Set Mode)

- **适用场景**: 包含明确人物身份的、非官方发行的图包（如 Gumroad/Patreon 下载包）。
- ​**身份锚定**​: 通过 ArcFace 聚类或解析文件夹名，归档至 `Library/[Coser名]/`。
- ​**版本融合 (Soft Logic - 安全优先)** :

  - ​**算法标准**​: 采用 **MinHash (num_perm=128)**  算法生成集合签名。
  - ​**判定流程**:

    1. ​**相似度计算**​: 若新旧图包的 Jaccard 相似度  **≥ 0.85** (即配置中的 `min_jaccard_threshold`)，判定为“同源版本”。
    2. **质量仲裁 (Quality Gate)** : 采用  **“底线否决 ->**  **优势判定”**  的双层逻辑：

       - ​**Layer 1 一票否决 (Veto)** ​: 若新包平均分辨率低于旧包的 **90%**  (由 `min_resolution_ratio`​ 控制)，​**直接判负**，无视数量优势。
       - ​**Layer 2 优势判定 (Win)** ​: 通过 Layer 1 后，满足以下 **任一** 条件即胜出：

         - ​**完整性优势**​: 图片数量 (Count) 比旧包多 ​ **≥ 5 张**。
         - ​**画质优势**​: 图片平均分辨率 (Mean Resolution) 是旧包的 **1.2倍** 以上。
         - ​**格式优势**: 旧包为 WebP/Avif，新包为 PNG/Lossless JPG。
    3. ​**执行动作**:

       - ​**若新包胜出**​: 旧包移入 `_Trash/Review_Duplicates/...`，新包归档至 Library。
       - ​**若平局或新包落败**​: 新包直接移入 `_Trash/Review_Duplicates/[Coser名]/[Date]_Lower_Quality/` (防止劣质洗版)。

#### 模式 C: 机构套图 (Agency Set Mode)

- **适用场景**: 具有厂牌编号的官方商业套图（如 Graphis, Imouto）。
- **主归档**: 按厂牌归档至 `Library/[机构名]/`。
- **模特索引**: 识别图包内模特身份（例如 "Alice"）。
- **虚拟聚合**: 在 `Library/Model/[Name]/`​ 目录下创建指向机构目录中该套图的**硬链接**。

  - **优势**: 实现了“物理一份存储，逻辑多维检索”。
  - **效果**: 用户在查看 "Alice" 的个人目录时，能看到她在不同机构的所有作品，但物理磁盘空间只占用一份。
  - ​`Library/Model`​ 目录是**纯衍生的易失性视图 (Volatile View)** 。

### 3.4 核心流程：动作执行 (Action)

- **FR-06 (Inbox 清零)** :

  - 所有成功归档的文件必须从 `Inbox`​ 移动 (`os.rename`) 至目标目录。
- **FR-07 (批次高吞吐归档 - High-Throughput Batch Archiving)** :

  - ​**策略**​: 采用 **BASE (最终一致性)**  模型，优于 ACID 强一致性，以换取高性能 I/O。
  - ​**机制**​: ​**写后 (Write-Behind) 缓冲策略**。
  - ​**流程**:

    1. ​**物理移动**​: 文件系统操作 (`os.rename`​) ​**立即执行**，不阻塞。
    2. ​**逻辑缓冲**​: 数据库变更记录压入内存队列 `pending_transactions`。
    3. ​**延迟提交**​: 仅当满足以下任一条件时，触发 SQLite `COMMIT`：

       - 队列累积达到 `BATCH_SIZE` (如 50)。
       - 当前目录的 `Inbox` 处理完毕。
       - 程序正常收到退出信号。
  - ​**异常预期**: 若程序异常退出（断电/Crash），允许 DB 状态滞后于文件系统（即文件已在 Library 但 DB 仍记录在 Inbox）。此状态不视为 Bug，而是待修复状态。
- **FR-08 (TUI 性能约束)** :

  - 限制TUI 刷新率，使用滚动缓冲区展示最近日志，严禁随每个文件事件同步刷新 UI。

### 3.5 核心流程：维护与修复 (Maintenance)

系统保持被动，仅在用户显式下达 CLI 指令时执行。

- **FR-09 (漂移修复 - Drift Repair)** :

  - **指令**: `maintain --repair`
  - ​**逻辑**​: 扫描 `Library` 构建物理索引，并与 DB 对比。

    - **路径漂移**: 若 DB 指向的文件消失，但在 Library 其他位置发现同 Hash 文件 -\> **自动修正 DB 路径**。
    - **物理丢失**: 若文件彻底消失 -\> 标记 DB 记录为 `DELETED`。
    - 对于 `Agency`​ 场景，`Library/Model`目录不建立索引。
- **FR-10 (模型升级 - Model Reindexing)** :

  - **指令**: `maintain --reindex`
  - ​**逻辑**:

    - 检查 DB 中 `asset_vectors` 表的 `model_name` 与 `update_timestamp`，并与当前工作区配置要求的模型集合进行比对。
    - 筛选出缺失目标向量、模型标识不匹配或版本时间戳已过期的记录。
    - 对这些过期记录重新运行推理管线，更新对应向量行，而不是污染 `assets` 主表热路径。
- **FR-11 (孤儿索引清洗 - Orphan Pruning)**  :

  - ​**适用场景**​: 仅限 `scenario: agency`。
  - **指令**: `maintain --hardlink`
  - ​**判定逻辑**​: 扫描 `Library/Model`​ 目录，识别 **硬链接引用计数 (Hard Link Count)**   **==**  **1** 的文件。

    - *注：计数为 1 意味着该文件在* *​`Library/Agency`​*​ *中的主副本已被外部工具物理删除。*
  - ​**执行动作**:

    - 将上述“孤儿文件”原子移动至 `_Trash/Orphans/`。
    - 并在日志中标记清理结果。

---

## 4. 数据字典与配置 (Data & Config)

### 4.1 配置文件：`.image_etl/config.yaml`

```yaml
workspace:
  version: "1.0"
  name: "My_Anime_Lib"      # 用户可读标识
  uid: "a1b2c3d4"           # 8位随机字符，初始化时生成，终身不变
  scenario: "agency"  		# 枚举: anime, coser, agency。一旦设定，不可更改。
  created_at: "2026-01-01T12:00:00"
  ai_models:
    clip: "ViT-B-32/openai"
    arcface: "buffalo_l"

  logic_gates:		# 逻辑门限与算法参数
    deduplication:
      algorithm: "minhash"
      num_perm: 128                 # 哈希签名长度，权衡精度与计算速度
      min_jaccard_threshold: 0.85   # 判定为“重复/变体”的相似度下限 (0.0-1.0)
    quality_control:
      min_resolution_ratio: 0.9     # 画质底线：新图均分低于旧图 90% 时，直接拒绝 (防止低清爬虫包洗版)
      upscale_ratio: 1.2            # 新图分辨率需达到旧图的 1.2 倍才视为画质提升
      count_tolerance: 5            # 图片数量差异容忍阈值
```

### 4.2 数据库表结构：`assets` + `asset_vectors`

主表与向量表分离，以保证 metadata 热路径与 AI 向量冷路径解耦。

#### `assets`

|**字段名**|**类型**|**描述**|**备注**|
| ------| ---------| -------------------| -------------------------------------------------|
|​`id`|INTEGER|主键|Auto Increment|
|​`file_hash`|TEXT|xxHash64 (Unique)|Unique Index (核心去重)|
|​`file_path`|TEXT|**相对路径** (Relative)|**POSIX Style**，读取时再映射为系统分隔符|
|​`status`|INTEGER|状态机标记|NORMAL(1) / TRASH(2) / DELETED(3)|
|​`meta_json`|JSON|扩展元数据|存储如 CoserID、SourceUrl、Rating、尺寸等额外信息|

#### `asset_vectors`

|**字段名**|**类型**|**描述**|**备注**|
| ------| ---------| -------------------| -------------------------------------------------|
| `asset_id` | INTEGER | 外键 | 关联 `assets.id`，`ON DELETE CASCADE` |
| `model_name` | TEXT | 模型标识 | 例如 `clip:ViT-B-32/openai`；用于区分不同向量来源 |
| `vector_blob` | BLOB | 特征向量 | 存储 Float16 压缩向量 |
| `update_timestamp` | TEXT | 更新时间戳 | 用于重建、重算与增量维护判断 |

> 说明：模型身份与向量更新时间位于 `asset_vectors`，而不是 `assets` 主表；这样 `maintain --reindex` 能按模型维度增量处理，而不污染去重与路径热路径。
