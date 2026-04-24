from __future__ import annotations

from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import patch

from click.testing import Result
from typer.testing import CliRunner

from src.core.config import RuntimeConfig
from src.core.context import WorkspaceContext
from src.domain.models import AssetStatus
from src.infrastructure.deduplication import compute_xxhash64
from src.infrastructure.library_repair import RepairResult
from src.pipelines.maintenance import MaintenanceAction
from src.pipelines.maintenance import run_maintenance_action
from src.ui.cli import app


class MaintainCliRegressionTest(unittest.TestCase):
    """验证 Task 2 的维护命令参数校验与占位分发。"""

    def test_run_maintenance_action_repair_delegates_to_library_repairer(self) -> None:
        """`REPAIR` 应委托给 `LibraryRepairer` 并返回 repair 统计结果。"""

        expected_context = cast(WorkspaceContext, object())
        expected_result = RepairResult(
            scanned_files=7,
            new_assets=2,
            restored_assets=1,
            updated_paths=3,
            marked_deleted=4,
        )
        repairer_calls: list[object] = []

        class _Repairer:
            def __init__(self, context: object) -> None:
                repairer_calls.append(context)

            def run(self) -> RepairResult:
                return expected_result

        with patch("src.pipelines.maintenance.LibraryRepairer", _Repairer, create=True):
            result = run_maintenance_action(MaintenanceAction.REPAIR, expected_context)  # type: ignore[arg-type]

        self.assertIs(result, expected_result)
        self.assertEqual(repairer_calls, [expected_context])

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
            expected_result = RepairResult(
                scanned_files=7,
                new_assets=2,
                restored_assets=1,
                updated_paths=3,
                marked_deleted=4,
            )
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

            def _dispatch(action: MaintenanceAction, context: object) -> RepairResult:
                dispatcher_calls.append((action, context))
                return expected_result

            with patch("src.ui.cli.WorkspaceContext.bootstrap", side_effect=_bootstrap), patch(
                "src.ui.cli.run_maintenance_action", side_effect=_dispatch
            ):
                result = self._run_cli("maintain", str(workspace_root), "--repair")

            self.assertEqual(result.exit_code, 0, msg=self._format_failure(result))
            self.assertEqual(len(bootstrap_calls), 1)
            self.assertEqual(len(dispatcher_calls), 1)
            self.assertEqual(dispatcher_calls[0][0].value, "repair")
            self.assertIs(dispatcher_calls[0][1], expected_context)
            self._assert_repair_summary(result, expected_result)

    def test_maintain_repair_uses_real_bootstrap_on_valid_workspace(self) -> None:
        """`maintain --repair` 在合法工作区上应真实进入 bootstrap。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)

            result = self._run_cli("maintain", str(workspace_root), "--repair")

            self.assertEqual(result.exit_code, 0, msg=self._format_failure(result))
            self._assert_repair_summary(
                result,
                RepairResult(
                    scanned_files=0,
                    new_assets=0,
                    restored_assets=0,
                    updated_paths=0,
                    marked_deleted=0,
                ),
            )
            self.assertFalse((workspace_root / ".image_etl" / ".lock").exists())

    def test_maintain_repair_indexes_real_library_file_through_real_bootstrap(self) -> None:
        """`maintain --repair` 应通过真实 bootstrap 将缺失的 Library 文件写入索引。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir) / "workspace"
            self._build_workspace(workspace_root)

            library_file = workspace_root / "Library" / "Albums" / "fresh.bin"
            library_file.parent.mkdir(parents=True, exist_ok=True)
            _ = library_file.write_bytes(b"fresh-binary")
            expected_hash = compute_xxhash64(library_file)

            result = self._run_cli("maintain", str(workspace_root), "--repair")

            self.assertEqual(result.exit_code, 0, msg=self._format_failure(result))
            self._assert_repair_summary(
                result,
                RepairResult(
                    scanned_files=1,
                    new_assets=1,
                    restored_assets=0,
                    updated_paths=0,
                    marked_deleted=0,
                ),
            )
            self.assertEqual(
                self._fetch_asset_rows(workspace_root),
                [
                    (
                        expected_hash,
                        "Library/Albums/fresh.bin",
                        int(AssetStatus.NORMAL),
                        "{}",
                    )
                ],
            )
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

        _ = (workspace_root / ".image_etl" / "config.yaml").write_text(
            "\n".join(
                (
                    "workspace:",
                    "  version: '1.0'",
                    "  name: demo",
                    "  uid: demo1234",
                    "  scenario: anime",
                    "  created_at: '2026-04-20T00:00:00+00:00'",
                )
            )
            + "\n",
            encoding="utf-8",
        )
        (workspace_root / ".image_etl" / "metadata.db").touch()

    def _fetch_asset_rows(self, workspace_root: Path) -> list[tuple[str, str, int, str]]:
        """读取当前 metadata.db 中的资产行，供 CLI 集成断言复用。"""

        db_path = workspace_root / ".image_etl" / "metadata.db"
        with closing(sqlite3.connect(db_path)) as connection:
            rows_raw = connection.execute(
                "SELECT file_hash, file_path, status, meta_json FROM assets ORDER BY id"
            ).fetchall()
        rows = cast(list[tuple[str, str, int, str]], rows_raw)

        return [(file_hash, file_path, status, meta_json) for file_hash, file_path, status, meta_json in rows]

    def _assert_repair_summary(self, result: Result, expected: RepairResult) -> None:
        """断言 CLI 输出了 repair 结果的精简统计摘要。"""

        self.assertEqual(result.stderr, "")
        self.assertIn("Repair summary", result.stdout)
        self.assertIn(f"scanned_files={expected.scanned_files}", result.stdout)
        self.assertIn(f"new_assets={expected.new_assets}", result.stdout)
        self.assertIn(f"restored_assets={expected.restored_assets}", result.stdout)
        self.assertIn(f"updated_paths={expected.updated_paths}", result.stdout)
        self.assertIn(f"marked_deleted={expected.marked_deleted}", result.stdout)

    def _format_failure(self, result: Result) -> str:
        """在断言失败时输出完整上下文。"""

        return (
            f"exit_code={result.exit_code}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    _ = unittest.main()
