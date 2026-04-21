from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class InboxScannerTest(unittest.TestCase):
    """验证 Task 5 通用扫描层的最小行为。"""

    def test_scan_inbox_recursively_collects_whitelisted_files(self) -> None:
        """扫描层应仅递归收集 Inbox 内白名单格式文件。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            _ = (inbox_root / "cover.JPG").write_bytes(b"jpg")
            _ = (inbox_root / "notes.txt").write_text("ignore", encoding="utf-8")
            (inbox_root / "nested").mkdir()
            _ = (inbox_root / "nested" / "scene.png").write_bytes(b"png")
            _ = (inbox_root / "nested" / "clip.webp").write_bytes(b"webp")
            _ = (inbox_root / "nested" / "video.avif").write_bytes(b"avif")
            _ = (workspace_root / "Review" / "manual.jpeg").write_bytes(b"jpeg")

            from src.infrastructure.inbox_scanner import scan_inbox

            pending_files = scan_inbox(workspace_root)

            self.assertEqual(
                [pending_file.workspace_relative_path for pending_file in pending_files],
                [
                    "Inbox/cover.JPG",
                    "Inbox/nested/clip.webp",
                    "Inbox/nested/scene.png",
                ],
            )
            self.assertEqual(
                [pending_file.absolute_path for pending_file in pending_files],
                [
                    inbox_root / "cover.JPG",
                    inbox_root / "nested" / "clip.webp",
                    inbox_root / "nested" / "scene.png",
                ],
            )

    def test_scan_inbox_returns_empty_list_when_inbox_has_no_supported_files(self) -> None:
        """当 Inbox 没有白名单命中时应返回空列表。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            _ = (workspace_root / "Inbox" / "readme.md").write_text("ignore", encoding="utf-8")

            from src.infrastructure.inbox_scanner import scan_inbox

            self.assertEqual(scan_inbox(workspace_root), [])

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供扫描测试复用。"""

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


class RunCommandScannerIntegrationTest(unittest.TestCase):
    """验证 `run` 已接入 Task 5 扫描汇总输出。"""

    def test_run_reports_pending_inbox_file_count(self) -> None:
        """`run` 应把白名单命中的有效文件继续归档并输出汇总。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            inbox_root = workspace_root / "Inbox"
            self._create_valid_image(inbox_root / "a.jpg")
            self._create_valid_image(inbox_root / "b.heic", format_name="PNG")
            _ = (inbox_root / "c.txt").write_text("ignore", encoding="utf-8")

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
            self.assertIn("duplicate_inbox_files: 0", result.stdout)
            self.assertIn("archived_inbox_files: 2", result.stdout)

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

    def _create_valid_image(self, image_path: Path, *, format_name: str | None = None) -> None:
        """创建一个可被 Pillow 校验通过的最小图片。"""

        suffix = image_path.suffix.lower()
        inferred_format = {
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".png": "PNG",
            ".webp": "WEBP",
            ".heic": "PNG",
        }.get(suffix, suffix.removeprefix(".").upper())
        save_format = format_name or inferred_format
        Image.new("RGB", (1, 1), color=(0, 0, 255)).save(image_path, format=save_format)

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
