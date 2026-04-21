from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import cast

import sqlalchemy as sa
import xxhash

from ..domain.models import AssetStatus
from .db import DatabaseManager
from .db_schema import t_assets
from .inbox_scanner import PendingInboxFile


@dataclass(frozen=True)
class HashedInboxFile:
    """描述已完成 xxHash64 计算的待处理文件。"""

    absolute_path: Path
    workspace_relative_path: str
    file_hash: str
    file_size: int


@dataclass(frozen=True)
class DuplicateInboxFile:
    """描述已被判定为重复并删除的 Inbox 副本。"""

    original_relative_path: str
    matched_library_path: str
    file_hash: str


@dataclass(frozen=True)
class DeduplicationResult:
    """描述基础去重后的分类结果。"""

    pending_files: list[HashedInboxFile]
    duplicate_files: list[DuplicateInboxFile]


def isolate_duplicates(
    workspace_root: Path,
    pending_files: list[PendingInboxFile],
    *,
    db_manager: DatabaseManager,
) -> DeduplicationResult:
    """对候选文件执行 xxHash64 与基础去重。

    Args:
        workspace_root: 工作区根目录。
        pending_files: Task 6 留下的有效候选文件。
        db_manager: 当前会话活动数据库管理器。

    Returns:
        DeduplicationResult: 仍待后续处理的文件与已删除的重复副本。
    """

    retained_files: list[HashedInboxFile] = []
    duplicate_files: list[DuplicateInboxFile] = []

    for pending_file in pending_files:
        file_hash = compute_xxhash64(pending_file.absolute_path)
        matched_path = _find_live_library_match(workspace_root, db_manager, file_hash)

        if matched_path is None:
            retained_files.append(
                HashedInboxFile(
                    absolute_path=pending_file.absolute_path,
                    workspace_relative_path=pending_file.workspace_relative_path,
                    file_hash=file_hash,
                    file_size=pending_file.absolute_path.stat().st_size,
                )
            )
            continue

        pending_file.absolute_path.unlink()
        duplicate_files.append(
            DuplicateInboxFile(
                original_relative_path=pending_file.workspace_relative_path,
                matched_library_path=matched_path,
                file_hash=file_hash,
            )
        )

    return DeduplicationResult(
        pending_files=retained_files,
        duplicate_files=duplicate_files,
    )


def compute_xxhash64(file_path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """按块计算文件的 xxHash64 十六进制摘要。"""

    hasher = xxhash.xxh64()

    with file_path.open("rb") as input_file:
        for chunk in iter(lambda: input_file.read(chunk_size), b""):
            hasher.update(chunk)

    return hasher.hexdigest()


def _find_live_library_match(
    workspace_root: Path,
    db_manager: DatabaseManager,
    file_hash: str,
) -> str | None:
    """查找 hash 命中且在磁盘上真实存在的 Library 实体。"""

    query = (
        sa.select(t_assets.c.file_path)
        .where(t_assets.c.file_hash == file_hash)
        .where(t_assets.c.status == int(AssetStatus.NORMAL))
    )

    with db_manager.reader() as connection:
        rows = connection.execute(query).fetchall()

    for row in rows:
        relative_path = cast(str, row.file_path)
        if not relative_path.startswith("Library/"):
            continue

        candidate_path = workspace_root / PurePosixPath(relative_path)
        if candidate_path.exists() and candidate_path.is_file():
            return relative_path

    return None
