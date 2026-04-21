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


class ArchiveIndexerTest(unittest.TestCase):
    """验证 Task 8 的最小归档动作与索引写入。"""

    def test_archive_pending_files_moves_file_to_library_and_inserts_index(self) -> None:
        """有效文件应被移入 `Library/Uncategorized/` 并写入索引。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_file = workspace_root / "Inbox" / "fresh.png"
            self._create_valid_image(inbox_file, color=(20, 40, 60))

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files
            from src.infrastructure.deduplication import isolate_duplicates
            from src.infrastructure.archive_indexer import archive_pending_files
            from src.infrastructure.db import DatabaseManager

            db_manager = DatabaseManager(workspace_root / ".image_etl" / "metadata.db")
            try:
                scanned_files = scan_inbox(workspace_root)
                isolation_result = isolate_corrupted_files(workspace_root, scanned_files)
                deduplication_result = isolate_duplicates(
                    workspace_root,
                    isolation_result.pending_files,
                    db_manager=db_manager,
                )
                result = archive_pending_files(
                    workspace_root,
                    deduplication_result.pending_files,
                    db_manager=db_manager,
                )
            finally:
                db_manager.dispose()

            archived_file = workspace_root / "Library" / "Uncategorized" / "fresh.png"
            self.assertFalse(inbox_file.exists())
            self.assertTrue(archived_file.exists())
            self.assertEqual(len(result.archived_files), 1)
            self.assertEqual(result.archived_files[0].file_path, "Library/Uncategorized/fresh.png")
            self.assertEqual(result.archived_files[0].file_hash, deduplication_result.pending_files[0].file_hash)

            with closing(sqlite3.connect(workspace_root / ".image_etl" / "metadata.db")) as connection:
                rows = list(
                    connection.execute(
                        "SELECT file_hash, file_path, status, meta_json FROM assets ORDER BY id"
                    )
                )

            self.assertEqual(rows, [(deduplication_result.pending_files[0].file_hash, "Library/Uncategorized/fresh.png", 1, "{}")])

    def test_archive_pending_files_uses_stable_suffix_when_target_name_already_exists(self) -> None:
        """目标文件名冲突时应使用稳定后缀改名，不覆盖已有实体。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            existing_file = workspace_root / "Library" / "Uncategorized" / "fresh.png"
            self._create_valid_image(existing_file, color=(1, 2, 3))

            inbox_file = workspace_root / "Inbox" / "fresh.png"
            self._create_valid_image(inbox_file, color=(4, 5, 6))

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files
            from src.infrastructure.deduplication import isolate_duplicates
            from src.infrastructure.archive_indexer import archive_pending_files
            from src.infrastructure.db import DatabaseManager

            db_manager = DatabaseManager(workspace_root / ".image_etl" / "metadata.db")
            try:
                scanned_files = scan_inbox(workspace_root)
                isolation_result = isolate_corrupted_files(workspace_root, scanned_files)
                deduplication_result = isolate_duplicates(
                    workspace_root,
                    isolation_result.pending_files,
                    db_manager=db_manager,
                )
                result = archive_pending_files(
                    workspace_root,
                    deduplication_result.pending_files,
                    db_manager=db_manager,
                )
            finally:
                db_manager.dispose()

            self.assertEqual(len(result.archived_files), 1)
            archived_path = result.archived_files[0].file_path
            self.assertEqual(archived_path, f"Library/Uncategorized/fresh__{deduplication_result.pending_files[0].file_hash[:8]}.png")
            self.assertTrue((workspace_root / archived_path).exists())
            self.assertTrue(existing_file.exists())

    def test_archive_pending_files_logs_collision_warning_and_keeps_later_file_in_inbox(self) -> None:
        """同批次同 hash 不同 size 时应记录疑似碰撞 warning 并保留后续文件。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            first_file = workspace_root / "Inbox" / "first.png"
            second_file = workspace_root / "Inbox" / "second.png"
            _ = first_file.write_bytes(b"a")
            _ = second_file.write_bytes(b"bb")

            from src.infrastructure.archive_indexer import archive_pending_files
            from src.infrastructure.deduplication import HashedInboxFile
            from src.infrastructure.db import DatabaseManager

            db_manager = DatabaseManager(workspace_root / ".image_etl" / "metadata.db")
            try:
                with self.assertLogs("src.infrastructure.archive_indexer", level="WARNING") as captured_logs:
                    result = archive_pending_files(
                        workspace_root,
                        [
                            HashedInboxFile(
                                absolute_path=first_file,
                                workspace_relative_path="Inbox/first.png",
                                file_hash="1234567890abcdef",
                                file_size=1,
                            ),
                            HashedInboxFile(
                                absolute_path=second_file,
                                workspace_relative_path="Inbox/second.png",
                                file_hash="1234567890abcdef",
                                file_size=2,
                            ),
                        ],
                        db_manager=db_manager,
                    )
            finally:
                db_manager.dispose()

            self.assertEqual(len(result.archived_files), 1)
            self.assertFalse(first_file.exists())
            self.assertTrue(second_file.exists())
            self.assertIn("检测到疑似 xxHash64 碰撞", "\n".join(captured_logs.output))

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供归档测试复用。"""

        required_dirs = (
            ".image_etl",
            "Inbox",
            "Library",
            "Library/Uncategorized",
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


class RunCommandArchiveIntegrationTest(unittest.TestCase):
    """验证 `run` 已接入 Task 8 归档汇总输出。"""

    def test_run_reports_archived_file_count_and_moves_file_into_library(self) -> None:
        """`run` 应归档最终有效文件并输出汇总。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_file = workspace_root / "Inbox" / "archivable.png"
            self._create_valid_image(inbox_file, color=(70, 80, 90))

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

            archived_file = workspace_root / "Library" / "Uncategorized" / "archivable.png"

            self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
            self.assertIn("pending_inbox_files: 0", result.stdout)
            self.assertIn("corrupted_inbox_files: 0", result.stdout)
            self.assertIn("duplicate_inbox_files: 0", result.stdout)
            self.assertIn("archived_inbox_files: 1", result.stdout)
            self.assertFalse(inbox_file.exists())
            self.assertTrue(archived_file.exists())

    def test_run_reports_remaining_pending_files_and_warning_for_same_batch_same_hash(self) -> None:
        """同批次同 hash 时应留下后续文件并在汇总中反映 remaining pending。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            first_file = inbox_root / "dup-a.png"
            second_file = inbox_root / "dup-b.png"
            self._create_valid_image(first_file, color=(7, 8, 9))
            self._create_valid_image(second_file, color=(7, 8, 9))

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
            self.assertIn("pending_inbox_files: 1", result.stdout)
            self.assertIn("archived_inbox_files: 1", result.stdout)
            self.assertIn("检测到同批次重复候选", result.stdout + result.stderr)
            self.assertEqual(first_file.exists() or second_file.exists(), True)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供 CLI 集成测试复用。"""

        required_dirs = (
            ".image_etl",
            "Inbox",
            "Library",
            "Library/Uncategorized",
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

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
