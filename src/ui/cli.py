from __future__ import annotations

from datetime import datetime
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
from ..infrastructure.system import HardwareCheck, LockManager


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
    _ensure_target_directory(workspace_root)

    metadata_dir = workspace_root / ".image_etl"
    if metadata_dir.exists():
        raise FileExistsError(f"工作区已存在: {metadata_dir}")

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
        typer.echo("Phase 2 System Ready")
        typer.echo(f"workspace_root: {context.runtime.workspace_root}")
        typer.echo(f"scenario: {context.app.workspace.scenario.value}")
        typer.echo(f"device: {context.runtime.device}")
        typer.echo(f"shadow_mode: {context.runtime.shadow_mode}")
        typer.echo(f"active_db_mode: {context.active_db_mode}")
        typer.echo(f"ai_concurrency: {context.runtime.ai_concurrency}")
        typer.echo(f"metadata_db_path: {context.runtime.metadata_db_path}")
        typer.echo(f"active_db_path: {context.active_db_path}")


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


def main() -> None:
    """执行 Typer 应用入口。"""

    app()


def _ensure_target_directory(workspace_root: Path) -> None:
    """保证目标根路径可作为工作区目录使用。

    Args:
        workspace_root: 归一化后的工作区根目录。

    Raises:
        NotADirectoryError: 目标路径已存在且不是目录。
        OSError: 目录创建失败时透传系统错误。
    """

    if workspace_root.exists() and not workspace_root.is_dir():
        raise NotADirectoryError(f"目标路径不是目录: {workspace_root}")

    workspace_root.mkdir(parents=True, exist_ok=True)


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