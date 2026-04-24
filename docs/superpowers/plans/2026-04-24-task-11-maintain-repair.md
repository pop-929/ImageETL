# [Maintain Repair] Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the `maintain --repair` functionality to reconcile the database with the physical `Library/` directory, ensuring Disk is Truth.

**Architecture:** Create `library_repair.py` to handle scanning and reconciliation. It uses `compute_xxhash64` for file fingerprinting, identifies path discrepancies, creates missing records, and marks missing files as `DELETED`. The logic is idempotent and deterministic.

**Tech Stack:** Python 3.12+, SQLAlchemy Core, Pydantic v2.

---

### Task 1: Create `LibraryRepairer` Infrastructure

**Files:**
- Create: `src/infrastructure/library_repair.py`
- Test: `tests/test_library_repair.py`

- [ ] **Step 1: Define `RepairResult` and `LibraryRepairer` scaffold**

Create `src/infrastructure/library_repair.py`.

```python
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import sqlalchemy as sa
from ..core.context import WorkspaceContext
from ..domain.models import AssetStatus
from ..infrastructure.db_schema import t_assets
from ..infrastructure.deduplication import compute_xxhash64

@dataclass
class RepairResult:
    """维修结果统计。"""
    scanned_files: int = 0
    new_assets: int = 0
    restored_assets: int = 0
    updated_paths: int = 0
    marked_deleted: int = 0

class LibraryRepairer:
    """Library 目录维修器，执行 Disk to DB 同步。"""
    def __init__(self, context: WorkspaceContext):
        self.context = context
        self.workspace_root = context.runtime.workspace_root
        self.library_dir = self.workspace_root / "Library"

    def run(self) -> RepairResult:
        """运行维修流程并返回统计结果。"""
        disk_map = self._scan_library()
        return self._reconcile(disk_map)

    def _scan_library(self) -> dict[str, str]:
        """递归扫描 Library，返回 hash -> 相对路径映射。"""
        # TODO: Implement in next step
        return {}

    def _reconcile(self, disk_map: dict[str, str]) -> RepairResult:
        """执行数据库对齐。"""
        # TODO: Implement in next step
        return RepairResult()
```

- [ ] **Step 2: Implement recursive scanning of `Library`**

Implement `_scan_library`. Exclude `Library/Model` if scenario is `agency`. Use deterministic canonical path (lexical minimum) for duplicates.

```python
    def _scan_library(self) -> dict[str, str]:
        """递归扫描 Library，生成 hash -> 规范相对路径映射。"""
        mapping: dict[str, str] = {}
        # 排除 Library/Model (仅在 agency 场景下)
        exclude_model = self.context.app.workspace.scenario == "agency"
        
        # 收集所有文件路径并排序以保证确定性
        all_files = sorted(
            [p for p in self.library_dir.rglob("*") if p.is_file()]
        )

        for path in all_files:
            rel_to_root = path.relative_to(self.workspace_root).as_posix()
            
            if exclude_model and rel_to_root.startswith("Library/Model/"):
                continue

            file_hash = compute_xxhash64(path)
            
            # 确定性：hash 重复时，如果已有路径在 DB 中存在则保留，否则取字母序最小路径
            # 简化逻辑：初步实现取字母序最小，后续 _reconcile 可根据 DB 状态微调
            if file_hash not in mapping:
                mapping[file_hash] = rel_to_root
            else:
                # 如果当前遍历到的路径比已存路径更小，且我们需要一个确定性的 canonical path
                if rel_to_root < mapping[file_hash]:
                    mapping[file_hash] = rel_to_root
        
        return mapping
```

- [ ] **Step 3: Implement database reconciliation logic**

Implement `_reconcile`. Handle stale paths, deleted files, and new discoveries.

```python
    def _reconcile(self, disk_map: dict[str, str]) -> RepairResult:
        res = RepairResult(scanned_files=len(disk_map))
        db_manager = self.context.db_manager
        if db_manager is None:
            return res

        handled_hashes = set()
        
        with db_manager.writer() as conn:
            # 1. 遍历 DB 中所有资产记录
            rows = conn.execute(sa.select(t_assets)).fetchall()
            for row in rows:
                asset_id = row.id
                h = row.file_hash
                p = row.file_path
                s = row.status
                handled_hashes.add(h)

                if h in disk_map:
                    # 磁盘存在此文件
                    on_disk_path = disk_map[h]
                    # 确定性逻辑修正：如果 DB 里的路径依然存在且 hash 匹配，则优先保持 DB 路径
                    actual_path_on_disk = self.workspace_root / PurePosixPath(p)
                    if actual_path_on_disk.exists() and compute_xxhash64(actual_path_on_disk) == h:
                        on_disk_path = p
                    
                    updates = {}
                    if p != on_disk_path:
                        updates["file_path"] = on_disk_path
                        res.updated_paths += 1
                    if s != int(AssetStatus.NORMAL):
                        updates["status"] = int(AssetStatus.NORMAL)
                        res.restored_assets += 1
                    
                    if updates:
                        conn.execute(
                            sa.update(t_assets).where(t_assets.c.id == asset_id).values(**updates)
                        )
                else:
                    # 磁盘缺失 -> 标记为 DELETED
                    if s != int(AssetStatus.DELETED):
                        conn.execute(
                            sa.update(t_assets)
                            .where(t_assets.c.id == asset_id)
                            .values(status=int(AssetStatus.DELETED))
                        )
                        res.marked_deleted += 1

            # 2. 处理磁盘新增记录
            for h, p in disk_map.items():
                if h not in handled_hashes:
                    conn.execute(
                        sa.insert(t_assets).values(
                            file_hash=h,
                            file_path=p,
                            status=int(AssetStatus.NORMAL),
                            meta_json={}
                        )
                    )
                    res.new_assets += 1
        
        return res
```

- [ ] **Step 4: Create unit tests for repair logic**

Create `tests/test_library_repair.py`.

```python
import unittest
import tempfile
import os
from pathlib import Path
from src.core.config import RuntimeConfig, AppConfig, ScenarioEnum
from src.core.context import WorkspaceContext
from src.domain.models import AssetStatus
from src.infrastructure.library_repair import LibraryRepairer
from src.infrastructure.db_schema import init_schema

class TestLibraryRepair(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_root = Path(self.temp_dir.name)
        self._init_workspace()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _init_workspace(self):
        (self.workspace_root / ".image_etl").mkdir()
        (self.workspace_root / "Library").mkdir()
        (self.workspace_root / ".image_etl" / "config.yaml").write_text("workspace: {uid: test, name: test, scenario: anime, created_at: '2026-04-24T00:00:00Z'}")
        self.db_path = self.workspace_root / ".image_etl" / "metadata.db"
        self.db_path.touch()

    def test_repair_workflow(self):
        runtime_cfg = RuntimeConfig(workspace_root=self.workspace_root)
        with WorkspaceContext.bootstrap(runtime_cfg) as ctx:
            init_schema(ctx.db_manager.engine)
            
            # 1. 模拟磁盘文件
            img_path = self.workspace_root / "Library" / "test.jpg"
            img_path.write_bytes(b"fake image content 1")
            
            repairer = LibraryRepairer(ctx)
            res = repairer.run()
            self.assertEqual(res.new_assets, 1)
            
            # 2. 模拟移动文件
            new_path = self.workspace_root / "Library" / "moved.jpg"
            img_path.rename(new_path)
            
            res = repairer.run()
            self.assertEqual(res.updated_paths, 1)
            self.assertEqual(res.new_assets, 0)

            # 3. 模拟删除文件
            new_path.unlink()
            res = repairer.run()
            self.assertEqual(res.marked_deleted, 1)

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 5: Run tests**

Run: `python3 -m unittest tests/test_library_repair.py`
Expected: OK

- [ ] **Step 6: Commit**

```bash
git add src/infrastructure/library_repair.py tests/test_library_repair.py
git commit -m "feat: implement library repairer infrastructure"
```

---

### Task 2: Implement REPAIR Pipeline

**Files:**
- Modify: `src/pipelines/maintenance.py`

- [ ] **Step 1: Update `run_maintenance_action`**

Replace placeholder for `REPAIR` and keep others as placeholders.

```python
from ..infrastructure.library_repair import LibraryRepairer, RepairResult

def run_maintenance_action(action: MaintenanceAction, context: WorkspaceContext) -> RepairResult | None:
    """分发执行具体的维护动作。"""
    if action == MaintenanceAction.REPAIR:
        repairer = LibraryRepairer(context)
        return repairer.run()
    
    detail_map = {
        MaintenanceAction.REINDEX: "后续维护任务将补齐 reindex 维护逻辑。",
        MaintenanceAction.HARDLINK: "后续维护任务将补齐 hardlink 维护逻辑。",
    }
    raise MaintenanceActionPendingError(action.value, detail=detail_map[action])
```

- [ ] **Step 2: Commit**

```bash
git add src/pipelines/maintenance.py
git commit -m "feat: wire up repair action in maintenance pipeline"
```

---

### Task 3: Update CLI and Regression Tests

**Files:**
- Modify: `src/ui/cli.py`
- Modify: `tests/test_maintain_cli.py`

- [ ] **Step 1: Add summary output to `maintain` command**

Modify `src/ui/cli.py` to echo repair results.

```python
@app.command()
def maintain(...):
    # ...
    with WorkspaceContext.bootstrap(runtime_cfg) as context:
        try:
            result = run_maintenance_action(action, context)
            if action == MaintenanceAction.REPAIR and result:
                typer.echo("Repair Complete")
                typer.echo(f"Scanned: {result.scanned_files}")
                typer.echo(f"New: {result.new_assets}")
                typer.echo(f"Restored/Moved: {result.restored_assets + result.updated_paths}")
                typer.echo(f"Deleted: {result.marked_deleted}")
        except MaintenanceActionPendingError as exc:
            # ...
```

- [ ] **Step 2: Update `tests/test_maintain_cli.py`**

Modify the test case that expects `Task 11` failure to expect success.

- [ ] **Step 3: Run all maintenance tests**

Run: `python3 -m unittest tests/test_maintain_cli.py`
Expected: OK

- [ ] **Step 4: Commit**

```bash
git add src/ui/cli.py tests/test_maintain_cli.py
git commit -m "ui: support repair result display and update cli tests"
```
