from __future__ import annotations

from datetime import date
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class CorruptionIsolatorTest(unittest.TestCase):
    """验证 Task 6 损坏文件隔离能力。"""

    def test_isolate_corrupted_files_moves_invalid_image_into_dated_trash(self) -> None:
        """坏图应被移动到 `_Trash/Corrupted/YYYY-MM-DD/`。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            self._create_valid_image(inbox_root / "good.png")
            _ = (inbox_root / "broken.jpg").write_bytes(b"not-an-image")

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files

            pending_files = scan_inbox(workspace_root)
            result = isolate_corrupted_files(
                workspace_root,
                pending_files,
                isolated_on=date(2026, 4, 21),
            )

            self.assertEqual(
                [item.workspace_relative_path for item in result.pending_files],
                ["Inbox/good.png"],
            )
            self.assertEqual(len(result.corrupted_files), 1)
            self.assertEqual(
                result.corrupted_files[0].original_relative_path,
                "Inbox/broken.jpg",
            )
            self.assertEqual(
                result.corrupted_files[0].trashed_relative_path,
                "_Trash/Corrupted/2026-04-21/broken.jpg",
            )
            self.assertFalse((inbox_root / "broken.jpg").exists())
            self.assertTrue(
                (workspace_root / "_Trash" / "Corrupted" / "2026-04-21" / "broken.jpg").exists()
            )

    def test_isolate_corrupted_files_logs_warning_before_overwriting_same_name_in_trash(self) -> None:
        """同日同名坏图覆盖前应输出 warning，提示用户注意。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            _ = (inbox_root / "nested-a").mkdir(parents=True, exist_ok=True)
            _ = (inbox_root / "nested-b").mkdir(parents=True, exist_ok=True)
            _ = (inbox_root / "nested-a" / "broken.jpg").write_bytes(b"broken-a")
            _ = (inbox_root / "nested-b" / "broken.jpg").write_bytes(b"broken-b")

            from src.infrastructure.inbox_scanner import scan_inbox
            from src.infrastructure.corruption_isolator import isolate_corrupted_files

            pending_files = scan_inbox(workspace_root)
            with self.assertLogs("src.infrastructure.corruption_isolator", level="WARNING") as captured_logs:
                result = isolate_corrupted_files(
                    workspace_root,
                    pending_files,
                    isolated_on=date(2026, 4, 21),
                )

            self.assertEqual(len(result.pending_files), 0)
            self.assertEqual(len(result.corrupted_files), 2)
            self.assertIn("即将覆盖已有坏图隔离文件", "\n".join(captured_logs.output))
            self.assertIn("Inbox/nested-b/broken.jpg", "\n".join(captured_logs.output))

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供隔离测试复用。"""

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

    def _create_valid_image(self, image_path: Path) -> None:
        """创建一个可被 Pillow 校验通过的最小图片。"""

        Image.new("RGB", (1, 1), color=(255, 0, 0)).save(image_path)


class RunCommandCorruptionIntegrationTest(unittest.TestCase):
    """验证 `run` 已接入 Task 6 损坏文件隔离汇总输出。"""

    def test_run_reports_corrupted_file_count_and_moves_bad_file(self) -> None:
        """`run` 应隔离坏图、继续归档有效文件并输出汇总。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            self._create_valid_image(inbox_root / "good.png")
            _ = (inbox_root / "broken.jpg").write_bytes(b"bad")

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
            self.assertIn("duplicate_inbox_files: 0", result.stdout)
            self.assertIn("archived_inbox_files: 1", result.stdout)
            self.assertFalse((workspace_root / "Inbox" / "broken.jpg").exists())
            self.assertTrue(
                (workspace_root / "_Trash" / "Corrupted" / date.today().isoformat() / "broken.jpg").exists()
            )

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

    def _create_valid_image(self, image_path: Path) -> None:
        """创建一个可被 Pillow 校验通过的最小图片。"""

        Image.new("RGB", (1, 1), color=(0, 255, 0)).save(image_path)

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
