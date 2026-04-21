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


class EndToEndNoAiLoopTest(unittest.TestCase):
    """验证阶段 2 无 AI 最小整理闭环。"""

    def test_run_processes_valid_corrupted_and_duplicate_files_end_to_end(self) -> None:
        """`run` 应完成扫描、坏图隔离、去重、归档与索引写入。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            # 预置一个已在 Library 中存在的实体及其 DB 索引，供去重路径命中。
            library_existing = workspace_root / "Library" / "existing.png"
            self._create_valid_image(library_existing, color=(10, 20, 30))
            existing_hash = self._xxh64_file(library_existing)
            self._insert_asset_record(
                workspace_root,
                file_hash=existing_hash,
                file_path="Library/existing.png",
            )

            inbox_root = workspace_root / "Inbox"
            # 新文件：应归档。
            fresh_file = inbox_root / "fresh.png"
            self._create_valid_image(fresh_file, color=(90, 80, 70))
            # 损坏文件：应移入 Corrupted。
            corrupted_file = inbox_root / "broken.jpg"
            _ = corrupted_file.write_bytes(b"broken-image")
            # 重复文件：应直接删除。
            duplicate_file = inbox_root / "duplicate.png"
            self._create_valid_image(duplicate_file, color=(10, 20, 30))
            # 不支持格式：应保留在 Inbox，不参与后续处理。
            ignored_file = inbox_root / "note.txt"
            _ = ignored_file.write_text("ignore me", encoding="utf-8")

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
            self.assertIn("corrupted_inbox_files: 1", result.stdout)
            self.assertIn("duplicate_inbox_files: 1", result.stdout)
            self.assertIn("archived_inbox_files: 1", result.stdout)

            archived_fresh = workspace_root / "Library" / "Uncategorized" / "fresh.png"
            self.assertTrue(archived_fresh.exists())
            self.assertTrue(library_existing.exists())
            self.assertFalse(fresh_file.exists())
            self.assertFalse(corrupted_file.exists())
            self.assertFalse(duplicate_file.exists())
            self.assertTrue(ignored_file.exists())

            corrupted_target = workspace_root / "_Trash" / "Corrupted"
            dated_dirs = [entry for entry in corrupted_target.iterdir() if entry.is_dir()]
            self.assertEqual(len(dated_dirs), 1)
            self.assertTrue((dated_dirs[0] / "broken.jpg").exists())

            with closing(sqlite3.connect(workspace_root / ".image_etl" / "metadata.db")) as connection:
                rows = list(
                    connection.execute(
                        "SELECT file_hash, file_path, status, meta_json FROM assets ORDER BY file_path"
                    )
                )

            fresh_hash = self._xxh64_file(archived_fresh)
            self.assertEqual(
                rows,
                [
                    (fresh_hash, "Library/Uncategorized/fresh.png", 1, "{}"),
                    (existing_hash, "Library/existing.png", 1, "{}"),
                ],
            )

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供端到端测试复用。"""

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

    def _insert_asset_record(self, workspace_root: Path, *, file_hash: str, file_path: str) -> None:
        """直接写入最小资产记录，供端到端测试预置索引。"""

        db_path = workspace_root / ".image_etl" / "metadata.db"
        from src.infrastructure.db import DatabaseManager

        db_manager = DatabaseManager(db_path)
        db_manager.dispose()

        with closing(sqlite3.connect(db_path)) as connection:
            _ = connection.execute(
                "INSERT INTO assets (file_hash, file_path, status, meta_json) VALUES (?, ?, ?, ?)",
                (file_hash, file_path, 1, "{}"),
            )
            connection.commit()

    def _xxh64_file(self, file_path: Path) -> str:
        """使用真实 xxhash 计算文件哈希。"""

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
