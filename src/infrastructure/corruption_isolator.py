from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import logging
from pathlib import Path

from PIL import Image

from .inbox_scanner import PendingInboxFile


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CorruptedInboxFile:
    """描述已从 `Inbox` 隔离出来的损坏文件。"""

    original_relative_path: str
    trashed_relative_path: str


@dataclass(frozen=True)
class CorruptionIsolationResult:
    """描述损坏文件隔离后的分类结果。"""

    pending_files: list[PendingInboxFile]
    corrupted_files: list[CorruptedInboxFile]


def isolate_corrupted_files(
    workspace_root: Path,
    pending_files: list[PendingInboxFile],
    *,
    isolated_on: date | None = None,
) -> CorruptionIsolationResult:
    """使用 Pillow 校验候选文件，并隔离损坏图片。

    Args:
        workspace_root: 工作区根目录。
        pending_files: Task 5 产出的待处理候选文件。
        isolated_on: 隔离日期；未提供时使用当天日期。

    Returns:
        CorruptionIsolationResult: 仍可继续处理的文件与已隔离坏图列表。
    """

    effective_date = isolated_on or date.today()
    trash_dir = workspace_root / "_Trash" / "Corrupted" / effective_date.isoformat()
    retained_files: list[PendingInboxFile] = []
    corrupted_files: list[CorruptedInboxFile] = []

    for pending_file in pending_files:
        if _is_valid_image(pending_file.absolute_path):
            retained_files.append(pending_file)
            continue

        trash_dir.mkdir(parents=True, exist_ok=True)
        trashed_path = trash_dir / pending_file.absolute_path.name
        if trashed_path.exists():
            logger.warning(
                "即将覆盖已有坏图隔离文件：source=%s target=%s",
                pending_file.workspace_relative_path,
                trashed_path.relative_to(workspace_root).as_posix(),
            )
        _ = pending_file.absolute_path.replace(trashed_path)
        corrupted_files.append(
            CorruptedInboxFile(
                original_relative_path=pending_file.workspace_relative_path,
                trashed_relative_path=trashed_path.relative_to(workspace_root).as_posix(),
            )
        )

    return CorruptionIsolationResult(
        pending_files=retained_files,
        corrupted_files=corrupted_files,
    )


def _is_valid_image(image_path: Path) -> bool:
    """判断指定文件能否通过 Pillow 的完整性校验。"""

    try:
        with Image.open(image_path) as image:
            image.verify()
    except Exception:
        return False

    return True
