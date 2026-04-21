from __future__ import annotations

from contextlib import closing
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class DeduplicationTest(unittest.TestCase):
    """验证 Task 7 的 xxHash64 与基础去重行为。"""

    def test_isolate_duplicates_deletes_inbox_copy_when_db_hit_points_to_live_library_file(self) -> None:
        """命中存活 Library 实体时应直接删除 Inbox 冗余副本。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            library_file = workspace_root / "Library" / "existing.png"
            self._create_valid_image(library_file, color=(255, 0, 0))

            inbox_file = workspace_root / "Inbox" / "duplicate.png"
            self._create_valid_image(inbox_file, color=(255, 0, 0))

            duplicate_hash = self._xxh64_file(library_file)
            self._insert_asset_record(
                workspace_root,
                file_hash=duplicate_hash,
                file_path="Library/existing.png",
            )

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files
            from src.infrastructure.deduplication import isolate_duplicates
            from src.infrastructure.db import DatabaseManager

            scanned_files = scan_inbox(workspace_root)
            isolation_result = isolate_corrupted_files(workspace_root, scanned_files)
            db_manager = DatabaseManager(workspace_root / ".image_etl" / "metadata.db")

            try:
                result = isolate_duplicates(
                    workspace_root,
                    isolation_result.pending_files,
                    db_manager=db_manager,
                )
            finally:
                db_manager.dispose()

            self.assertEqual(result.pending_files, [])
            self.assertEqual(len(result.duplicate_files), 1)
            self.assertEqual(
                result.duplicate_files[0].original_relative_path,
                "Inbox/duplicate.png",
            )
            self.assertEqual(
                result.duplicate_files[0].matched_library_path,
                "Library/existing.png",
            )
            self.assertEqual(result.duplicate_files[0].file_hash, duplicate_hash)
            self.assertFalse(inbox_file.exists())

    def test_isolate_duplicates_ignores_stale_db_hit_when_library_file_is_missing(self) -> None:
        """命中失效索引时应保留当前 Inbox 文件继续 pending。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_file = workspace_root / "Inbox" / "fresh.png"
            self._create_valid_image(inbox_file, color=(0, 255, 0))
            stale_hash = self._xxh64_file(inbox_file)
            self._insert_asset_record(
                workspace_root,
                file_hash=stale_hash,
                file_path="Library/missing.png",
            )

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files
            from src.infrastructure.deduplication import isolate_duplicates
            from src.infrastructure.db import DatabaseManager

            scanned_files = scan_inbox(workspace_root)
            isolation_result = isolate_corrupted_files(workspace_root, scanned_files)
            db_manager = DatabaseManager(workspace_root / ".image_etl" / "metadata.db")

            try:
                result = isolate_duplicates(
                    workspace_root,
                    isolation_result.pending_files,
                    db_manager=db_manager,
                )
            finally:
                db_manager.dispose()

            self.assertEqual(len(result.pending_files), 1)
            self.assertEqual(result.pending_files[0].workspace_relative_path, "Inbox/fresh.png")
            self.assertEqual(result.pending_files[0].file_hash, stale_hash)
            self.assertEqual(result.duplicate_files, [])
            self.assertTrue(inbox_file.exists())

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供去重测试复用。"""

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
            (workspace_root / relative_dir).mkdir(parents=True, exist_ok=True)

        _ = (workspace_root / ".image_etl" / "config.yaml").write_text(
            (
                "workspace:\n"
                "  version: '1.0'\n"
                "  name: demo\n"
                "  uid: demo1234\n"
                "  scenario: anime\n"
                "  created_at: '2026-04-20T00:00:00+00:00'\n"
            ),
            encoding="utf-8",
        )
        (workspace_root / ".image_etl" / "metadata.db").touch()

    def _create_valid_image(self, image_path: Path, *, color: tuple[int, int, int]) -> None:
        """创建一个可被 Pillow 校验通过的最小图片。"""

        Image.new("RGB", (1, 1), color=color).save(image_path)

    def _insert_asset_record(self, workspace_root: Path, *, file_hash: str, file_path: str) -> None:
        """直接写入最小资产记录，供去重测试使用。"""

        db_path = workspace_root / ".image_etl" / "metadata.db"
        from src.infrastructure.db import DatabaseManager

        db_manager = DatabaseManager(db_path)
        try:
            pass
        finally:
            db_manager.dispose()

        with closing(sqlite3.connect(db_path)) as connection:
            _ = connection.execute(
                "INSERT INTO assets (file_hash, file_path, status, meta_json) VALUES (?, ?, ?, ?)",
                (file_hash, file_path, 1, "{}"),
            )
            connection.commit()

    def _xxh64_file(self, file_path: Path) -> str:
        """使用真实 xxhash 计算文件哈希，锁定 Task 7 契约。"""

        import xxhash

        hasher = xxhash.xxh64()
        with file_path.open("rb") as input_file:
            for chunk in iter(lambda: input_file.read(1024 * 1024), b""):
                hasher.update(chunk)
        return hasher.hexdigest()


class RunCommandDeduplicationIntegrationTest(unittest.TestCase):
    """验证 `run` 已接入 Task 7 去重汇总输出。"""

    def test_run_reports_duplicate_file_count_and_deletes_duplicate_inbox_copy(self) -> None:
        """`run` 应删除真正重复的 Inbox 副本并输出汇总。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            library_file = workspace_root / "Library" / "existing.png"
            self._create_valid_image(library_file, color=(128, 0, 128))

            inbox_file = workspace_root / "Inbox" / "duplicate.png"
            self._create_valid_image(inbox_file, color=(128, 0, 128))

            duplicate_hash = self._xxh64_file(library_file)
            self._insert_asset_record(
                workspace_root,
                file_hash=duplicate_hash,
                file_path="Library/existing.png",
            )

            result = subprocess.run(
                [
                    sys.executable,
                    "main.py",
                    "run",
                    str(workspace_root),
                    "--device",
                    "cpu",
                    "--ai-concurrency",
                    "1",
                ],
                cwd=PROJECT_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
            self.assertIn("pending_inbox_files: 0", result.stdout)
            self.assertIn("corrupted_inbox_files: 0", result.stdout)
            self.assertIn("duplicate_inbox_files: 1", result.stdout)
            self.assertFalse(inbox_file.exists())

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供 CLI 集成测试复用。"""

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
            (workspace_root / relative_dir).mkdir(parents=True, exist_ok=True)

        _ = (workspace_root / ".image_etl" / "config.yaml").write_text(
            (
                "workspace:\n"
                "  version: '1.0'\n"
                "  name: demo\n"
                "  uid: demo1234\n"
                "  scenario: anime\n"
                "  created_at: '2026-04-20T00:00:00+00:00'\n"
            ),
            encoding="utf-8",
        )
        (workspace_root / ".image_etl" / "metadata.db").touch()

    def _create_valid_image(self, image_path: Path, *, color: tuple[int, int, int]) -> None:
        """创建一个可被 Pillow 校验通过的最小图片。"""

        Image.new("RGB", (1, 1), color=color).save(image_path)

    def _insert_asset_record(self, workspace_root: Path, *, file_hash: str, file_path: str) -> None:
        """直接写入最小资产记录，供 CLI 去重集成测试使用。"""

        db_path = workspace_root / ".image_etl" / "metadata.db"
        from src.infrastructure.db import DatabaseManager

        db_manager = DatabaseManager(db_path)
        try:
            pass
        finally:
            db_manager.dispose()

        with closing(sqlite3.connect(db_path)) as connection:
            _ = connection.execute(
                "INSERT INTO assets (file_hash, file_path, status, meta_json) VALUES (?, ?, ?, ?)",
                (file_hash, file_path, 1, "{}"),
            )
            connection.commit()

    def _xxh64_file(self, file_path: Path) -> str:
        """使用真实 xxhash 计算文件哈希，锁定 Task 7 契约。"""

        import xxhash

        hasher = xxhash.xxh64()
        with file_path.open("rb") as input_file:
            for chunk in iter(lambda: input_file.read(1024 * 1024), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
