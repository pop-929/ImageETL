from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import typer
import yaml

from ..core.config import (
    AppConfig,
    RuntimeConfig,
    ScenarioEnum,
    build_default_app_config,
)
from ..core.context import WorkspaceContext
from ..core.exceptions import MaintenanceActionPendingError
from ..core.workspace_contract import ensure_init_target_ready
from ..infrastructure.archive_indexer import archive_pending_files
from ..infrastructure.corruption_isolator import isolate_corrupted_files
from ..infrastructure.deduplication import isolate_duplicates
from ..infrastructure.inbox_scanner import SUPPORTED_INBOX_EXTENSIONS, scan_inbox
from ..infrastructure.library_repair import RepairResult
from ..infrastructure.system import LockManager
from ..pipelines.maintenance import MaintenanceAction, run_maintenance_action


app = typer.Typer(
    help="ImageETL: Local Gallery Governance System",
    add_completion=False,
    no_args_is_help=True,
)


@app.callback()
def cli_root() -> None:
    """定义 CLI 根命令组，保留显式子命令结构。"""


@app.command()
def init(
    target: Annotated[Path, typer.Argument(help="Directory to initialize")],
    name: Annotated[str, typer.Option(help="Friendly name for the library")],
    scenario: Annotated[ScenarioEnum, typer.Option(help="Target scenario mode")],
) -> None:
    """初始化一个新的工作区目录结构。

    Args:
        target: 目标工作区根目录。
        name: 工作区可读名称。
        scenario: 工作区场景模式。
    """

    workspace_root = target.expanduser().resolve()
    ensure_init_target_ready(workspace_root)

    metadata_dir = workspace_root / ".image_etl"

    app_config = build_default_app_config(
        name=name,
        scenario=scenario,
        uid=uuid4().hex[:8],
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
    )

    _create_workspace_skeleton(workspace_root)
    _initialize_metadata_db(metadata_dir / "metadata.db")
    _write_config_yaml(metadata_dir / "config.yaml", app_config)

    typer.echo(f"Workspace initialized: {workspace_root}")
    typer.echo("Please edit config.yaml before running.")


@app.command()
def run(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[
        Literal["cpu", "cuda", "openvino"],
        typer.Option(help="Inference backend"),
    ] = "cpu",
    ai_concurrency: Annotated[int, typer.Option(help="AI inference concurrency")] = 1,
    shadow_mode: Annotated[bool, typer.Option(help="Enable shadow database mode")] = False,
) -> None:
    """执行 Phase 2 启动流程并输出系统就绪状态。

    Args:
        target: 工作区根目录。
        device: 推理后端。
        ai_concurrency: AI 推理并发度。
        shadow_mode: 是否启用影子模式标记。
    """

    runtime_cfg = RuntimeConfig(
        workspace_root=target,
        device=device,
        shadow_mode=shadow_mode,
        ai_concurrency=ai_concurrency,
    )

    with WorkspaceContext.bootstrap(runtime_cfg) as context:
        if context.db_manager is None:
            raise RuntimeError("db_manager 未初始化，无法执行基础去重。")

        scan_result = scan_inbox(context.runtime.workspace_root)
        isolation_result = isolate_corrupted_files(
            context.runtime.workspace_root,
            scan_result,
        )
        deduplication_result = isolate_duplicates(
            context.runtime.workspace_root,
            isolation_result.pending_files,
            db_manager=context.db_manager,
        )
        archive_result = archive_pending_files(
            context.runtime.workspace_root,
            deduplication_result.pending_files,
            db_manager=context.db_manager,
        )

        typer.echo("Phase 2 System Ready")
        typer.echo(f"workspace_root: {context.runtime.workspace_root}")
        typer.echo(f"scenario: {context.app.workspace.scenario.value}")
        typer.echo(f"device: {context.runtime.device}")
        typer.echo(f"shadow_mode: {context.runtime.shadow_mode}")
        typer.echo(f"active_db_mode: {context.active_db_mode}")
        typer.echo(f"ai_concurrency: {context.runtime.ai_concurrency}")
        typer.echo(f"metadata_db_path: {context.runtime.metadata_db_path}")
        typer.echo(f"active_db_path: {context.active_db_path}")
        typer.echo(f"pending_inbox_files: {_count_supported_inbox_files(context.runtime.workspace_root)}")
        typer.echo(f"corrupted_inbox_files: {len(isolation_result.corrupted_files)}")
        typer.echo(f"duplicate_inbox_files: {len(deduplication_result.duplicate_files)}")
        typer.echo(f"archived_inbox_files: {len(archive_result.archived_files)}")


@app.command()
def info(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[
        Literal["cpu", "cuda", "openvino"],
        typer.Option(help="Inference backend to diagnose"),
    ] = "cpu",
    ai_concurrency: Annotated[int, typer.Option(help="AI inference concurrency")] = 1,
    shadow_mode: Annotated[bool, typer.Option(help="Enable shadow database mode")] = False,
) -> None:
    """输出工作区解析结果与 Phase 2 运行时诊断信息。

    Args:
        target: 工作区根目录。
        device: 要诊断的推理后端。
        ai_concurrency: AI 推理并发度。
        shadow_mode: 是否启用影子模式标记。
    """

    runtime_cfg = RuntimeConfig(
        workspace_root=target,
        device=device,
        shadow_mode=shadow_mode,
        ai_concurrency=ai_concurrency,
    )
    if runtime_cfg.lock_file_path.exists():
        raise LockManager.build_lock_error(runtime_cfg.lock_file_path)

    with WorkspaceContext.bootstrap(runtime_cfg) as context:
        typer.echo("Workspace Diagnostics")
        typer.echo(f"workspace_root: {context.runtime.workspace_root}")
        typer.echo(f"config_file_path: {context.runtime.config_file_path}")
        typer.echo(f"metadata_db_path: {context.runtime.metadata_db_path}")
        typer.echo(f"active_db_path: {context.active_db_path}")
        typer.echo(f"active_db_mode: {context.active_db_mode}")
        typer.echo(f"scenario: {context.app.workspace.scenario.value}")
        typer.echo(f"name: {context.app.workspace.name}")
        typer.echo(f"uid: {context.app.workspace.uid}")
        typer.echo(f"created_at: {context.app.workspace.created_at}")
        typer.echo(f"device: {context.runtime.device}")
        typer.echo("device_status: available")
        typer.echo(f"shadow_mode: {context.runtime.shadow_mode}")
        typer.echo(f"ai_concurrency: {context.runtime.ai_concurrency}")
        typer.echo(f"lock_file_exists: {context.runtime.lock_file_path.exists()}")


@app.command()
def maintain(
    target: Annotated[Path, typer.Argument(help="Workspace path")],
    device: Annotated[
        Literal["cpu", "cuda", "openvino"],
        typer.Option(help="Inference backend"),
    ] = "cpu",
    ai_concurrency: Annotated[int, typer.Option(help="AI inference concurrency")] = 1,
    shadow_mode: Annotated[bool, typer.Option(help="Enable shadow database mode")] = False,
    repair: Annotated[bool, typer.Option("--repair", help="Repair the workspace index")] = False,
    reindex: Annotated[bool, typer.Option("--reindex", help="Rebuild derived indexes")] = False,
    hardlink: Annotated[bool, typer.Option("--hardlink", help="Refresh hardlink view")] = False,
) -> None:
    """执行维护命令的动作选择与占位分发。"""

    action = _resolve_maintenance_action(repair=repair, reindex=reindex, hardlink=hardlink)
    runtime_cfg = RuntimeConfig(
        workspace_root=target,
        device=device,
        shadow_mode=shadow_mode,
        ai_concurrency=ai_concurrency,
    )

    try:
        with WorkspaceContext.bootstrap(runtime_cfg) as context:
            try:
                result = run_maintenance_action(action, context)
            except MaintenanceActionPendingError as exc:
                typer.echo(str(exc), err=True)
                raise typer.Exit(code=1) from exc
            typer.echo(_format_repair_summary(result))
    except typer.Exit:
        raise


def _resolve_maintenance_action(
    *,
    repair: bool,
    reindex: bool,
    hardlink: bool,
) -> MaintenanceAction:
    """校验并解析唯一的维护动作。"""

    selected_actions = [
        action
        for action, enabled in (
            (MaintenanceAction.REPAIR, repair),
            (MaintenanceAction.REINDEX, reindex),
            (MaintenanceAction.HARDLINK, hardlink),
        )
        if enabled
    ]

    if len(selected_actions) != 1:
        raise typer.BadParameter("必须且只能指定一个维护动作: --repair、--reindex 或 --hardlink")

    return selected_actions[0]


def _format_repair_summary(result: RepairResult) -> str:
    """格式化 repair 结果为单行精简摘要。"""

    return (
        f"Repair summary: scanned_files={result.scanned_files}, "
        f"new_assets={result.new_assets}, "
        f"restored_assets={result.restored_assets}, "
        f"updated_paths={result.updated_paths}, "
        f"marked_deleted={result.marked_deleted}"
    )


def _count_supported_inbox_files(workspace_root: Path) -> int:
    """统计当前 `Inbox` 中仍残留的受支持图片文件数量。"""

    inbox_root = workspace_root / "Inbox"
    total = 0

    for current_root, _dirnames, filenames in os.walk(inbox_root):
        current_dir = Path(current_root)
        for filename in filenames:
            if (current_dir / filename).suffix.lower() in SUPPORTED_INBOX_EXTENSIONS:
                total += 1

    return total


def main() -> None:
    """执行 Typer 应用入口。"""

    app()


def _create_workspace_skeleton(workspace_root: Path) -> None:
    """创建 Phase 1 所需的工作区目录骨架。

    Args:
        workspace_root: 工作区根目录。
    """

    required_dirs = (
        ".image_etl",
        "Inbox",
        "Library",
        "Review",
        "_Trash",
        "_Trash/Corrupted",
        "_Trash/Review_Duplicates",
    )

    # 先整体预检，避免创建到一半才因目标已存在而留下半初始化状态。
    for relative_dir in required_dirs:
        candidate = workspace_root / relative_dir
        if candidate.exists():
            raise FileExistsError(f"初始化目标已存在: {candidate}")

    for relative_dir in required_dirs:
        (workspace_root / relative_dir).mkdir(parents=True, exist_ok=False)


def _write_config_yaml(config_path: Path, app_config: AppConfig) -> None:
    """将 AppConfig 序列化并写入 config.yaml。

    Args:
        config_path: 目标配置文件路径。
        app_config: 待持久化的静态配置对象。
    """

    payload = app_config.model_dump(mode="json")
    with config_path.open("w", encoding="utf-8") as config_file:
        yaml.safe_dump(
            payload,
            config_file,
            allow_unicode=False,
            sort_keys=False,
        )


def _initialize_metadata_db(metadata_db_path: Path) -> None:
    """创建 Phase 1 所需的空 metadata.db 文件。

    Args:
        metadata_db_path: 元数据数据库文件路径。
    """

    metadata_db_path.touch(exist_ok=False)
