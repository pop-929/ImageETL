from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import sqlalchemy as sa

from ..core.config import ScenarioEnum
from ..core.context import WorkspaceContext
from ..domain.models import AssetStatus
from .db_schema import t_assets
from .deduplication import compute_xxhash64


@dataclass(frozen=True)
class RepairResult:
    """描述一次 Library repair 的最小统计结果。"""

    scanned_files: int = 0
    new_assets: int = 0
    restored_assets: int = 0
    updated_paths: int = 0
    marked_deleted: int = 0


class LibraryRepairer:
    """按磁盘真相扫描 `Library/` 并修复资产索引。"""

    context: WorkspaceContext
    workspace_root: Path
    library_root: Path

    def __init__(self, context: WorkspaceContext):
        """保存当前 repair 所需的最小运行时上下文。"""

        self.context = context
        self.workspace_root = context.runtime.workspace_root
        self.library_root = self.workspace_root / "Library"

    def run(self) -> RepairResult:
        """执行扫描与数据库对账。"""

        disk_index, scanned_files = self._scan_library()
        return self._reconcile(disk_index, scanned_files)

    def _scan_library(self) -> tuple[dict[str, list[str]], int]:
        """递归扫描 `Library/`，返回 hash 索引与真实扫描文件数。"""

        if not self.library_root.exists():
            return {}, 0

        exclude_model = self.context.app.workspace.scenario == ScenarioEnum.AGENCY
        disk_index: dict[str, list[str]] = {}
        scanned_files = 0

        for absolute_path in sorted(self.library_root.rglob("*")):
            if not absolute_path.is_file():
                continue

            relative_path = absolute_path.relative_to(self.workspace_root).as_posix()
            if exclude_model and relative_path.startswith("Library/Model/"):
                continue

            scanned_files += 1
            file_hash = compute_xxhash64(absolute_path)
            disk_index.setdefault(file_hash, []).append(relative_path)

        return {file_hash: sorted(paths) for file_hash, paths in disk_index.items()}, scanned_files

    def _reconcile(self, disk_index: dict[str, list[str]], scanned_files: int) -> RepairResult:
        """将数据库 `t_assets` 与当前磁盘扫描结果对齐。"""

        db_manager = self.context.db_manager
        if db_manager is None:
            raise RuntimeError("WorkspaceContext.db_manager 未初始化。")

        result = RepairResult(scanned_files=scanned_files)
        handled_hashes: set[str] = set()

        new_assets = 0
        restored_assets = 0
        updated_paths = 0
        marked_deleted = 0

        with db_manager.transaction() as connection:
            rows = connection.execute(sa.select(t_assets).order_by(t_assets.c.id)).fetchall()

            for row in rows:
                asset_id = int(getattr(row, "id"))
                file_hash = str(getattr(row, "file_hash"))
                current_path = str(getattr(row, "file_path"))
                current_status = int(getattr(row, "status"))

                handled_hashes.add(file_hash)

                disk_paths = disk_index.get(file_hash)
                if disk_paths is None:
                    if current_status != int(AssetStatus.DELETED):
                        _ = connection.execute(
                            sa.update(t_assets)
                            .where(t_assets.c.id == asset_id)
                            .values(status=int(AssetStatus.DELETED))
                        )
                        marked_deleted += 1
                    continue

                canonical_path = self._select_canonical_path(disk_paths, current_path)
                update_payload: dict[str, object] = {}

                if current_path != canonical_path:
                    update_payload["file_path"] = canonical_path
                    updated_paths += 1

                if current_status != int(AssetStatus.NORMAL):
                    update_payload["status"] = int(AssetStatus.NORMAL)
                    restored_assets += 1

                if update_payload:
                    _ = connection.execute(
                        sa.update(t_assets)
                        .where(t_assets.c.id == asset_id)
                        .values(**update_payload)
                    )

            for file_hash, disk_paths in sorted(disk_index.items()):
                if file_hash in handled_hashes:
                    continue

                canonical_path = disk_paths[0]
                _ = connection.execute(
                    sa.insert(t_assets).values(
                        file_hash=file_hash,
                        file_path=canonical_path,
                        status=int(AssetStatus.NORMAL),
                        meta_json={},
                    )
                )
                new_assets += 1

        return RepairResult(
            scanned_files=result.scanned_files,
            new_assets=new_assets,
            restored_assets=restored_assets,
            updated_paths=updated_paths,
            marked_deleted=marked_deleted,
        )

    def _select_canonical_path(self, disk_paths: list[str], current_path: str) -> str:
        """在重复 hash 的多个磁盘路径间选择确定性的规范路径。"""

        if current_path in disk_paths and self._path_matches_hash(current_path):
            return current_path

        return min(disk_paths)

    def _path_matches_hash(self, relative_path: str) -> bool:
        """确认给定相对路径当前确实存在且位于工作区 `Library/` 中。"""

        if not self._is_valid_library_relative_path(relative_path):
            return False

        absolute_path = self.workspace_root / PurePosixPath(relative_path)
        if not absolute_path.exists() or not absolute_path.is_file():
            return False

        return True

    def _is_valid_library_relative_path(self, relative_path: str) -> bool:
        """校验路径是否满足 `Library/...` 相对 POSIX 合同。"""

        if not relative_path:
            return False
        if relative_path != relative_path.strip():
            return False
        if "\\" in relative_path:
            return False
        if relative_path.startswith("/"):
            return False
        if not relative_path.startswith("Library/"):
            return False

        posix_path = PurePosixPath(relative_path)
        normalized = posix_path.as_posix()
        if normalized != relative_path:
            return False
        if posix_path.is_absolute():
            return False
        if ".." in posix_path.parts:
            return False

        return True
