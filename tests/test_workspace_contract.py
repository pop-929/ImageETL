from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.exceptions import InvalidWorkspaceError
from src.core.workspace_contract import (
    ensure_init_target_ready,
    validate_runtime_workspace,
)


class WorkspaceContractTest(unittest.TestCase):
    """验证 Task 2 收紧后的工作区契约。"""

    def test_init_rejects_missing_target_directory(self) -> None:
        """`init` 只能在已存在目录上初始化。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "missing"

            with self.assertRaises(FileNotFoundError):
                ensure_init_target_ready(workspace_root)

    def test_init_rejects_non_empty_directory(self) -> None:
        """`init` 必须拒绝非空目录，避免覆盖用户已有内容。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            (workspace_root / "notes.txt").write_text("occupied", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                ensure_init_target_ready(workspace_root)

    def test_run_rejects_missing_required_workspace_directory(self) -> None:
        """`run/info` 应拒绝缺少必备目录的工作区。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            (workspace_root / "Inbox").rmdir()

            with self.assertRaises(InvalidWorkspaceError) as context:
                validate_runtime_workspace(workspace_root)

            self.assertIn("Inbox", str(context.exception))

    def test_run_rejects_missing_metadata_db(self) -> None:
        """`run/info` 应拒绝缺少 metadata.db 的工作区。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            (workspace_root / ".image_etl" / "metadata.db").unlink()

            with self.assertRaises(InvalidWorkspaceError) as context:
                validate_runtime_workspace(workspace_root)

            self.assertIn("metadata.db", str(context.exception))

    def test_runtime_workspace_accepts_complete_layout(self) -> None:
        """完整工作区布局应通过运行时契约校验。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            validate_runtime_workspace(workspace_root)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供测试复用。"""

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

        (workspace_root / ".image_etl" / "config.yaml").write_text(
            "workspace:\n"
            "  version: '1.0'\n"
            "  name: demo\n"
            "  uid: demo1234\n"
            "  scenario: anime\n"
            "  created_at: '2026-04-20T00:00:00+00:00'\n",
            encoding="utf-8",
        )
        (workspace_root / ".image_etl" / "metadata.db").touch()


if __name__ == "__main__":
    unittest.main()
