from __future__ import annotations

from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import cast, override

from src.core.config import AppConfig, RuntimeConfig, ScenarioEnum, WorkspaceConfig
from src.core.context import WorkspaceContext
from src.domain.models import AssetStatus
from src.infrastructure.db import DatabaseManager
from src.infrastructure.deduplication import compute_xxhash64


class LibraryRepairTest(unittest.TestCase):
    """验证 Task 11 的 Library 扫描与索引修复行为。"""

    _temp_dir: tempfile.TemporaryDirectory[str] | None = None
    workspace_root: Path = Path(".")
    db_path: Path = Path(".")

    @override
    def setUp(self) -> None:
        """为每个测试构造独立工作区。"""

        self._temp_dir = tempfile.TemporaryDirectory()
        self.workspace_root = Path(self._temp_dir.name)
        self.db_path = self.workspace_root / ".image_etl" / "metadata.db"
        self._build_workspace()

    @override
    def tearDown(self) -> None:
        """释放临时工作区。"""

        if self._temp_dir is not None:
            self._temp_dir.cleanup()
            self._temp_dir = None

    def test_run_inserts_row_for_new_disk_file(self) -> None:
        """磁盘新增 Library 文件时应补写 NORMAL 资产记录。"""

        created_file = self._write_library_file("Library/Albums/fresh.bin", b"fresh-binary")

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 1)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    compute_xxhash64(created_file),
                    "Library/Albums/fresh.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                )
            ],
        )

    def test_run_repairs_stale_db_path_when_same_hash_exists_elsewhere(self) -> None:
        """同 hash 文件移动后应修复陈旧路径并保留原有 meta_json。"""

        moved_file = self._write_library_file("Library/Repaired/moved.bin", b"moved-content")
        file_hash = compute_xxhash64(moved_file)
        self._insert_asset_row(
            file_hash=file_hash,
            file_path="Library/Stale/original.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"source":"legacy"}',
        )

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 0)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 1)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    file_hash,
                    "Library/Repaired/moved.bin",
                    int(AssetStatus.NORMAL),
                    '{"source":"legacy"}',
                )
            ],
        )

    def test_run_marks_missing_disk_file_as_deleted(self) -> None:
        """数据库存在但磁盘缺失的 Library 资产应标记为 DELETED。"""

        self._insert_asset_row(
            file_hash="0123456789abcdef",
            file_path="Library/Missing/ghost.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"keep":true}',
        )

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 0)
        self.assertEqual(result.new_assets, 0)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 1)
        self.assertEqual(
            rows,
            [
                (
                    "0123456789abcdef",
                    "Library/Missing/ghost.bin",
                    int(AssetStatus.DELETED),
                    '{"keep":true}',
                )
            ],
        )

    def test_run_restores_deleted_row_to_normal_when_file_exists(self) -> None:
        """已标记删除的资产在磁盘重新出现后应恢复为 NORMAL。"""

        restored_file = self._write_library_file("Library/Recovered/asset.bin", b"restore-me")
        self._insert_asset_row(
            file_hash=compute_xxhash64(restored_file),
            file_path="Library/Recovered/asset.bin",
            status=AssetStatus.DELETED,
            meta_json='{"tag":"restored"}',
        )

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 0)
        self.assertEqual(result.restored_assets, 1)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    compute_xxhash64(restored_file),
                    "Library/Recovered/asset.bin",
                    int(AssetStatus.NORMAL),
                    '{"tag":"restored"}',
                )
            ],
        )

    def test_run_is_idempotent_on_second_pass(self) -> None:
        """同一状态重复执行 repair 时第二次不应再产生写入变更。"""

        stable_file = self._write_library_file("Library/Stable/item.bin", b"stable-content")

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            repairer = LibraryRepairer(context)
            first_result = repairer.run()
            second_result = repairer.run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(first_result.new_assets, 1)
        self.assertEqual(second_result.scanned_files, 1)
        self.assertEqual(second_result.new_assets, 0)
        self.assertEqual(second_result.restored_assets, 0)
        self.assertEqual(second_result.updated_paths, 0)
        self.assertEqual(second_result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    compute_xxhash64(stable_file),
                    "Library/Stable/item.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                )
            ],
        )

    def test_run_excludes_library_model_for_agency_workspace(self) -> None:
        """agency 场景下应跳过 `Library/Model`，仅索引其他 Library 文件。"""

        ignored_file = self._write_library_file("Library/Model/skip.bin", b"ignored-model")
        kept_file = self._write_library_file("Library/Agency/keep.bin", b"kept-asset")

        context = self._create_context(scenario=ScenarioEnum.AGENCY)
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 1)
        self.assertEqual(
            rows,
            [
                (
                    compute_xxhash64(kept_file),
                    "Library/Agency/keep.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                )
            ],
        )
        self.assertTrue(ignored_file.exists())

    def test_run_in_agency_marks_orphaned_library_model_row_deleted(self) -> None:
        """agency 场景下无真实非 Model 资产承接的 `Library/Model` 行应标记为 DELETED。"""

        model_file = self._write_library_file("Library/Model/preserved.bin", b"volatile-view")
        kept_file = self._write_library_file("Library/Agency/live.bin", b"live-agency")
        self._insert_asset_row(
            file_hash=compute_xxhash64(model_file),
            file_path="Library/Model/preserved.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"view":"model"}',
        )

        context = self._create_context(scenario=ScenarioEnum.AGENCY)
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 1)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 1)
        self.assertEqual(
            rows,
            [
                (
                    compute_xxhash64(model_file),
                    "Library/Model/preserved.bin",
                    int(AssetStatus.DELETED),
                    '{"view":"model"}',
                ),
                (
                    compute_xxhash64(kept_file),
                    "Library/Agency/live.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                ),
            ],
        )

    def test_run_in_agency_rehomes_skipped_model_row_when_real_asset_has_same_hash(self) -> None:
        """同 hash 的真实非 Model 资产应接管被跳过的 Model 索引行。"""

        model_file = self._write_library_file("Library/Model/volatile.bin", b"same-hash-content")
        real_file = self._write_library_file("Library/Agency/real.bin", b"same-hash-content")
        shared_hash = compute_xxhash64(model_file)
        self.assertEqual(compute_xxhash64(real_file), shared_hash)
        self._insert_asset_row(
            file_hash=shared_hash,
            file_path="Library/Model/volatile.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"scope":"model"}',
        )

        context = self._create_context(scenario=ScenarioEnum.AGENCY)
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 1)
        self.assertEqual(result.new_assets, 0)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 1)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    shared_hash,
                    "Library/Agency/real.bin",
                    int(AssetStatus.NORMAL),
                    '{"scope":"model"}',
                ),
            ],
        )

    def test_run_counts_scanned_files_by_physical_file_count_not_unique_hash_count(self) -> None:
        """`scanned_files` 应按真实被扫描文件数统计，而不是按唯一 hash 计数。"""

        first_file = self._write_library_file("Library/First/dup.bin", b"same-bytes")
        second_file = self._write_library_file("Library/Second/dup.bin", b"same-bytes")

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        duplicate_hash = compute_xxhash64(first_file)
        self.assertEqual(compute_xxhash64(second_file), duplicate_hash)
        self.assertEqual(result.scanned_files, 2)
        self.assertEqual(result.new_assets, 1)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    duplicate_hash,
                    "Library/First/dup.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                )
            ],
        )

    def test_run_prefers_existing_db_path_when_same_hash_appears_multiple_times_on_disk(self) -> None:
        """同 hash 多路径并存时应优先保留仍然存在的当前数据库路径。"""

        preferred_file = self._write_library_file("Library/Zeta/preferred.bin", b"same-content")
        _ = self._write_library_file("Library/Alpha/candidate.bin", b"same-content")
        file_hash = compute_xxhash64(preferred_file)
        self._insert_asset_row(
            file_hash=file_hash,
            file_path="Library/Zeta/preferred.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"pinned":true}',
        )

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertEqual(result.scanned_files, 2)
        self.assertEqual(result.new_assets, 0)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 0)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    file_hash,
                    "Library/Zeta/preferred.bin",
                    int(AssetStatus.NORMAL),
                    '{"pinned":true}',
                )
            ],
        )

    def test_run_does_not_keep_existing_db_path_when_existing_file_hash_changed(self) -> None:
        """当前数据库路径虽存在但 hash 已变化时，应切换到真实匹配路径。"""

        stale_file = self._write_library_file("Library/Zeta/current.bin", b"changed-content")
        real_file = self._write_library_file("Library/Alpha/real.bin", b"original-content")
        file_hash = compute_xxhash64(real_file)
        self._insert_asset_row(
            file_hash=file_hash,
            file_path="Library/Zeta/current.bin",
            status=AssetStatus.NORMAL,
            meta_json='{"pinned":false}',
        )

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            result = LibraryRepairer(context).run()
        finally:
            self._dispose_context(context)

        rows = self._fetch_asset_rows()
        self.assertNotEqual(compute_xxhash64(stale_file), file_hash)
        self.assertEqual(result.scanned_files, 2)
        self.assertEqual(result.new_assets, 1)
        self.assertEqual(result.restored_assets, 0)
        self.assertEqual(result.updated_paths, 1)
        self.assertEqual(result.marked_deleted, 0)
        self.assertEqual(
            rows,
            [
                (
                    file_hash,
                    "Library/Alpha/real.bin",
                    int(AssetStatus.NORMAL),
                    '{"pinned":false}',
                ),
                (
                    compute_xxhash64(stale_file),
                    "Library/Zeta/current.bin",
                    int(AssetStatus.NORMAL),
                    "{}",
                ),
            ],
        )

    def test_path_matches_hash_rejects_malformed_library_relative_path(self) -> None:
        """canonical-path 守卫不应把畸形 `Library/...` 路径当作有效当前路径。"""

        _ = self._write_library_file("Library/Alpha/asset.bin", b"canonical-bytes")

        context = self._create_context()
        try:
            from src.infrastructure.library_repair import LibraryRepairer

            repairer = LibraryRepairer(context)
            is_valid = repairer._path_matches_hash("Library/../Library/Alpha/asset.bin")
        finally:
            self._dispose_context(context)

        self.assertFalse(is_valid)

    def _build_workspace(self) -> None:
        """构造最小合法工作区布局供 repair 测试复用。"""

        required_dirs = (
            ".image_etl",
            "Inbox",
            "Library",
            "Review",
            "_Trash",
            "_Trash/Corrupted",
            "_Trash/Review_Duplicates",
        )
        for relative_dir in required_dirs:
            (self.workspace_root / relative_dir).mkdir(parents=True, exist_ok=True)

        _ = (self.workspace_root / ".image_etl" / "config.yaml").write_text(
            (
                "workspace:\n"
                "  version: '1.0'\n"
                "  name: demo\n"
                "  uid: demo1234\n"
                "  scenario: anime\n"
                "  created_at: '2026-04-24T00:00:00+00:00'\n"
            ),
            encoding="utf-8",
        )
        self.db_path.touch()

    def _create_context(self, *, scenario: ScenarioEnum = ScenarioEnum.ANIME) -> WorkspaceContext:
        """构造只包含 repair 所需字段的最小上下文。"""

        runtime_cfg = RuntimeConfig(
            workspace_root=self.workspace_root,
            device="cpu",
            shadow_mode=False,
            ai_concurrency=1,
        )
        app_cfg = AppConfig(
            workspace=WorkspaceConfig(
                version="1.0",
                name="demo",
                uid="demo1234",
                scenario=scenario,
                created_at="2026-04-24T00:00:00+00:00",
            )
        )

        context = WorkspaceContext(runtime_cfg, app_cfg)
        context.db_manager = DatabaseManager(runtime_cfg.metadata_db_path)
        context.active_db_path = runtime_cfg.metadata_db_path
        return context

    def _dispose_context(self, context: WorkspaceContext) -> None:
        """释放测试中手动挂接的数据库资源。"""

        if context.db_manager is not None:
            context.db_manager.dispose()
            context.db_manager = None

    def _write_library_file(self, relative_path: str, content: bytes) -> Path:
        """在工作区内写入一个 Library 测试文件。"""

        absolute_path = self.workspace_root / Path(relative_path)
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        _ = absolute_path.write_bytes(content)
        return absolute_path

    def _insert_asset_row(
        self,
        *,
        file_hash: str,
        file_path: str,
        status: AssetStatus,
        meta_json: str,
    ) -> None:
        """直接写入最小资产记录，构造 repair 前置状态。"""

        context = self._create_context()
        self._dispose_context(context)

        with closing(sqlite3.connect(self.db_path)) as connection:
            _ = connection.execute(
                "INSERT INTO assets (file_hash, file_path, status, meta_json) VALUES (?, ?, ?, ?)",
                (file_hash, file_path, int(status), meta_json),
            )
            connection.commit()

    def _fetch_asset_rows(self) -> list[tuple[str, str, int, str]]:
        """按稳定顺序读取当前 `assets` 表内容。"""

        with closing(sqlite3.connect(self.db_path)) as connection:
            raw_rows = cast(
                list[tuple[object, object, object, object]],
                list(
                    connection.execute(
                        "SELECT file_hash, file_path, status, meta_json FROM assets ORDER BY id"
                    )
                ),
            )

        rows = [
            (
                str(file_hash),
                str(file_path),
                int(cast(int | str | bytes, status)),
                str(meta_json),
            )
            for file_hash, file_path, status, meta_json in raw_rows
        ]
        return rows


if __name__ == "__main__":
    _ = unittest.main()
