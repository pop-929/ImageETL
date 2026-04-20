from __future__ import annotations

from pathlib import Path

from .exceptions import ConfigFileMissingError, InvalidWorkspaceError


REQUIRED_WORKSPACE_DIRECTORIES: tuple[str, ...] = (
    ".image_etl",
    "Inbox",
    "Library",
    "Review",
    "_Trash",
    "_Trash/Corrupted",
    "_Trash/Review_Duplicates",
)


def ensure_init_target_ready(workspace_root: Path) -> None:
    """校验 `init` 的目标目录必须已存在且为空。

    Args:
        workspace_root: 归一化后的工作区根目录。

    Raises:
        FileNotFoundError: 目标目录不存在。
        NotADirectoryError: 目标路径不是目录。
        FileExistsError: 目标目录非空，拒绝继续初始化。
    """

    if not workspace_root.exists():
        raise FileNotFoundError(f"初始化目标目录不存在: {workspace_root}")
    if not workspace_root.is_dir():
        raise NotADirectoryError(f"目标路径不是目录: {workspace_root}")
    if any(workspace_root.iterdir()):
        raise FileExistsError(f"初始化目标目录非空: {workspace_root}")


def validate_runtime_workspace(workspace_root: Path) -> None:
    """校验 `run` / `info` 需要的最小工作区契约。

    Args:
        workspace_root: 工作区根目录。

    Raises:
        InvalidWorkspaceError: 任一必备目录或 metadata.db 缺失/形态非法。
        ConfigFileMissingError: config.yaml 缺失。
    """

    if not workspace_root.exists():
        raise InvalidWorkspaceError(workspace_root, detail="工作区路径不存在。")
    if not workspace_root.is_dir():
        raise InvalidWorkspaceError(workspace_root, detail="工作区根路径必须是目录。")

    for relative_dir in REQUIRED_WORKSPACE_DIRECTORIES:
        candidate = workspace_root / relative_dir
        if not candidate.exists():
            raise InvalidWorkspaceError(
                workspace_root,
                detail=f"缺少必备目录: {candidate}",
            )
        if not candidate.is_dir():
            raise InvalidWorkspaceError(
                candidate,
                detail="工作区必备路径必须是目录。",
            )

    metadata_db_path = workspace_root / ".image_etl" / "metadata.db"
    if not metadata_db_path.exists():
        raise InvalidWorkspaceError(
            metadata_db_path,
            detail="未发现 metadata.db，请先执行 init。",
        )
    if not metadata_db_path.is_file():
        raise InvalidWorkspaceError(metadata_db_path, detail="metadata.db 必须是文件。")

    config_path = workspace_root / ".image_etl" / "config.yaml"
    if not config_path.exists():
        raise ConfigFileMissingError(config_path, detail="未发现 config.yaml，请先执行 init。")
    if not config_path.is_file():
        raise InvalidWorkspaceError(config_path, detail="config.yaml 必须是文件。")
