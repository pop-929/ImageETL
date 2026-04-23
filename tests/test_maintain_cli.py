from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from click.testing import Result
from typer.testing import CliRunner

from src.core.config import RuntimeConfig
from src.core.context import WorkspaceContext
from src.pipelines.maintenance import MaintenanceAction
from src.ui.cli import app


class MaintainCliRegressionTest(unittest.TestCase):
    """验证 Task 2 的维护命令参数校验与占位分发。"""

    def test_maintain_requires_exactly_one_action_flag(self) -> None:
        """缺少维护动作时应返回参数错误。"""

        result = self._run_cli("maintain", "/tmp/workspace")

        self.assertEqual(result.exit_code, 2, msg=self._format_failure(result))
        self.assertIn("必须且只能指定一个维护动作", result.stderr)

    def test_maintain_rejects_multiple_action_flags(self) -> None:
        """同时传入多个维护动作时应返回参数错误。"""

        result = self._run_cli(
            "maintain",
            "/tmp/workspace",
            "--repair",
            "--reindex",
        )

        self.assertEqual(result.exit_code, 2, msg=self._format_failure(result))
        self.assertIn("必须且只能指定一个维护动作", result.stderr)

    def test_maintain_repair_enters_bootstrap_and_dispatches_action(self) -> None:
        """`maintain --repair` 应复用统一 bootstrap 并进入动作分发。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            workspace_root.mkdir()

            expected_context = object()
            bootstrap_calls: list[RuntimeConfig] = []
            dispatcher_calls: list[tuple[MaintenanceAction, object]] = []

            class _BootstrapContext:
                def __enter__(self) -> object:
                    return expected_context

                def __exit__(
                    self,
                    exc_type: type[BaseException] | None,
                    exc: BaseException | None,
                    tb: object | None,
                ) -> bool:
                    return False

            def _bootstrap(runtime_cfg: RuntimeConfig) -> _BootstrapContext:
                bootstrap_calls.append(runtime_cfg)
                return _BootstrapContext()

            def _dispatch(action: MaintenanceAction, context: object) -> None:
                dispatcher_calls.append((action, context))

            with patch("src.ui.cli.WorkspaceContext.bootstrap", side_effect=_bootstrap), patch(
                "src.ui.cli.run_maintenance_action", side_effect=_dispatch
            ):
                result = self._run_cli("maintain", str(workspace_root), "--repair")

            self.assertEqual(result.exit_code, 0, msg=self._format_failure(result))
            self.assertEqual(len(bootstrap_calls), 1)
            self.assertEqual(len(dispatcher_calls), 1)
            self.assertEqual(dispatcher_calls[0][0].value, "repair")
            self.assertIs(dispatcher_calls[0][1], expected_context)

    def test_maintain_repair_uses_real_bootstrap_on_valid_workspace(self) -> None:
        """`maintain --repair` 在合法工作区上应真实进入 bootstrap。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)

            result = self._run_cli("maintain", str(workspace_root), "--repair")

            self.assertEqual(result.exit_code, 1, msg=self._format_failure(result))
            self.assertIn("repair 维护逻辑", result.stderr)
            self.assertIn("Task 11", result.stderr)
            self.assertFalse((workspace_root / ".image_etl" / ".lock").exists())

    def test_maintain_reindex_reports_action_specific_placeholder(self) -> None:
        """`--reindex` 应映射到后续维护任务的占位失败信息。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)

            result = self._run_cli("maintain", str(workspace_root), "--reindex")

            self.assertEqual(result.exit_code, 1, msg=self._format_failure(result))
            self.assertIn("reindex", result.stderr)
            self.assertIn("后续维护任务", result.stderr)
            self.assertNotIn("Task 11", result.stderr)

    def test_maintain_hardlink_reports_action_specific_placeholder(self) -> None:
        """`--hardlink` 应映射到后续维护任务的占位失败信息。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)

            result = self._run_cli("maintain", str(workspace_root), "--hardlink")

            self.assertEqual(result.exit_code, 1, msg=self._format_failure(result))
            self.assertIn("hardlink", result.stderr)
            self.assertIn("后续维护任务", result.stderr)
            self.assertNotIn("Task 11", result.stderr)

    def _run_cli(self, *args: str) -> Result:
        """执行 CLI 并捕获输出。"""

        return CliRunner().invoke(app, list(args), catch_exceptions=False)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供维护命令回归测试复用。"""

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

    def _format_failure(self, result: Result) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"exit_code={result.exit_code}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
