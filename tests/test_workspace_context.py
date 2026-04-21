from __future__ import annotations

from contextlib import closing
import sqlite3
import tempfile
import unittest
from typing import cast
from pathlib import Path
from unittest.mock import patch

from src.core.config import RuntimeConfig
from src.core.context import WorkspaceContext


class WorkspaceContextLifecycleTest(unittest.TestCase):
    """验证 Task 4 需要冻结的 direct/shadow 生命周期边界。"""

    def test_bootstrap_direct_mode_initializes_and_releases_lock(self) -> None:
        """direct 模式应直接使用 metadata.db，并在退出时释放锁。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            runtime_cfg = RuntimeConfig(workspace_root=workspace_root, device="cpu")

            with WorkspaceContext.bootstrap(runtime_cfg) as context:
                self.assertEqual(context.active_db_mode, "direct")
                self.assertEqual(context.active_db_path, runtime_cfg.metadata_db_path)
                self.assertTrue(runtime_cfg.lock_file_path.exists())

            self.assertFalse(runtime_cfg.lock_file_path.exists())

    def test_bootstrap_shadow_mode_commits_back_to_source_db(self) -> None:
        """shadow 模式退出时应回写源库并释放锁。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)
            runtime_cfg = RuntimeConfig(
                workspace_root=workspace_root,
                device="cpu",
                shadow_mode=True,
            )

            with patch("tempfile.gettempdir", return_value=str(Path(temp_dir) / "shadow-temp")):
                with WorkspaceContext.bootstrap(runtime_cfg) as context:
                    self.assertEqual(context.active_db_mode, "shadow")
                    self.assertNotEqual(context.active_db_path, runtime_cfg.metadata_db_path)
                    self.assertTrue(context.active_db_path.exists())
                    self.assertTrue(runtime_cfg.lock_file_path.exists())

                self.assertFalse(runtime_cfg.lock_file_path.exists())
                self.assertTrue(runtime_cfg.metadata_db_path.exists())
                self.assertGreater(runtime_cfg.metadata_db_path.stat().st_size, 0)

                with closing(sqlite3.connect(runtime_cfg.metadata_db_path)) as connection:
                    rows = cast(
                        list[tuple[str]],
                        list(
                            connection.execute(
                                "SELECT name FROM sqlite_master WHERE type='table'"
                            )
                        ),
                    )
                    table_names = {row[0] for row in rows}

                self.assertIn("assets", table_names)
                self.assertIn("asset_vectors", table_names)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供生命周期测试复用。"""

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


if __name__ == "__main__":
    _ = unittest.main()
