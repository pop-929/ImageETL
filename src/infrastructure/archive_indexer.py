from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

import sqlalchemy as sa

from ..domain.models import AssetRecord, AssetStatus
from .db import DatabaseManager
from .db_schema import t_assets
from .deduplication import HashedInboxFile


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ArchivedInboxFile:
    """描述已归档并写入索引的文件。"""

    file_hash: str
    file_path: str


@dataclass(frozen=True)
class ArchiveResult:
    """描述最小归档动作后的结果。"""

    archived_files: list[ArchivedInboxFile]
    pending_files: list[HashedInboxFile]


def archive_pending_files(
    workspace_root: Path,
    pending_files: list[HashedInboxFile],
    *,
    db_manager: DatabaseManager,
) -> ArchiveResult:
    """将有效文件移动到 `Library/Uncategorized/` 并写入索引。"""

    target_dir = workspace_root / "Library" / "Uncategorized"
    target_dir.mkdir(parents=True, exist_ok=True)

    archived_files: list[ArchivedInboxFile] = []
    deferred_files: list[HashedInboxFile] = []
    seen_hashes: dict[str, HashedInboxFile] = {}

    for pending_file in pending_files:
        previous_file = seen_hashes.get(pending_file.file_hash)
        if previous_file is not None:
            if previous_file.file_size == pending_file.file_size:
                logger.warning(
                    "检测到同批次重复候选，当前运行将保留原文件在 Inbox：source=%s first_seen=%s hash=%s size=%s",
                    pending_file.workspace_relative_path,
                    previous_file.workspace_relative_path,
                    pending_file.file_hash,
                    pending_file.file_size,
                )
            else:
                logger.warning(
                    "检测到疑似 xxHash64 碰撞，当前运行将保留原文件在 Inbox：source=%s first_seen=%s hash=%s first_size=%s current_size=%s",
                    pending_file.workspace_relative_path,
                    previous_file.workspace_relative_path,
                    pending_file.file_hash,
                    previous_file.file_size,
                    pending_file.file_size,
                )
            deferred_files.append(pending_file)
            continue
        seen_hashes[pending_file.file_hash] = pending_file

        target_path = _resolve_archive_target_path(target_dir, pending_file)
        _ = pending_file.absolute_path.rename(target_path)

        record = AssetRecord(
            file_hash=pending_file.file_hash,
            file_path=target_path.relative_to(workspace_root).as_posix(),
            status=AssetStatus.NORMAL,
            meta_json={},
        )
        _upsert_asset_record(db_manager, record)
        archived_files.append(
            ArchivedInboxFile(
                file_hash=record.file_hash,
                file_path=record.file_path,
            )
        )

    return ArchiveResult(archived_files=archived_files, pending_files=deferred_files)


def _resolve_archive_target_path(target_dir: Path, pending_file: HashedInboxFile) -> Path:
    """为归档文件分配一个不会覆盖现有实体的目标路径。"""

    original_target = target_dir / pending_file.absolute_path.name
    if not original_target.exists():
        return original_target

    candidate = original_target.with_name(
        f"{original_target.stem}__{pending_file.file_hash[:8]}{original_target.suffix}"
    )
    if not candidate.exists():
        return candidate

    counter = 2
    while True:
        numbered_candidate = original_target.with_name(
            f"{original_target.stem}__{pending_file.file_hash[:8]}_{counter}{original_target.suffix}"
        )
        if not numbered_candidate.exists():
            return numbered_candidate
        counter += 1


def _upsert_asset_record(db_manager: DatabaseManager, record: AssetRecord) -> None:
    """按 `file_hash` 写入或刷新最小资产索引。"""

    payload = {
        "file_hash": record.file_hash,
        "file_path": record.file_path,
        "status": int(record.status),
        "meta_json": record.meta_json,
    }

    with db_manager.transaction() as connection:
        existing_row = connection.execute(
            sa.select(t_assets.c.id).where(t_assets.c.file_hash == record.file_hash)
        ).first()

        if existing_row is None:
            _ = connection.execute(sa.insert(t_assets).values(**payload))
            return

        _ = connection.execute(
            sa.update(t_assets)
            .where(t_assets.c.file_hash == record.file_hash)
            .values(**payload)
        )
