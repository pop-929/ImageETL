from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.config import RuntimeConfig
from src.core.context import WorkspaceContext
from src.core.exceptions import ConfigValidationError


class ConfigValidationTest(unittest.TestCase):
    """验证 Task 4 需要冻结的配置校验边界。"""

    def test_load_app_config_rejects_invalid_yaml_syntax(self) -> None:
        """YAML 语法错误时应直接抛出配置校验异常。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            _ = (workspace_root / ".image_etl" / "config.yaml").write_text(
                "workspace:\n  version: '1.0'\n  name: [broken\n",
                encoding="utf-8",
            )

            runtime_cfg = RuntimeConfig(workspace_root=workspace_root, device="cpu")

            with self.assertRaises(ConfigValidationError):
                _ = WorkspaceContext.load_app_config(runtime_cfg)

    def test_load_app_config_rejects_extra_workspace_fields(self) -> None:
        """配置出现未声明字段时应按 Fail-Fast 拒绝。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)
            _ = (workspace_root / ".image_etl" / "config.yaml").write_text(
                (
                    "workspace:\n"
                    "  version: '1.0'\n"
                    "  name: demo\n"
                    "  uid: demo1234\n"
                    "  scenario: anime\n"
                    "  created_at: '2026-04-20T00:00:00+00:00'\n"
                    "  unexpected: true\n"
                ),
                encoding="utf-8",
            )

            runtime_cfg = RuntimeConfig(workspace_root=workspace_root, device="cpu")

            with self.assertRaises(ConfigValidationError):
                _ = WorkspaceContext.load_app_config(runtime_cfg)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供配置测试复用。"""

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
