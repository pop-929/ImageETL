# Task 10 Maintain Entry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建 `maintain TARGET --repair/--reindex/--hardlink` 的一等 CLI 入口，并让它复用现有 workspace bootstrap / lock / shadow / DB 初始化通道，同时对尚未落地的维护动作给出明确占位失败。

**Architecture:** CLI 命令面继续放在 `src/ui/cli.py`，运行时参数仍使用现有 `RuntimeConfig`，不新增“mode”字段。维护动作分发下沉到新的 `src/pipelines/maintenance.py`，并通过 `WorkspaceContext.bootstrap()` 统一进入 direct/shadow 生命周期；未实现动作使用专门异常表达，再由 CLI 转换为清晰的 exit 1 输出。

**Tech Stack:** Python 3.12、Typer、Pydantic v2、SQLAlchemy Core、unittest、tempfile。

---

## File Structure

- **Modify:** `tests/test_cli_help.py`
  - 扩展现有 help 冒烟测试，冻结 `maintain` 已出现在根 help 输出中。
- **Create:** `tests/test_maintain_cli.py`
  - 新增维护模式 CLI 回归测试，覆盖动作 flag 互斥、统一 bootstrap 分发、明确占位退出。
- **Modify:** `src/__main__.py`
  - 更新依赖缺失时的最小帮助文案，把 `maintain` 暴露给用户。
- **Modify:** `src/ui/cli.py`
  - 新增 `maintain` 命令；解析 `--repair/--reindex/--hardlink`；复用 `WorkspaceContext.bootstrap()`；捕获占位异常并输出明确错误。
- **Modify:** `src/core/exceptions.py`
  - 新增维护动作占位异常，避免直接抛裸 `NotImplementedError`。
- **Create:** `src/pipelines/maintenance.py`
  - 提供纯分发入口 `run_maintenance_action(...)`；Task 10 只负责抛出动作级别的未实现异常，不提前实现 `repair/reindex/hardlink` 的真实逻辑。

## Scope Guardrails

- Task 10 **只实现入口和分发骨架**；不扫描 `Library`、不修复路径、不重建索引、不处理硬链接清理。
- `RuntimeConfig` 与 `WorkspaceContext` **不改结构**；维护模式只是复用已有 bootstrap，而不是新增第二套上下文生命周期。
- CLI 用户错误（未选动作、同时选多个动作）使用 `typer.BadParameter`，保证错误是命令面级别，而不是运行时 traceback。
- 已知未落地动作使用 `MaintenanceActionPendingError`，由 CLI 转成明确文本 + `exit code 1`，而不是命令不存在。

## Task 1: Freeze the Public CLI Surface

**Files:**
- Modify: `tests/test_cli_help.py`
- Modify: `src/__main__.py`
- Modify: `src/ui/cli.py`

- [ ] **Step 1: Write the failing help assertions**

把 `tests/test_cli_help.py` 两个 help 用例都补上 `maintain` 断言。直接把两个测试方法改成下面这样：

```python
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class CliHelpSmokeTest(unittest.TestCase):
    """验证两个 CLI 入口都能正常输出帮助信息。"""

    def test_root_entry_help_starts_successfully(self) -> None:
        """`python3 main.py --help` 应该成功返回帮助输出。"""

        result = self._run_cli("main.py", "--help")

        self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
        self.assertIn("Usage", result.stdout)
        self.assertIn("init", result.stdout)
        self.assertIn("run", result.stdout)
        self.assertIn("info", result.stdout)
        self.assertIn("maintain", result.stdout)

    def test_package_entry_help_starts_successfully(self) -> None:
        """`python3 -m src --help` 应该成功返回帮助输出。"""

        result = self._run_cli("-m", "src", "--help")

        self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
        self.assertIn("Usage", result.stdout)
        self.assertIn("init", result.stdout)
        self.assertIn("run", result.stdout)
        self.assertIn("info", result.stdout)
        self.assertIn("maintain", result.stdout)

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        """运行 CLI 子进程并捕获输出。"""

        return subprocess.run(
            [sys.executable, *args],
            cwd=PROJECT_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文，便于定位问题。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the help smoke test and confirm RED**

Run: `python3 -m unittest tests.test_cli_help -v`

Expected: FAIL，且失败点是 help 输出中还没有 `maintain`，而不是导入错误或测试拼写错误。

- [ ] **Step 3: Add the command to both help surfaces with the final signature**

先改 `src/__main__.py` 的最小帮助，把命令列表补成下面这样：

```python
def _print_minimal_help(missing_dependencies: Sequence[str]) -> None:
    """在运行依赖缺失时输出最小帮助信息。"""

    dependency_text = ", ".join(missing_dependencies)
    help_text = "\n".join(
        (
            "ImageETL CLI (minimal bootstrap help)",
            "",
            "Usage: python3 main.py [OPTIONS] COMMAND [ARGS]...",
            "       python3 -m src [OPTIONS] COMMAND [ARGS]...",
            "",
            "Commands:",
            "  init      初始化工作区骨架。",
            "  run       启动 bootstrap 就绪态运行入口。",
            "  maintain  启动维护模式入口。",
            "  info      输出工作区与运行时诊断信息。",
            "",
            f"Missing runtime dependencies: {dependency_text}",
            "Install project dependencies declared in pyproject.toml to get full Typer/Rich help output.",
        )
    )
    print(help_text)
```

然后在 `src/ui/cli.py` 中先加出最终的 `maintain` 命令签名，让 Typer help 也能稳定暴露它。此时先用最小占位退出，后续 Task 2 再换成真正的 bootstrap + dispatcher：

```python
@app.command()
def maintain(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[
        Literal["cpu", "cuda", "openvino"],
        typer.Option(help="Inference backend"),
    ] = "cpu",
    ai_concurrency: Annotated[int, typer.Option(help="AI inference concurrency")] = 1,
    shadow_mode: Annotated[bool, typer.Option(help="Enable shadow database mode")] = False,
    repair: Annotated[bool, typer.Option("--repair", help="Repair workspace drift")] = False,
    reindex: Annotated[bool, typer.Option("--reindex", help="Reindex AI vectors")] = False,
    hardlink: Annotated[bool, typer.Option("--hardlink", help="Prune orphan hardlinks")] = False,
) -> None:
    """进入维护模式入口。"""

    _ = (target, device, ai_concurrency, shadow_mode, repair, reindex, hardlink)
    typer.echo("Maintenance mode entry is reserved for Phase 3.")
    raise typer.Exit(code=1)
```

- [ ] **Step 4: Run the help smoke test again and confirm GREEN**

Run: `python3 -m unittest tests.test_cli_help -v`

Expected: PASS，两个 help 入口都能看到 `maintain`。

- [ ] **Step 5: Commit the CLI surface freeze**

```bash
git add tests/test_cli_help.py src/__main__.py src/ui/cli.py
git commit -m "feat: expose maintain command surface"
```

## Task 2: Wire Action Validation, Bootstrap, and Placeholder Dispatch

**Files:**
- Create: `tests/test_maintain_cli.py`
- Modify: `src/core/exceptions.py`
- Create: `src/pipelines/maintenance.py`
- Modify: `src/ui/cli.py`
- Test: `tests/test_maintain_cli.py`

- [ ] **Step 1: Write the failing maintenance CLI regression tests**

新建 `tests/test_maintain_cli.py`，一次性把 Task 10 的核心行为冻结下来：动作 flag 互斥、统一 bootstrap 分发、明确占位退出。文件内容直接写成下面这样：

```python
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from src.ui.cli import app


class MaintainCliTest(unittest.TestCase):
    """验证 Task 10 的维护模式命令面与入口骨架。"""

    def setUp(self) -> None:
        self.runner = CliRunner()

    def test_maintain_rejects_missing_action_flag(self) -> None:
        """未指定维护动作时应直接按 CLI 参数错误拒绝。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            result = self.runner.invoke(app, ["maintain", str(workspace_root)])

        self.assertEqual(result.exit_code, 2, msg=result.output)
        self.assertIn("必须且只能选择一个维护动作", result.output)

    def test_maintain_rejects_multiple_action_flags(self) -> None:
        """同时指定多个维护动作时应按 CLI 参数错误拒绝。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            result = self.runner.invoke(
                app,
                [
                    "maintain",
                    str(workspace_root),
                    "--repair",
                    "--reindex",
                ],
            )

        self.assertEqual(result.exit_code, 2, msg=result.output)
        self.assertIn("维护模式一次只能执行一个动作", result.output)

    def test_maintain_repair_bootstraps_workspace_and_dispatches_action(self) -> None:
        """`maintain --repair` 应进入统一 bootstrap，并把动作分发给 maintenance pipeline。"""

        captured: dict[str, object] = {}

        def fake_run_maintenance_action(action: str, context) -> None:
            captured["action"] = action
            captured["active_db_mode"] = context.active_db_mode
            captured["active_db_path"] = context.active_db_path
            captured["lock_exists_during_dispatch"] = context.runtime.lock_file_path.exists()
            captured["db_manager_ready"] = context.db_manager is not None

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            with patch("src.ui.cli.run_maintenance_action", side_effect=fake_run_maintenance_action):
                result = self.runner.invoke(
                    app,
                    ["maintain", str(workspace_root), "--repair"],
                )

            self.assertEqual(result.exit_code, 0, msg=result.output)
            self.assertEqual(captured["action"], "repair")
            self.assertEqual(captured["active_db_mode"], "direct")
            self.assertTrue(captured["lock_exists_during_dispatch"])
            self.assertTrue(captured["db_manager_ready"])
            self.assertFalse((workspace_root / ".image_etl" / ".lock").exists())

    def test_maintain_placeholder_exit_is_clear(self) -> None:
        """未实现动作应给出明确的占位退出信息，而不是“命令不存在”。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            workspace_root = Path(temp_dir)
            self._build_workspace(workspace_root)

            result = self.runner.invoke(
                app,
                ["maintain", str(workspace_root), "--repair"],
            )

        self.assertEqual(result.exit_code, 1, msg=result.output)
        self.assertIn("maintain --repair 尚未实现", result.output)
        self.assertIn("Task 11", result.output)

    def _build_workspace(self, workspace_root: Path) -> None:
        """构造最小合法工作区布局供维护命令测试复用。"""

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
                "  created_at: '2026-04-23T00:00:00+00:00'\n"
            ),
            encoding="utf-8",
        )
        (workspace_root / ".image_etl" / "metadata.db").touch()


if __name__ == "__main__":
    _ = unittest.main()
```

- [ ] **Step 2: Run the new test file and confirm RED**

Run: `python3 -m unittest tests.test_maintain_cli -v`

Expected: FAIL。典型失败会是 `ImportError`（还没有 `src.pipelines.maintenance`）、动作校验消息不匹配，或 bootstrap 分发测试拿不到 `run_maintenance_action` 调用。

- [ ] **Step 3: Add the pending-action exception and maintenance dispatcher**

先在 `src/core/exceptions.py` 里追加一个专门用于 Task 10 占位退出的异常类：

```python
class MaintenanceActionPendingError(ImageETLError):
    """维护动作已进入入口，但真实实现仍在后续任务中。"""

    def __init__(self, flag_name: str, detail: str | None = None) -> None:
        message = f"{flag_name} 尚未实现。Task 10 仅打通维护模式入口，具体逻辑由后续任务落地。"
        if detail:
            message = f"{message} {detail}"
        super().__init__(message)
        self.flag_name = flag_name
        self.detail = detail
```

然后新建 `src/pipelines/maintenance.py`，让它只负责动作占位分发，不提前混入 Task 11/20/21 的真实逻辑：

```python
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from ..core.exceptions import MaintenanceActionPendingError

if TYPE_CHECKING:
    from ..core.context import WorkspaceContext


MaintenanceAction = Literal["repair", "reindex", "hardlink"]


def run_maintenance_action(action: MaintenanceAction, context: "WorkspaceContext") -> None:
    """分发维护动作；Task 10 仅建立入口骨架，不实现真实修复逻辑。"""

    _ = context
    raise MaintenanceActionPendingError(
        f"maintain --{action}",
        detail="其中 --repair 的真实修复逻辑将在 Task 11 中实现。",
    )
```

- [ ] **Step 4: Replace the placeholder CLI body with final Task 10 wiring**

把 `src/ui/cli.py` 改成下面这组导入、helper 和最终 `maintain` 实现。不要改 `RuntimeConfig` 或 `WorkspaceContext`：

```python
from typing import Annotated, Literal, cast

from ..core.exceptions import MaintenanceActionPendingError
from ..pipelines.maintenance import MaintenanceAction, run_maintenance_action
```

```python
def _resolve_maintenance_action(
    *,
    repair: bool,
    reindex: bool,
    hardlink: bool,
) -> MaintenanceAction:
    """解析并校验维护模式动作选择。"""

    selected_actions = [
        action_name
        for action_name, enabled in (
            ("repair", repair),
            ("reindex", reindex),
            ("hardlink", hardlink),
        )
        if enabled
    ]

    if not selected_actions:
        raise typer.BadParameter(
            "必须且只能选择一个维护动作: --repair / --reindex / --hardlink。"
        )
    if len(selected_actions) > 1:
        raise typer.BadParameter(
            "维护模式一次只能执行一个动作: --repair / --reindex / --hardlink。"
        )

    return cast(MaintenanceAction, selected_actions[0])
```

```python
@app.command()
def maintain(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[
        Literal["cpu", "cuda", "openvino"],
        typer.Option(help="Inference backend"),
    ] = "cpu",
    ai_concurrency: Annotated[int, typer.Option(help="AI inference concurrency")] = 1,
    shadow_mode: Annotated[bool, typer.Option(help="Enable shadow database mode")] = False,
    repair: Annotated[bool, typer.Option("--repair", help="Repair workspace drift")] = False,
    reindex: Annotated[bool, typer.Option("--reindex", help="Reindex AI vectors")] = False,
    hardlink: Annotated[bool, typer.Option("--hardlink", help="Prune orphan hardlinks")] = False,
) -> None:
    """进入维护模式入口。"""

    action = _resolve_maintenance_action(
        repair=repair,
        reindex=reindex,
        hardlink=hardlink,
    )
    runtime_cfg = RuntimeConfig(
        workspace_root=target,
        device=device,
        shadow_mode=shadow_mode,
        ai_concurrency=ai_concurrency,
    )

    with WorkspaceContext.bootstrap(runtime_cfg) as context:
        try:
            run_maintenance_action(action, context)
        except MaintenanceActionPendingError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
```

- [ ] **Step 5: Run the maintenance CLI tests and confirm GREEN**

Run: `python3 -m unittest tests.test_maintain_cli -v`

Expected: PASS，4 个测试都通过。

- [ ] **Step 6: Run the focused regression suite**

Run: `python3 -m unittest tests.test_cli_help tests.test_maintain_cli tests.test_workspace_contract tests.test_workspace_context -v`

Expected: PASS，说明 Task 10 没有破坏 help 路径、workspace 契约和 bootstrap 生命周期。

- [ ] **Step 7: Commit the maintain entrypoint skeleton**

```bash
git add tests/test_maintain_cli.py src/core/exceptions.py src/pipelines/maintenance.py src/ui/cli.py
git commit -m "feat: add maintain mode entrypoint"
```

## Final Verification Checklist

- [ ] `python3 -m unittest tests.test_cli_help -v`
- [ ] `python3 -m unittest tests.test_maintain_cli -v`
- [ ] `python3 -m unittest tests.test_cli_help tests.test_maintain_cli tests.test_workspace_contract tests.test_workspace_context -v`
- [ ] `python3 main.py --help` 输出包含 `maintain`
- [ ] `python3 -m src --help` 输出包含 `maintain`
- [ ] `python3 -m src maintain /tmp/demo --repair` 在合法工作区上返回明确的 “尚未实现 / Task 11” 文本，而不是 “No such command”

## Out of Scope for Task 10

- `maintain --repair` 的真实磁盘扫描、hash 对账、`DELETED` 标记与路径漂移修复
- `maintain --reindex` 的向量模型对账
- `maintain --hardlink` 的 orphan hardlink 清理
- `PersistenceQueue`、single writer actor、shutdown queue drain
- `task_plan.md` 的 Task 10 勾选动作；这应在实现完成并验证通过后再做
